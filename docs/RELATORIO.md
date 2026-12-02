# Googol: relatório da Meta 1

Sistemas Distribuídos 2026/27 · Grupo: José Pedro (Elemento A) e Francisco Bernardo (Elemento B)

## 1. Arquitetura

O Googol é um motor de pesquisa distribuído em **Python + gRPC**. O contrato entre componentes está em `protos/googol.proto`, com três serviços: `UrlQueue`, `Barrel` e `Gateway`. O código gerado (`googol_pb2*.py`) é produzido pelo `gen-proto.bat`.

| Processo | Porto | Papel |
|---|---|---|
| `queue_server` | 50050 | Fila de URLs por visitar (leases, persistência) |
| `gateway` | 50051 | Único ponto de entrada dos clientes; não guarda índice |
| `barrel --id b1` / `b2` | 50052 / 50053 | Réplicas do índice (índice invertido, backlinks, log em disco) |
| `downloader` (N) | — | Crawlers em paralelo |
| `client` | — | Interface de consola; fala só com a Gateway |

**Organização do código.** Cada componente é uma pasta em `src/` com um `__main__.py`. Em `src/common/` fica o código partilhado: `config.py` (lê o `config.json`, ou outro ficheiro indicado em `GOOGOL_CONFIG`, útil para correr em 2 PCs), `text.py` (normalização de palavras, usada pelo Downloader **e** pela Gateway), `outbox.py` (reenvio com retry, usado pelo Downloader e pelos Barrels) e `rpc.py`. Os dados persistentes ficam em `data/`.

**Fluxos principais.**
- *Indexação:* Cliente → Gateway (`Submit`) → Fila (`Put`). Cada Downloader faz `Take` à Fila, descarrega e analisa a página, e envia uma ficha (`IndexUpdate`) a cada Barrel com `Apply`. Depois envia os links à Fila (`Put`) e confirma (`Done`).
- *Pesquisa:* Cliente → Gateway (`Search`) → um Barrel `ACTIVE` (com failover) → Gateway → Cliente.

**Concorrência.** Todos os servidores usam um `ThreadPoolExecutor`. As estruturas partilhadas são protegidas por locks (`RLock` no Barrel). Há threads de fundo: o varredor de leases e a gravação periódica da Fila, os outboxes, e a verificação periódica dos Barrels na Gateway.

## 2. Replicação do índice e multicast fiável

O grupo de Barrels é estático e lido do `config.json`.

**Envio (Downloader → Barrels).** Cada ficha leva um identificador `MsgId(sender, seq)`: `sender` é único por arranque do Downloader (`dl-<uuid>`, uma nova "incarnação" de cada vez) e `seq` é crescente. O Downloader chama `Apply` em cada Barrel e espera o ACK (B-multicast com confirmação). Se um Barrel falhar, a ficha fica no **outbox** desse Barrel, que a reenvia com backoff (0,5 s até 5 s) até receber o ACK. Se nenhum Barrel confirmar, o Downloader faz `Fail` e o URL volta à Fila. Com pelo menos um ACK, faz `Put(links)` e só depois `Done`, para que, se morrer entre os dois, a página seja relida e nenhum link se perca.

**Receção (`Apply` no Barrel).** Dentro do lock:
1. se o `MsgId` já está em `applied`, responde `duplicate=true`;
2. senão, escreve a ficha no log em disco (`data/<id>.log`) **antes** de a aplicar em memória (*write-ahead logging*: o que teve ACK sobrevive a um crash);
3. atualiza `pages`, `index` e `inbound`, e responde ACK.

Se a ficha veio do Downloader (`forwarded=false`), o Barrel reencaminha uma cópia a todos os outros Barrels (com `forwarded=true`), também através de um outbox. É o **R-multicast**.

**Arranque.** O Barrel relê o seu log (descartando uma última linha incompleta) e fica `SYNCING`. Depois pede a cada colega as fichas que lhe faltam (`Sync`, enviando os ids que já tem) e envia-lhe as que só ele tem (comparando com o `Digest` do colega). No fim passa a `ACTIVE`. Um Barrel novo (b3) usa o mesmo mecanismo.

**Propriedades (aula t08).**
- *Integridade:* cada ficha é aplicada no máximo uma vez, graças ao filtro `applied`.
- *Validade:* o que é enviado acaba por chegar, graças ao outbox com retry e ao `Fail`/lease.
- *Agreement:* se um Barrel aplica uma ficha, os outros também a aplicam, graças ao reencaminhamento e ao `Sync` no arranque.

As estruturas do índice são conjuntos, por isso aplicar duas vezes a mesma página (mesmo com ids diferentes) não altera o ranking: as operações são **idempotentes**.

**Custos e limitações.**
- Cada ficha chega a cada Barrel duas vezes (do Downloader e do colega), o que dá O(n²) mensagens. É o custo do R-multicast básico, e não implementámos a versão com NACKs e números de sequência.
- Os outboxes estão em memória. Se um processo morrer com fichas pendentes, o `Sync` no próximo arranque cobre a falta.
- Não garantimos ordem entre fichas, nem é necessária, porque as atualizações são comutativas (uniões de conjuntos).
- Para acrescentar um Barrel é preciso atualizá-lo no `config.json` e reiniciar a Gateway e os Downloaders.

**Fila.** Cada `Take` cria um lease de 60 s. Um varredor (de 5 em 5 s) devolve à fila os leases expirados, até 3 tentativas por URL. O conjunto `seen` torna o `Put` idempotente. O estado grava-se em `data/queue.json` de 5 em 5 s e ao terminar, com escrita atómica (ficheiro temporário + `os.replace`), e os URLs emprestados voltam à fila. Os Downloaders toleram a Fila em baixo: repetem o `Take` de 2 em 2 s e, se o `Put`, `Done` ou `Fail` falharem, deixam o lease expirar.

## 3. Componente RPC e failover

| Serviço | Método | Descrição |
|---|---|---|
| UrlQueue | `Put`, `Take`, `Done`, `Fail` | Juntar URLs (dedupe), emprestar com lease, confirmar, devolver |
| Barrel | `Apply` | Receber uma ficha (multicast) |
| | `Search` | Páginas com **todos** os termos, ordenadas por (−nº de ligações recebidas, URL), 10 por página |
| | `Inbound` | Páginas que apontam para um URL |
| | `Info` | Estado (`SYNCING`/`ACTIVE`) e tamanhos |
| | `Sync`, `Digest` (streams) | Fichas em falta / ids já aplicados |
| Gateway | `Submit`, `Search`, `Inbound` | Pedidos do Cliente |
| | `WatchStats` (stream) | Estatísticas em tempo real |

**Semântica.** Usamos *at-least-once* (retry com timeout) apenas sobre operações idempotentes: `Put` (por causa do `seen`), `Apply` (por causa do `applied`), e `Search`, `Inbound` e `Info`, que só leem. Assim, repetir um pedido cujo resultado se desconhece (aula t05) é sempre seguro.

**Failover na Gateway.**
- Uma thread chama `Info` a cada Barrel de 2 em 2 s (timeout de 1 s) e mantém o estado de cada um.
- As pesquisas vão em **round-robin** para os Barrels vivos e `ACTIVE`. Os que estão em `SYNCING` ficam de fora, porque ainda não têm os dados todos.
- Se a chamada falhar (`RpcError` ou timeout de 3 s), a Gateway marca o Barrel como morto e repete no seguinte. Se nenhum responder, devolve `UNAVAILABLE`.
- No `Submit`, se a Fila falhar, a Gateway tenta 3 vezes com backoff exponencial (0,5, 1 e 2 s).

**Estatísticas.**
- A Gateway conta as pesquisas (com as palavras normalizadas e ordenadas) para o top 10, e mede o tempo de resposta de cada Barrel, em décimas de segundo.
- Cada alteração (uma pesquisa, ou um Barrel que cai, volta ou cresce) incrementa uma versão e faz `notify_all` numa `Condition`.
- O `WatchStats` é um *server stream*: envia logo o estado atual e depois só quando a versão muda. O `wait_for` tem um timeout de 1 s apenas para detetar clientes desligados; não há refrescamento periódico.

**Cliente.** Se a Gateway estiver indisponível, repete o pedido até 3 vezes (com 2 s e 4 s de espera), e o stream das estatísticas volta a ligar-se sozinho.

Escolhemos gRPC (tutorial 3) porque o contrato `.proto` tornou explícita a interface entre os dois elementos do grupo e oferece streams nativos. Em contrapartida, não temos um *name server*: os endereços estão fixos no `config.json`.

## 4. Distribuição de tarefas

Seguimos a 1.ª opção do enunciado (§5.3).
- **Elemento A (José Pedro):** URL Queue, Downloader, normalização de texto, e no Barrel o `Apply`, o reencaminhamento, o `Sync` e o `Digest`.
- **Elemento B (Francisco Bernardo):** Gateway e Cliente, e no Barrel as estruturas, a persistência em log, o `Search`, o `Inbound` e o `Info`.
- **Em comum:** o contrato `.proto`, os testes e o relatório.

## 5. Testes

Testes feitos com todos os processos a correr (Fila, 2 Barrels, Gateway, Downloaders e Cliente), provocando as falhas indicadas.

| # | Descrição | Resultado |
|---|---|---|
| 1 | `Submit` de um URL novo → "adicionado"; repetido (outra forma) → "já era conhecido"; texto inválido → recusado | ✔ |
| 2 | Um Downloader indexa uma página e os dois Barrels dão ACK | ✔ |
| 3 | Pesquisa com 2 termos devolve só páginas com ambos, ordenadas por ligações recebidas | ✔ |
| 4 | Paginação de 10 em 10 (seguinte/anterior) sem repetidos | ✔ |
| 5 | `Inbound` lista as páginas que apontam para um URL | ✔ |
| 6 | Round-robin: pesquisas seguidas alternam entre b1 e b2 | ✔ |
| 7 | Failover: com o b1 desligado, as pesquisas são respondidas pelo b2 sem erro no Cliente | ✔ |
| 8 | O b1 volta: a Gateway deteta-o (≤ 2 s) e volta a usá-lo | ✔ |
| 9 | Barrel reiniciado relê o log e mantém o mesmo número de páginas | ✔ |
| 10 | `Sync`: b2 desligado enquanto se indexa; ao voltar fica com as mesmas páginas que o b1 | ✔ |
| 11 | Outbox: fichas para um Barrel em baixo são entregues quando ele volta | ✔ |
| 12 | Reencaminhamento: uma ficha aplicada só num Barrel chega ao outro | ✔ |
| 13 | Lease: Downloader terminado a meio → o URL volta à Fila e é reprocessado | ✔ |
| 14 | Fila reiniciada retoma `pending` e `seen` de `data/queue.json` | ✔ |
| 15 | Fila em baixo no `Submit` → 3 tentativas e depois `UNAVAILABLE` | ✔ |
| 16 | Gateway reiniciada a meio de uma pesquisa → o Cliente repete e conclui | ✔ |
| 17 | Estatísticas ao vivo: só atualizam quando algo muda (top 10, Barrels, tempos) | ✔ |
| 18 | 3 Downloaders em paralelo sem URLs processados duas vezes | ✔ |
| 19 | Fila desligada e religada com Downloaders a correr → os Downloaders esperam e retomam | ✔ |
| 20 | Barrel novo (b3) acrescentado ao config sincroniza e fica com as mesmas páginas | ✔ |
| 21 | Sistema distribuído por 2 PCs (Barrels em PCs diferentes) | Por ensaiar (antes da defesa) |

## 6. Alteração ao contrato na Meta 2: prioridade na Fila

**Problema.** A Fila é FIFO. Com o crawl a correr, acumula milhares de links descobertos pelos Downloaders (mais de 16 000 nos nossos testes). Um URL pedido por um utilizador ("Indexar URL", ou os 5 ficheiros do GitHub da Meta 2) ia para o fim e só era visitado horas depois.

**Alteração.** Acrescentámos `bool priority = 2` ao `PutRequest`. A Gateway (`Submit`) envia `priority=True`, e os Downloaders continuam a enviar `false` (o valor por omissão). Com prioridade, a Fila põe os URLs novos **no início** (`appendleft`, pela ordem pedida); se o URL já estava à espera, passa para o início. Os links descobertos continuam a ir para o fim. Resultado: com 16 086 URLs pendentes, uma página submetida ficou pesquisável em 3 s.

**Compatibilidade.** O campo é novo e opcional (proto3), por isso o formato na rede é compatível: uma Fila antiga ignora-o e um Downloader antigo continua a funcionar. Mas o código gerado tem de estar atualizado em cada máquina. Com um `googol_pb2.py` antigo, o `Gateway.Submit` rebenta ao construir `PutRequest(priority=True)` (`ValueError: Protocol message PutRequest has no "priority" field`). Por isso, depois de cada `git pull` que mude o `.proto`, é obrigatório correr o `gen-proto.bat`. O cabeçalho do `.proto` diz que as alterações ao contrato são feitas por acordo. Esta foi feita pelo Elemento A e comunicada ao Elemento B depois do commit.

**Limitação conhecida.** O `Put` com prioridade não faz nada a um URL que já foi visitado, nem a um que está nesse momento a ser processado por um Downloader (com lease ativo). Nos dois casos, a resposta é a mesma: "já era conhecido". Distinguir os casos exigiria um campo novo no `PutReply` e uma mensagem diferente na Gateway (outra alteração ao contrato).
