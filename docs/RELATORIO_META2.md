# Googol: relatório da Meta 2

Sistemas Distribuídos 2026/27 · Grupo: José Pedro (Elemento A) e Francisco Bernardo (Elemento B)

A Meta 2 acrescenta um servidor Web (FastAPI) à Meta 1. O servidor Web é mais um cliente gRPC da Gateway,
por isso os utilizadores da Web e do cliente de consola veem os mesmos dados. A Meta 1 está descrita em
[`RELATORIO.md`](RELATORIO.md).

## 1. Arquitetura: FastAPI e integração com o servidor gRPC (Elemento B)

```
Browser ──HTTP/WebSocket──> Servidor Web (FastAPI) ──gRPC──> Gateway ──> Barrels / Fila
                                    └──HTTPS/REST──> GitHub, Gemini
```

`src/web/` segue MVC: `controllers/` recebem os pedidos (`pages.py`, `stats_ws.py`, `github.py`, `ai.py`);
`services/` falam com o exterior (`gateway.py` é o único cliente gRPC; `github_api.py`, `ai_api.py`);
`templates/` (Jinja2) só mostram dados; `static/` tem o CSS e o JavaScript (`stats.js`, `ai.js`). Para
acrescentar uma página: rota no controller, dados pelo service, template novo.

**Processos e threads.** O servidor Web é um processo uvicorn. As rotas das páginas são `def` normais (o stub
gRPC é bloqueante), por isso cada pedido corre numa thread do *thread pool* do FastAPI; os WebSockets correm
no *event loop*; uma thread `watch-stats` mantém a stream das estatísticas. Há um único canal gRPC para a
Gateway (endereço no `config.json`), partilhado pelas threads.

**Integração.** `services/gateway.py` chama `Submit` (timeout 15 s, porque a Gateway pode tentar a Fila 3
vezes), `Search` e `Inbound` (10 s). O `pages.py` valida o que vem do browser antes da chamada remota: página
negativa ou inválida passa a 0 (é `uint32` no `.proto`); pesquisa vazia ou URL em falta dão uma mensagem sem
chamar a Gateway. Um `grpc.RpcError` (`UNAVAILABLE`, `DEADLINE_EXCEEDED`) vira uma frase simples e o detalhe só
aparece na consola; `accepted=False` no `Submit` aparece como erro. A paginação (10 por página, "página X de N")
é calculada no controller, não no template.

## 2. WebSockets (Elemento B)

A página inicial mostra, sem refresh, as 10 pesquisas mais comuns (em barras) e os Barrels ativos.

- **Gateway:** `WatchStats` é *server streaming*. A Gateway espera numa `Condition` e só envia um `Stats`
  quando a versão muda (`notify_all()` após cada pesquisa ou mudança de estado de um Barrel). Não há polling.
- **Servidor Web (`stats_ws.py`):** a primeira ligação arranca **uma** thread `watch-stats` para todos os
  browsers (uma stream por browser gastaria uma das 32 threads da Gateway por cada browser). Cada `Stats` passa
  a JSON (`MessageToDict`) e só segue se for diferente do último. Como a thread não pode fazer `await`, entrega
  o envio ao event loop com `asyncio.run_coroutine_threadsafe`, que faz `send_text` a todos os browsers. Quem
  liga a meio recebe logo o último estado. Se a Gateway cair, os browsers recebem um único aviso e a thread
  religa com espera crescente (1, 2, 4, 5 s).
- **Browser (`stats.js`):** `wss://` em HTTPS; dados escritos com `textContent` (sem XSS); volta a ligar ao
  fim de 2 s se a ligação cair; os `<li>` do top 10 são reaproveitados para as barras crescerem com animação.

## 3. Integração com serviços REST (Elemento A)

Os dois serviços externos são chamados com `requests`, sem bibliotecas que escondam o protocolo (o enunciado
pede isso). As chaves ficam em `segredos.json`, que não vai para o git.

**OAuth 2.0 com o GitHub (authorization code).** O `/search/code` exige um utilizador autenticado.
1. `/github/login` gera um `state` aleatório (`secrets.token_urlsafe`), guarda-o num cookie e redireciona o
   browser para `github.com/login/oauth/authorize` com `client_id`, `redirect_uri` e `state`.
2. O utilizador autoriza no site do GitHub. A password nunca passa pelo Googol.
3. O GitHub volta a `/github/callback?code=…&state=…`. Comparamos o `state` com o do cookie
   (`compare_digest`). Sem isto, um atacante podia fazer o browser da vítima concluir um login com o código
   dele (CSRF).
4. O servidor troca o `code` (de uso único) pelo `access_token` num POST **servidor-a-servidor** a
   `login/oauth/access_token`, com o `client_secret` e `Accept: application/json`. O segredo nunca chega ao browser.
5. O token fica num cookie `httponly` (o JavaScript não o lê), `samesite=lax` e `secure` quando o site corre
   em HTTPS. É um cookie de sessão, guardado em cada browser, e por isso cada utilizador usa o seu próprio token.

O `redirect_uri` é calculado a partir do pedido (`request.url_for("callback")`), por isso funciona em
`http://` e em `https://localhost:8000`, desde que os dois estejam registados na OAuth App.

**Indexar 5 ficheiros do GitHub.** `/github/index` faz `GET api.github.com/search/code?q=…&per_page=5` com
`Authorization: Bearer <token>` e envia o `html_url` de cada resultado à Gateway com `Submit`, o mesmo
caminho que o "Indexar URL". Depois responde `303` para `/search?q=…&gh=estado&gh_url=…`
(Post/Redirect/Get): assim não repetimos o código da página, e um F5 não reenvia os URLs. Tratamento de erros:
401 apaga o token e volta ao login; 403/429 é limite de pedidos; 422 é uma pesquisa inválida; uma falha de
rede ou uma Gateway em baixo dá uma mensagem simples, nunca uma exceção.

**Análise com IA.** Usamos o formato *chat completions* da OpenAI (no Gemini, pelo endpoint compatível; basta
mudar `ai_url` e `ai_model` para usar a OpenAI ou o Ollama). A página de resultados aparece logo. Depois, o
`ai.js` envia por AJAX (`POST /ai/analise`, JSON) a pesquisa e as citações **que já estão na página**. Assim
não se faz uma segunda pesquisa na Gateway, que contaria a dobrar no top 10 e nos tempos por Barrel. O
servidor limita o pedido a 10 citações de 300 caracteres. O texto é escrito com `textContent` (o HTML
devolvido pela IA não é interpretado).

**Prioridade na Fila (alteração ao `.proto`).** A Fila é FIFO e acumulava milhares de links descobertos.
Acrescentámos `bool priority = 2` ao `PutRequest`: a Gateway envia `true`, e a Fila põe esses URLs no início
(ou passa-os para o início, se já estavam à espera). Com 16 086 URLs pendentes, uma página submetida ficou
pesquisável em 3 s. O campo é opcional (proto3), mas com um `googol_pb2.py` antigo a Gateway falha com
`ValueError`, por isso é preciso correr o `gen-proto.bat` depois do `pull`. Limitação: a um URL já visitado
ou com lease ativo, o pedido não faz nada e a resposta é "já era conhecido".

**HTTPS.** O `gerar-certificado.bat` cria um certificado autoassinado (`openssl`, CN e SAN `localhost`) em
`certs/`, que não vai para o git. Se o certificado existir, o `python -m web` arranca o uvicorn com
`ssl_keyfile`/`ssl_certfile`. Os WebSockets passam então a `wss://`, e os cookies do GitHub passam a `secure`.
O browser mostra um aviso, porque o certificado não é de uma autoridade reconhecida.

## 4. Distribuição de tarefas

- **Elemento A (José Pedro):** GitHub com OAuth 2.0, análise com IA, prioridade na Fila, HTTPS, README.
- **Elemento B (Francisco Bernardo):** páginas e templates, WebSockets das estatísticas, CSS (incl. telemóvel).
- **Em comum:** esqueleto MVC, testes e relatório.

## 5. Testes

Testes feitos com a Fila, 2 Barrels, a Gateway, 1 Downloader e o servidor Web a correr.

| # | Descrição | Resultado |
|---|---|---|
| 1 | Login com o GitHub: autorizar → volta à pesquisa com o token | ✔ |
| 2 | `/github/callback` com `state` falso → 400 "state não confere" | ✔ |
| 3 | Botão do GitHub sem login → vai ao login e volta à mesma pesquisa | ✔ |
| 4 | Token inválido → o GitHub responde 401; cookie apagado e novo login | ✔ |
| 5 | "Indexar 5 ficheiros do GitHub" → 5 URLs `github.com` enviados à Fila e mostrados na página | ✔ |
| 6 | F5 depois do botão do GitHub não reenvia os URLs (Post/Redirect/Get) | Por testar |
| 7 | `gh_url=javascript:…` na query string não aparece como link | ✔ |
| 8 | Análise com IA aparece depois dos resultados, em português, baseada nas citações | ✔ |
| 9 | Página de resultados + análise da IA contam **1** pesquisa nas estatísticas | ✔ |
| 10 | Pedido à IA com 50 citações de 5000 caracteres é cortado (10 × 300) e responde | ✔ |
| 11 | IA sem `segredos.json` / com chave errada → mensagem simples, sem exceção | ✔ |
| 12 | Fila em baixo ao indexar pela Web → mensagem simples, sem exceção nem timeout | ✔ |
| 13 | Prioridade: com 16 086 URLs pendentes, URL submetido fica pesquisável em 3 s | ✔ |
| 14 | HTTPS: site em `https://localhost:8000`; pesquisa, IA e `wss://` das estatísticas funcionam | ✔ |
| 15 | Cookies do GitHub com `Secure` em HTTPS e sem `Secure` em HTTP; sempre `HttpOnly` | ✔ |
| 16 | Login com o GitHub em HTTPS (callback `https://…` registado na OAuth App) | Por testar |
| 17 | Pesquisa com 25 resultados: 10 por página, "página 1 de 3", Anterior/Seguinte corretos | ✔ |
| 18 | `?page=-1`, `?page=abc` e `?page=9` → página 1 ou mensagem, nunca erro 500 | ✔ |
| 19 | Pesquisa vazia e `/inbound` sem URL → mensagem, sem chamar a Gateway | ✔ |
| 20 | Indexar `ftp://lixo` → erro a vermelho; URL repetido → "já era conhecido" | ✔ |
| 21 | Gateway em baixo ao pesquisar ou indexar → frase simples, sem exceção | ✔ |
| 22 | Título com `<script>` e pesquisa com HTML aparecem como texto | ✔ |
| 23 | Estatísticas: estado inicial ao abrir; pesquisa noutro browser aparece em ~0,04 s | ✔ |
| 24 | Sem atividade durante 3 s → nenhuma mensagem no WebSocket | ✔ |
| 25 | 2.º browser aberto a meio recebe logo o estado atual | ✔ |
| 26 | Gateway cai e volta → um só aviso e religação automática | ✔ |
| 27 | Telemóvel (375 px): nenhuma página com scroll horizontal | ✔ |
| — | Sistema distribuído por 2 PCs (Web e b2 no PC2) | Por ensaiar (antes da defesa) |
