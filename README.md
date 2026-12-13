# Googol · Motor de pesquisa distribuído (SD 2026/27, Metas 1 e 2)

Python + gRPC (Meta 1) + servidor Web FastAPI (Meta 2). Relatórios em [`docs/RELATORIO.md`](docs/RELATORIO.md) (Meta 1)
e [`docs/RELATORIO_META2.md`](docs/RELATORIO_META2.md) (Meta 2), desenho em [`docs/DESIGN.md`](docs/DESIGN.md)
e contrato entre componentes em [`protos/googol.proto`](protos/googol.proto).

Grupo: José Pedro (Elemento A) e Francisco Bernardo (Elemento B).

## Requisitos

- Windows com PowerShell (os scripts `.bat` são para Windows; em Linux/macOS usar os comandos da secção "Correr à mão").
- Python 3.12 ou 3.13.
- Portos livres (ver `config.json`): 40050 (Fila), 40051 (Gateway), 40052 e 40053 (Barrels), 8000 (Web). Se um processo não arrancar com
  `Failed to bind ... Permission denied`, o Windows pode ter o porto reservado: ver
  `netsh interface ipv4 show excludedportrange protocol=tcp` e mudar o porto no `config.json`.

## Instalar (uma vez)

Na raiz do repositório (a pasta que tem este README):

```
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\gen-proto.bat
```

- Se o `Activate.ps1` der "running scripts is disabled": `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (uma vez).
- O `gen-proto.bat` gera `src/googol_pb2.py` e `src/googol_pb2_grpc.py` a partir do `.proto`.
  Voltar a corrê-lo sempre que o `googol.proto` mudar. (Em Linux/macOS: `./gen-proto.sh`.)
- Em Linux/macOS: `python3 -m venv .venv`, `source .venv/bin/activate`, `pip install -r requirements.txt` e `sh gen-proto.sh`.
- O ZIP da entrega já inclui `src/googol_pb2*.py`; correr o gerador outra vez não faz mal.

## Correr (com os scripts)

Na raiz do repositório:

```
arrancar.bat                       # abre uma janela para cada: fila, b1, b2, gateway, downloader, cliente, web
arrancar.bat fila b1 gateway       # só os componentes indicados
limpar.bat                         # apaga os índices dos Barrels e a Fila (parar tudo antes)
```

Nomes aceites pelo `arrancar.bat`: `fila`, `b1`, `b2`, `b3`, `gateway`, `downloader`, `cliente`, `web`.
Para parar um componente, fechar a janela dele ou carregar `Ctrl+C` nela.

## Correr à mão

Cada processo num terminal próprio, todos com a `.venv` ativa e **dentro da pasta `src`**:

```
cd src
python -m queue_server
python -m barrel --id b1
python -m barrel --id b2
python -m gateway
python -m downloader        # pode haver vários
python -m client
python -m web               # servidor Web (Meta 2)
```

Ordem recomendada: Fila, Barrels, Gateway, Downloader(s), Cliente / Web.

## Usar

No Cliente:

1. **Indexar URL**: por exemplo `https://pt.wikipedia.org/wiki/Coimbra`. O Downloader começa a percorrer a página e os links.
2. **Pesquisar**: mostra 10 resultados de cada vez, ordenados pelo número de ligações recebidas; `s` (seguinte) e `a` (anterior).
3. **Ver páginas que apontam para um URL**.
4. **Estatísticas ao vivo**: top 10 de pesquisas, Barrels ativos com o tamanho do índice e o tempo médio de resposta (décimas de segundo). Só atualizam quando algo muda; `Ctrl+C` volta ao menu.

Os dados ficam em `data/`: `b1.log` e `b2.log` (índice de cada Barrel) e `queue.json` (Fila).

## Correr em 2 PCs

1. Os dois PCs na mesma rede (de preferência o hotspot de um telemóvel; a rede da universidade pode bloquear ligações entre portáteis).
2. Ver o IP de cada PC com `ipconfig` (linha "IPv4 Address").
3. Editar o `config2pc.json` (já está no repositório), igual nos dois PCs, com os IPs reais. PC1 = Fila, Gateway, b1, Downloader e Cliente; PC2 = b2 e servidor Web. Por exemplo:
   ```json
   { "queue": "192.168.1.10:40050", "gateway": "192.168.1.10:40051",
     "web": "192.168.1.20:8000",
     "barrels": [ {"id": "b1", "address": "192.168.1.10:40052"},
                  {"id": "b2", "address": "192.168.1.20:40053"} ] }
   ```
4. Em cada PC, antes de arrancar: `set GOOGOL_CONFIG=%CD%\config2pc.json` (cmd) ou
   `$env:GOOGOL_CONFIG = "$PWD\config2pc.json"` (PowerShell), e arrancar só os componentes desse PC,
   como na defesa: `arrancar.bat fila b1 gateway downloader cliente` no PC1 e `arrancar.bat b2 web` no PC2
   (o browser também no PC2, em `https://localhost:8000`, ou `http://` se não houver `certs\`).
5. Na primeira vez, permitir o acesso do Python à rede quando a Firewall do Windows perguntar.

## Acrescentar um Barrel (b3)

Acrescentar `{"id": "b3", "address": "localhost:40054"}` à lista `barrels` do `config.json`, arrancar
`arrancar.bat b3` e reiniciar a Gateway e os Downloaders. O b3 sincroniza-se com os outros (fica
`SYNCING` até acabar, e só depois recebe pesquisas).

## Estrutura

```
googol/
├── config.json          endereços e portos de todos os processos
├── protos/googol.proto  contrato gRPC
├── docs/                relatório e desenho
├── gen-proto.bat / .sh  gera src/googol_pb2*.py a partir do .proto
├── arrancar.bat         arranca componentes em janelas separadas
├── gerar-certificado.bat  certificado autoassinado para HTTPS (cria certs/, que não vai para o git)
├── segredos.example.json  modelo do segredos.json (chaves do GitHub e da IA; o verdadeiro não vai para o git)
├── limpar.bat           apaga os dados (índices e Fila)
├── data/                persistência (não vai para o git)
└── src/
    ├── common/          config, normalização de texto, outbox com retry
    ├── queue_server/    URL Queue            (Elemento A)
    ├── downloader/      Downloader           (Elemento A)
    ├── barrel/          Index Storage Barrel (A: multicast · B: índice, log e pesquisa)
    ├── gateway/         Gateway              (Elemento B)
    ├── client/          Client               (Elemento B)
    └── web/             servidor Web FastAPI (Meta 2, MVC: controllers/ services/ templates/ static/)
```

## Divisão de tarefas

Segue a 1.ª opção do enunciado (§5.3).

| | **Elemento A: José Pedro** | **Elemento B: Francisco Bernardo** |
|---|---|---|
| Pastas | `queue_server/`, `downloader/`, `common/text.py`, `common/outbox.py` | `gateway/`, `client/` |
| URL Queue | `Put`, `Take`, `Done`, `Fail`, leases, varredor, persistência | — |
| Downloader | ciclo com a Queue, fetch, parse, outbox com retry | — |
| `barrel/` | `Apply` (dedupe por MsgId), reencaminhamento, `Sync`, `Digest` | estruturas, log em disco, `Search`, `Inbound`, `Info` |
| Gateway | — | `Submit` com retry, round-robin, failover, verificação periódica, estatísticas, `WatchStats` |
| Client | — | menu, paginação, retry, estatísticas ao vivo |
| Partilhado | `googol.proto`, testes, relatório, README | idem |

## Meta 2: servidor Web (FastAPI)

Instalar as dependências novas (uma vez): `pip install -r requirements.txt`.

1. Copiar `segredos.example.json` para `segredos.json` (na raiz; não vai para o git) e preencher:
   - `github_client_id` / `github_client_secret`: criar uma OAuth App em GitHub → Settings → Developer settings →
     OAuth Apps, com os *Redirect URIs* indicados em "Login com o GitHub" (abaixo);
   - `ai_api_key`: chave da API de IA (por omissão Gemini, endpoint compatível com OpenAI).
2. Arrancar a Meta 1 (fila, barrels, gateway, downloader) e depois `arrancar.bat web` (ou `cd src; python -m web`).
3. Abrir http://localhost:8000 (ou https://localhost:8000, ver HTTPS abaixo).

**HTTPS.** Correr uma vez `.\gerar-certificado.bat` (usa o `openssl` do Git para Windows): cria `certs\googol.key`
e `certs\googol.crt`. A partir daí o `arrancar.bat web` serve em **https://localhost:8000** (os WebSockets passam a
`wss://` e os cookies do GitHub a `Secure`). O certificado é autoassinado, por isso o browser avisa na primeira vez:
"Avançadas" → "Continuar para localhost". Para voltar a HTTP: apagar a pasta `certs\` ou `set GOOGOL_HTTP=1`.

**Login com o GitHub.** O endereço de callback é calculado a partir do pedido, por isso a OAuth App tem de ter
registados **os dois** *Redirect URIs*: `http://localhost:8000/github/callback` e
`https://localhost:8000/github/callback`. Abrir o site sempre por `localhost` no PC do servidor Web, e não pelo
IP: o GitHub só aceita os endereços registados, e um login começado noutro endereço não tem o cookie do `state`.
Na defesa, o servidor Web corre na máquina #2, por isso o `segredos.json` tem de estar nessa máquina
(passado em privado, nunca pelo git).

Prioridade na Fila: os URLs pedidos por um utilizador (Gateway `Submit`: "Indexar URL" na Web/Cliente e os 5
ficheiros do GitHub) entram **à frente** na Fila (`PutRequest.priority`); os links descobertos pelos Downloaders
entram no fim. Assim um URL indexado fica pesquisável em segundos mesmo com milhares de URLs pendentes.
**Depois de cada `git pull` que mude o `googol.proto`, correr `.\gen-proto.bat`.** Com um `googol_pb2.py` antigo, o `Gateway.Submit` rebenta com `ValueError` ("no field priority").

Organização (MVC) em `src/web/`: `controllers/` (rotas HTTP e WebSocket), `services/` (Gateway por gRPC e APIs REST),
`templates/` (páginas Jinja2), `static/` (CSS e JavaScript). Elemento A: `github.py`, `ai.py`, `github_api.py`,
`ai_api.py`, `ai.js`. Elemento B: `pages.py`, `stats_ws.py`, `stats.js` e templates.
