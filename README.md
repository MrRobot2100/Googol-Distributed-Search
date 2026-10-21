# Googol · Motor de pesquisa distribuído (SD 2026/27, Meta 1)

Python + gRPC. O desenho completo está em [`docs/DESIGN.md`](docs/DESIGN.md) e o contrato entre
componentes em [`protos/googol.proto`](protos/googol.proto).

Entrega da Meta 1: **31 out, 20h00** (InforEstudante).

## Estrutura

```
googol/
├── config.json          endereços e portos de todos os processos
├── protos/googol.proto  contrato gRPC (só se muda por acordo dos dois)
├── docs/DESIGN.md       desenho e decisões
├── gen-proto.bat / .sh  gera src/googol_pb2*.py a partir do .proto
├── data/                ficheiros de persistência (não vão para o git)
└── src/
    ├── common/          config, normalização de texto, ajudas gRPC
    ├── queue_server/    URL Queue            (Elemento A)
    ├── downloader/      Downloader           (Elemento A)
    ├── barrel/          Index Storage Barrel (A: multicast · B: pesquisa)
    ├── gateway/         Gateway              (Elemento B)
    └── client/          Client               (Elemento B)
```

Cada componente é uma pasta com um `__main__.py` (o ponto de entrada). Quando um ficheiro
crescer, partam-no em mais módulos dentro da mesma pasta (ex.: `barrel/index.py`, `barrel/multicast.py`).

## Instalar (uma vez)

No terminal do VS Code (PowerShell), na raiz do repositório:

```
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\gen-proto.bat
```

- Se o `Activate.ps1` der "running scripts is disabled": `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (uma vez).
- Volta a correr o `gen-proto.bat` **sempre que o `googol.proto` mudar** (por exemplo, depois de um Pull).

## Correr

Cada processo num terminal próprio, todos com o `.venv` ativo e **dentro da pasta `src`**:

```
cd src
python -m queue_server
python -m barrel --id b1
python -m barrel --id b2
python -m gateway
python -m downloader        # pode haver vários
python -m client
```

Para correr em 2 PCs, mudem os `localhost` do `config.json` para os IPs certos.

## Como trabalhamos

### Divisão de tarefas

Segue a 1.ª opção do enunciado (§5.3): um elemento fica com os Downloaders e o multicast fiável,
o outro com a Gateway e a componente RPC dos Barrels.

| | **Elemento A: Ze Pedro** | **Elemento B: Francisco Bernardo** |
|---|---|---|
| Pastas | `queue_server/`, `downloader/` | `gateway/`, `client/` |
| URL Queue | `Put`, `Take`, `Done`, `Fail`, leases, varredor, persistência | — |
| Downloader | ciclo com a Queue, fetch, parse (título, citação, palavras, links), outbox + retry | — |
| `barrel/` | `Apply` (dedupe por MsgId), reencaminhamento, `Sync`, `Digest` (multicast fiável, DESIGN §5) | `Search`, `Inbound`, `Info`, persistência (log) |
| Gateway | — | `Submit`, `Search`/`Inbound` com failover, tempos por Barrel, `WatchStats` |
| Client | — | menu, paginação 10 em 10, retry, estatísticas ao vivo |
| Partilhado | `common/text.py` (normalização), `googol.proto`, testes, relatório, README | idem |

`common/` é partilhado: avisar o outro antes de mudar.

Regras:

1. **Pull antes de começar** a trabalhar.
2. **Commits pequenos**, e só de código que corre. Mensagem a dizer o que mudou (ex.: `queue: Take com leases`).
3. **Push no fim de cada sessão**, para o outro ver.
4. O **`googol.proto` é o contrato**: só se altera depois de falarem os dois. Depois de mudar, os dois correm `gen-proto.bat`.
5. No `barrel/`, cada um mexe nos seus métodos. Se precisarem de mexer na mesma parte, combinem primeiro.
6. Os dois têm de saber explicar **todo** o código na defesa, por isso mostrem um ao outro o que fizeram.

## Estado

Todos os processos arrancam, mas os métodos respondem `UNIMPLEMENTED` (marcados com `TODO` e
a secção do DESIGN correspondente). A ordem de implementação está em `docs/DESIGN.md` §11.
