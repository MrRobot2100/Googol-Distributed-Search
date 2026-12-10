# Googol: relatório da Meta 2

Sistemas Distribuídos 2026/27 · Grupo: José Pedro (Elemento A) e Francisco Bernardo (Elemento B)

A Meta 2 acrescenta um servidor Web (FastAPI) à Meta 1. O servidor Web é mais um cliente gRPC da Gateway,
por isso os utilizadores da Web e do cliente de consola veem os mesmos dados. A Meta 1 está descrita em
[`RELATORIO.md`](RELATORIO.md).

## 1. Arquitetura: FastAPI e integração com o servidor gRPC

> **Elemento B (por escrever).** Organização MVC de `src/web/` (`controllers/`, `services/`, `templates/`,
> `static/`), processos e threads do uvicorn, e como `services/gateway.py` usa o stub gRPC da Gateway
> (`Submit`, `Search`, `Inbound`, `WatchStats`).

## 2. WebSockets

> **Elemento B (por escrever).** `/ws/stats`: como o stream `WatchStats` da Gateway chega aos browsers por
> push, só quando há mudanças; religação no `stats.js`; `ws://` vs `wss://`.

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
| 12 | Fila em baixo ao indexar pela Web → "Gateway indisponível (UNAVAILABLE)", sem timeout | ✔ |
| 13 | Prioridade: com 16 086 URLs pendentes, URL submetido fica pesquisável em 3 s | ✔ |
| 14 | HTTPS: site em `https://localhost:8000`; pesquisa, IA e `wss://` das estatísticas funcionam | ✔ |
| 15 | Cookies do GitHub com `Secure` em HTTPS e sem `Secure` em HTTP; sempre `HttpOnly` | ✔ |
| 16 | Login com o GitHub em HTTPS (callback `https://…` registado na OAuth App) | Por testar |
| 17–… | *(Elemento B)* estatísticas em tempo real, páginas, telemóvel | |
| — | Sistema distribuído por 2 PCs (Web e b2 no PC2) | Por ensaiar (antes da defesa) |
