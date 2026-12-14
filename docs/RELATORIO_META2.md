# Googol: relatório da Meta 2

Sistemas Distribuídos 2026/27 · José Pedro (Elemento A) e Francisco Bernardo (Elemento B)

A Meta 2 acrescenta um servidor Web (FastAPI) à Meta 1, descrita em [`RELATORIO.md`](RELATORIO.md). O
servidor Web é mais um cliente gRPC da Gateway, por isso a Web e o cliente de consola veem os mesmos dados.

## 1. Arquitetura (Elemento B)

```
Browser ──HTTP/WebSocket──> Servidor Web (FastAPI) ──gRPC──> Gateway ──> Barrels / Fila
                                    └──HTTPS/REST──> GitHub, Gemini
```

`src/web/` segue MVC: `controllers/` recebem os pedidos (`pages.py`, `stats_ws.py`, `github.py`, `ai.py`);
`services/` falam com o exterior (`gateway.py` é o único cliente gRPC); `templates/` (Jinja2) só mostram dados;
`static/` tem o CSS e o JavaScript. Para acrescentar uma página: rota no controller, dados pelo service,
template novo.

**Processos, threads e sockets.** O servidor Web é um processo uvicorn. As rotas das páginas são `def` (o stub
gRPC é bloqueante) e correm no *thread pool* do FastAPI; os WebSockets correm no *event loop*; uma thread
`watch-stats` mantém a stream das estatísticas. Cada browser abre ligações HTTP e um WebSocket (`/ws/stats`) ao
servidor Web; este tem um só canal gRPC (TCP) para a Gateway, partilhado pelas threads.

## 2. Integração do FastAPI com o servidor RPC (Elemento B)

`services/gateway.py` chama `Submit` (timeout 15 s: a Gateway pode tentar a Fila 3 vezes),
`Search` e `Inbound` (10 s). O `pages.py` valida o que vem do browser antes da chamada remota (página inválida
ou negativa passa a 0, por ser `uint32`; pesquisa vazia não chama a Gateway). Um `grpc.RpcError` vira uma frase
simples e o detalhe só vai para a consola. A paginação é calculada no controller, não no template.

## 3. WebSockets e integração com o servidor RPC (Elemento B)

A página inicial mostra, sem refresh, as 10 pesquisas mais comuns (em barras) e os Barrels ativos.

- **Gateway:** `WatchStats` é *server streaming*: espera numa `Condition` e só envia quando a versão muda
  (`notify_all()` após cada pesquisa ou mudança num Barrel). Não há polling.
- **Servidor Web (`stats_ws.py`):** uma só thread `watch-stats` para todos os browsers (uma stream por browser
  gastaria uma das 32 threads da Gateway). Cada `Stats` passa a JSON e só segue se mudou. A thread não pode
  fazer `await`, por isso entrega o envio ao event loop com `asyncio.run_coroutine_threadsafe`. Quem liga a
  meio recebe o último estado. Se a Gateway cair, há um único aviso e a thread religa (1, 2, 4, 5 s).
- **Browser (`stats.js`):** `wss://` em HTTPS, `textContent` (sem XSS), religação ao fim de 2 s.

## 4. Integração com serviços REST e OAuth 2.0 (Elemento A)

Os serviços são chamados com `requests`, sem bibliotecas que escondam o protocolo. As chaves ficam em
`segredos.json`, fora do git.

**OAuth 2.0 com o GitHub (authorization code).**
1. `/github/login` gera um `state` aleatório, guarda-o num cookie e redireciona para
   `github.com/login/oauth/authorize` com `client_id`, `redirect_uri` e `state`.
2. O utilizador autoriza no GitHub; a password nunca passa pelo Googol.
3. O GitHub volta a `/github/callback?code=…&state=…`; o `state` é comparado com o do cookie
   (`compare_digest`), o que impede CSRF.
4. O servidor troca o `code` pelo `access_token` num POST servidor-a-servidor, com o `client_secret`, que
   nunca chega ao browser.
5. O token fica num cookie de sessão `httponly`, `samesite=lax` e `secure` em HTTPS: cada utilizador usa o seu.

**Indexar 5 ficheiros do GitHub.** `/github/index` faz `GET api.github.com/search/code?q=…&per_page=5` com o
token e envia cada `html_url` à Gateway com `Submit`. Responde `303` para a pesquisa (Post/Redirect/Get), por
isso um F5 não reenvia. 401 volta ao login; 403/429 é limite de pedidos; falhas dão uma mensagem simples.

**Análise com IA.** Formato *chat completions* da OpenAI (Gemini pelo endpoint compatível; OpenAI ou Ollama
mudando `ai_url` e `ai_model`). O `ai.js` envia por AJAX as citações que já estão na página, para não repetir a
pesquisa na Gateway (contaria a dobrar no top 10). Máximo de 10 citações de 300 caracteres; o texto é escrito
com `textContent`.

**Prioridade na Fila (`.proto`).** `bool priority = 2` no `PutRequest`: os URLs da Gateway vão para o início
da Fila. Com 16 086 URLs pendentes, uma página submetida ficou pesquisável em 3 s. Depois do `pull` é preciso
correr o `gen-proto.bat`.

**HTTPS.** O `gerar-certificado.bat` cria um certificado autoassinado em `certs/` (fora do git). Se existir, o
uvicorn arranca com SSL; os WebSockets passam a `wss://` e os cookies a `secure`.

## 5. Testes

Com a Fila, 2 Barrels, a Gateway, 1 Downloader e o servidor Web a correr.

| # | Descrição | Resultado |
|---|---|---|
| 1 | Login com o GitHub; `state` falso → 400; sem login → login e volta à pesquisa | ✔ |
| 2 | Token inválido (401) → cookie apagado e novo login; sem `segredos.json` → 503 com mensagem | ✔ |
| 3 | "Indexar 5 ficheiros do GitHub" → 5 URLs enviados à Fila e mostrados | ✔ |
| 4 | F5 depois do botão do GitHub não reenvia os URLs | ✔ |
| 5 | `gh_url=javascript:…` não aparece como link | ✔ |
| 6 | IA: análise em português a partir das citações; conta 1 pesquisa no top 10 | ✔ |
| 7 | IA com 50 citações enormes → cortado a 10 × 300; sem chave → mensagem simples | ✔ |
| 8 | Prioridade: com 16 086 URLs pendentes, URL fica pesquisável em 3 s | ✔ |
| 9 | HTTPS: pesquisa, IA e `wss://` funcionam; cookies `Secure` só em HTTPS | ✔ |
| 10 | Login com o GitHub em HTTPS | ✔ |
| 11 | 25 resultados: 10 por página, "página 1 de 3", Anterior/Seguinte corretos | ✔ |
| 12 | `?page=-1`, `?page=abc`, `?page=9` → página 1 ou mensagem, nunca erro 500 | ✔ |
| 13 | Pesquisa vazia e `/inbound` sem URL → mensagem, sem chamar a Gateway | ✔ |
| 14 | Indexar `ftp://lixo` → erro; URL repetido → "já era conhecido" | ✔ |
| 15 | Gateway ou Fila em baixo ao pesquisar/indexar → frase simples, sem exceção | ✔ |
| 16 | Título e pesquisa com HTML aparecem como texto | ✔ |
| 17 | Estatísticas: estado ao abrir; pesquisa noutro browser aparece em ~0,04 s | ✔ |
| 18 | 3 s sem atividade → nenhuma mensagem; 2.º browser a meio recebe o estado | ✔ |
| 19 | Gateway cai e volta → um aviso e religação automática | ✔ |
| 20 | Telemóvel (375 px): nenhuma página com scroll horizontal | ✔ |
| 21 | Sistema distribuído por 2 PCs (Web e b2 no PC2): b1 e b2 ACTIVE, round-robin entre PCs, índices iguais | ✔ |

## 6. Distribuição de tarefas

- **Elemento A (José Pedro):** GitHub com OAuth 2.0, análise com IA, prioridade na Fila, HTTPS, README.
- **Elemento B (Francisco Bernardo):** páginas e templates, WebSockets das estatísticas, CSS (incl. telemóvel).
- **Em comum:** esqueleto MVC, testes e relatório.
