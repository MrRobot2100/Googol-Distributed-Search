# Googol: relatório da Meta 2

> Rascunho. As secções 1, 2, 3, 5 e 6 são do Elemento B (Francisco); a secção 4 é do Elemento A (José).
> As linhas marcadas com **[A PREENCHER]** ficam para o José.

## 1. Arquitetura

A Meta 2 acrescenta um **servidor Web em FastAPI** à frente do sistema da Meta 1. O servidor Web não guarda
índice nem fala com os Barrels: é apenas **mais um cliente gRPC da Gateway**, tal como o cliente de terminal.

```
Browser ──HTTP/WebSocket──> Servidor Web (FastAPI) ──gRPC──> Gateway ──> Barrels / Fila
                                    └──HTTPS/REST──> GitHub, Gemini
```

O código está em `src/web/` e segue o padrão **MVC**:

| Pasta / ficheiro | Papel | Conteúdo |
|---|---|---|
| `controllers/` | Controller | `pages.py` (páginas), `stats_ws.py` (WebSocket), `github.py`, `ai.py` |
| `services/` | Model | `gateway.py` (único cliente gRPC), `github_api.py`, `ai_api.py` |
| `templates/` | View | páginas Jinja2; só mostram dados, sem lógica |
| `static/` | Browser | `style.css`, `stats.js` (WebSocket), `ai.js` (pedido AJAX à IA) |
| `app.py` | | cria a aplicação e regista os routers |

**Processos, threads e sockets.** O servidor Web é um processo (`python -m web`, uvicorn). Cada pedido HTTP
das páginas corre numa thread do *thread pool* do FastAPI (as rotas são `def` normais, porque o cliente gRPC é
bloqueante). Os WebSockets correm no *event loop* do asyncio. Uma thread própria (`watch-stats`) mantém aberta a
stream gRPC das estatísticas. Para a Gateway existe um único canal gRPC (socket TCP), partilhado por todas as
threads, o que é seguro em gRPC.

**Como acrescentar uma página:** criar a função no controller com `@router.get(...)`, pedir os dados através de
`services/gateway.py` e criar o template em `templates/`.

## 2. Integração do FastAPI com o servidor RPC

O `services/gateway.py` faz as três chamadas da Meta 1: `Submit` (indexar URL), `Search` e `Inbound`, cada uma
com *timeout* (15 s no `Submit`, porque a Gateway pode tentar a Fila três vezes; 10 s nas outras). O endereço
da Gateway vem do `config.json`, por isso o servidor Web pode correr noutra máquina.

O controller `pages.py` valida tudo o que vem do browser **antes** de chamar a Gateway: página negativa ou
inválida passa a 0 (o campo é `uint32` no `.proto`), pesquisa vazia e URL em falta dão uma mensagem sem chamada
remota. Os erros gRPC (`UNAVAILABLE`, `DEADLINE_EXCEEDED`) são convertidos em frases simples; o código técnico
só aparece na consola. O utilizador nunca vê uma exceção. A paginação (10 resultados, "página X de N") também é
calculada no controller.

A única alteração ao contrato da Meta 1 foi o campo `priority` no `PutRequest` (ver secção 6 do relatório da
Meta 1).

## 3. WebSockets

A página inicial mostra, **em tempo real e sem refresh**, as 10 pesquisas mais comuns e os Barrels ativos com
o tamanho do índice e o tempo médio de resposta.

**Do lado da Gateway**, o método `WatchStats` é uma *server streaming* RPC: a Gateway espera numa `Condition`
e só envia um novo `Stats` quando algo muda (`notify_all()` depois de cada pesquisa ou mudança de estado de um
Barrel). Não há *polling*.

**No servidor Web** (`controllers/stats_ws.py`):

1. Na primeira ligação de um browser arranca **uma única** thread `watch-stats` que abre a stream. Uma stream
   por browser gastaria uma thread do *thread pool* da Gateway (32) por cada browser aberto.
2. Cada `Stats` recebido é convertido em JSON (`MessageToDict`) e comparado com o último enviado; se for igual
   não se envia nada.
3. A thread não pode fazer `await`, por isso entrega o envio ao *event loop* com
   `asyncio.run_coroutine_threadsafe`, que faz `send_text` a todos os browsers ligados.
4. Um browser que liga a meio recebe logo o último estado guardado.
5. Se a Gateway cair, envia-se um único aviso aos browsers e a thread tenta religar com espera crescente
   (1, 2, 4, 5 s). Quando a Gateway volta, as estatísticas recomeçam sozinhas.

**No browser** (`static/stats.js`) usa-se `wss://` quando a página está em HTTPS; os dados entram na página com
`textContent` (sem risco de XSS); se a ligação cair, o browser volta a ligar ao fim de 2 s.

## 4. Serviços REST e OAuth 2.0

**[A PREENCHER pelo José]** GitHub: fluxo OAuth 2.0 *authorization code* (login, `state`, callback, troca do
`code` pelo token, cookies `httponly`/`samesite`/`secure`), pesquisa de código e envio de 5 URLs à Gateway com
Post/Redirect/Get. IA: Gemini pelo endpoint compatível com OpenAI, pedida por AJAX com as citações da página.
HTTPS (se feito).

## 5. Testes

Testes feitos com 2 Barrels, Gateway, Fila e servidor Web; para a paginação foram indexadas 25 páginas de teste.

| # | Teste | Resultado esperado | Pass/Fail |
|---|---|---|---|
| 1 | Pesquisar termo com 25 resultados | 10 por página, "página 1 de 3", Seguinte | Pass |
| 2 | Navegar para a página 2 e 3 | Anterior/Seguinte corretos, sem Seguinte na última | Pass |
| 3 | `?page=-1` e `?page=abc` no endereço | Mostra a página 1, sem erro 500 | Pass |
| 4 | `?page=9` (além do fim) | Mensagem e ligação para a 1.ª página | Pass |
| 5 | Pesquisa vazia / só espaços | Mensagem, sem chamada à Gateway | Pass |
| 6 | Termo sem resultados | "Nenhuma página contém..." | Pass |
| 7 | Ligações recebidas (com e sem resultados, sem URL) | Lista paginada / mensagem | Pass |
| 8 | Indexar URL válido e repetido | "adicionado à fila" / "já era conhecido" | Pass |
| 9 | Indexar `ftp://lixo` e URL vazio | Erro a vermelho, URL fica na caixa | Pass |
| 10 | Gateway desligada durante pesquisa/indexar | Frase simples, sem exceção visível | Pass |
| 11 | Título com `<script>` | Mostrado como texto | Pass |
| 12 | WebSocket: estado inicial ao abrir a página | Top 10 e Barrels aparecem logo | Pass |
| 13 | WebSocket: pesquisa noutro browser | Estatísticas mudam em ~0,04 s | Pass |
| 14 | WebSocket: 3 s sem atividade | Nenhuma mensagem enviada | Pass |
| 15 | WebSocket: 2.º browser liga a meio | Recebe logo o estado atual | Pass |
| 16 | WebSocket: Gateway cai e volta | Um aviso; volta a atualizar sozinho | Pass |
| 17 | Pesquisas alternadas | Round-robin entre b1 e b2 visível na tabela | Pass |
| 18 | Telemóvel (375 px) | Sem scroll horizontal em nenhuma página | Pass |
| 19 | Servidor Web e Gateway em máquinas diferentes | Tudo funciona | **[A FAZER no ensaio]** |
| 20 | Login GitHub, indexar do GitHub, análise IA, HTTPS | **[A PREENCHER pelo José]** | |

## 6. Distribuição de tarefas

| Elemento | Tarefas |
|---|---|
| A (José Pedro) | Esqueleto FastAPI, GitHub OAuth 2.0 e indexação, análise com IA, prioridade na Fila, HTTPS, README |
| B (Francisco) | Páginas (pesquisa, indexar, ligações recebidas, erros), WebSockets/estatísticas em tempo real, versão para telemóvel, testes |
