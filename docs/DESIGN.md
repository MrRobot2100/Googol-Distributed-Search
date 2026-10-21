# Googol — desenho (Meta 1)

Python 3 + gRPC. Contrato em `protos/googol.proto`; código em `src/` (um pacote por componente, ver `README.md`).
Material da cadeira usado: t05 (semânticas, idempotência), t06 (callbacks/streams), t07–t08 (reliable multicast), t04 (locks/Condition).

## 1. Decisões de base

| Decisão | Escolha | Porquê |
|---|---|---|
| Linguagem/RPC | Python + gRPC | Coberto pelo tutorial 3 das PL; BeautifulSoup para o parse de HTML |
| Grupo de Barrels | Estático, 2 membros, em `config.json` | O enunciado deixa fixar 2 réplicas; evita algoritmo de membership |
| Updates ao índice | Idempotentes (estruturas são **conjuntos**) | Retry/duplicados não estragam o ranking (t05) |
| Ordem das mensagens | Não necessária | Os updates comutam (união de conjuntos); justificar no relatório |
| Persistência | Log append-only por Barrel | Persiste e serve de base ao Sync |
| Estatísticas | Push por stream (`WatchStats`) | "Sem refrescamento periódico" |

## 2. Processos

| Processo | Porto | Estado |
|---|---|---|
| `python -m queue_server` | 50050 | fila + vistos + leases (persistido) |
| `python -m gateway` | 50051 | sem índice; só estatísticas em memória |
| `python -m barrel --id b1` | 50061 | índice completo + log |
| `python -m barrel --id b2` | 50062 | idem |
| `python -m downloader` × N | — | nenhum (só `seq` em memória) |
| `python -m client` | — | nenhum |

Todos os comandos correm dentro de `src/`. `config.json` (raiz do repo): endereços da queue, da gateway e dos barrels (id + endereço).

## 3. Barrel

```
pages   : url  -> {title, snippet}
index   : word -> set(url)          # só URLs já indexados
inbound : url  -> set(url_origem)   # backlinks; existe mesmo para URLs ainda não indexados
applied : set(MsgId)                # filtragem de duplicados (Integridade)
log     : ficheiro append-only de IndexUpdate
```
- Um `RLock` protege tudo (t04). Pesquisas e updates em threads do `ThreadPoolExecutor`.
- **Apply(update)**: se `id in applied` → ACK `duplicate=true`. Senão: escreve no log (flush) → atualiza estruturas → ACK → reencaminha aos outros Barrels (secção 5).
- **Search(terms, page)**: interseção de `index[t]` (todos os termos), ordena por `(-len(inbound[url]), url)`, devolve 10 por página + `total`. O desempate por URL mantém a paginação estável.
- **Inbound(url)**: devolve `inbound[url]` paginado.
- **Info()**: estado (`SYNCING`/`ACTIVE`), nº de páginas e palavras.
- Arranque: reconstrói as estruturas a partir do log, depois faz Sync (secção 5).
- Normalização (minúsculas, tokens com 3+ letras, tirar acentos) vive num módulo comum usado pelo Downloader **e** pela Gateway. Se for diferente, as pesquisas falham.

## 4. Downloader (vários processos em paralelo)

```
loop:
  (url, lease) = Queue.Take(my_id)        # vazio -> sleep(1)
  fetch(url, timeout=10s)                 # erro -> Queue.Fail(lease)
  parse -> title, snippet (~200 chars), words (distintas), links (absolutos, http/https, sem #fragmento)
  update = IndexUpdate(id=(my_id, seq++), ...)
  r_multicast(update)                     # secção 5
  Queue.Put(links)                        # idempotente
  Queue.Done(lease)
```
- `my_id` = nome + uuid gerado no arranque, para que um Downloader reiniciado nunca reutilize ids (cf. número de "incarnation", t05).
- Ignorar respostas que não sejam `text/html`. Limitar links por página no início, para não inundar a fila.

## 5. Reliable multicast (o ponto central da defesa)

Grupo G = {B1, B2}. B-multicast = send um-a-um com ACK e retry (slide t08); R-multicast = os Barrels reencaminham.

**Downloader (emissor):** para cada Barrel mantém um *outbox* de updates por confirmar. Uma thread reenvia com backoff (0,5 s → 5 s) até receber ACK. Se o Barrel está em baixo, o update fica no outbox. `Queue.Done` é chamado após **pelo menos 1 ACK**, para não bloquear a fila por causa de um Barrel caído. O resto fica a cargo do outbox e do reencaminhamento.

**Barrel (recetor):** na primeira receção de `m` → aplica, ACK, e reenvia `m` aos outros membros com `forwarded=true` (mesmo retry). Duplicados são filtrados por `MsgId`.

**Sync no arranque** (cobre o que se perdeu enquanto esteve em baixo):
1. `state = SYNCING` (a Gateway não lhe manda pesquisas).
2. Para o peer vivo: *pull* — `peer.Sync(known=applied)` devolve os updates em falta; *push* — `peer.Digest()` diz o que o peer tem, e o Barrel envia-lhe o que falta por `Apply`.
3. `state = ACTIVE`. Se não houver peer vivo, fica ACTIVE com o que tem.
Durante o SYNCING o `Apply` continua a ser aceite; o dedupe protege contra duplicados.

**Propriedades (t08):**

| Propriedade | Como se garante |
|---|---|
| Integridade (no máximo 1 entrega) | `applied` + filtragem de duplicados por `MsgId` |
| Validade (emissor correto acaba por entregar) | Retry do outbox até ACK |
| Agreement (se um correto entrega, todos entregam) | Reencaminhamento no 1.º recebimento + Sync/Digest no arranque |

**Custo e limites (para o relatório):** cada update é enviado até n×n vezes (n=2 é aceitável). A versão eficiente do t08 (NACK + números de sequência, sem ACK por mensagem) não é implementada. Caso limite: o Downloader morre depois de 1 ACK e esse Barrel cai antes de reencaminhar; como o log é persistente, o reencaminhamento acontece no Sync do restart.

## 6. Gateway

- `config.json` lista os Barrels. Uma thread interna chama `Info()` a cada 2 s (deteta up/down, estado, tamanhos). Isto não é refrescamento para o cliente.
- **Search(query, page)**: normaliza → termos; escolhe Barrel `ACTIVE` em round-robin; deadline 3 s; em `RpcError` marca-o como caído e tenta o seguinte; se não houver nenhum, devolve `UNAVAILABLE`. A pesquisa é idempotente, por isso o retry é seguro (t05). Mede o tempo por Barrel (média, em décimas de segundo).
- **Submit(url)** → `Queue.Put`, com retry. Idempotente.
- **Inbound(url)** → igual ao Search.
- **WatchStats**: mantém um contador `version` e uma `Condition`. Cada stream faz `while version == visto: cond.wait()` (t04) e emite um `Stats`. A versão sobe quando muda: top 10 de pesquisas, algum Barrel sobe/desce, tamanho do índice, ou média (arredondada a décimas).
- Top 10: `Counter` de queries normalizadas, em memória.

## 7. URL Queue

```
pending : deque
seen    : set                  # dedupe (evita ciclos e repetidos)
leases  : lease_id -> (url, expira_em, tentativas)
```
- `Put`: normaliza; se não está em `seen` → adiciona.
- `Take`: tira de `pending`, cria lease de 60 s.
- `Done`: apaga o lease. `Fail` ou lease expirado → volta a `pending` se `tentativas < 3`.
- Uma thread varre os leases expirados. Um único lock.
- Persiste snapshot em JSON a cada N alterações e ao terminar.
- É ponto único de falha, e assume-se isso no relatório. Mitigação: estado em disco e retry nos clientes.
- Como um URL pode ser visitado duas vezes (lease expirado), a semântica é at-least-once no crawl + updates idempotentes no Barrel (t05).

## 8. Client

Menu: indexar URL · pesquisar (n/p para paginar) · ver ligações recebidas de um resultado · estatísticas ao vivo (thread a ler `WatchStats`). Retry com backoff em `UNAVAILABLE`; o stream de estatísticas volta a subscrever se cair.

## 9. Matriz de falhas

| Falha | O que acontece | Mecanismo |
|---|---|---|
| Barrel cai durante `Apply` | Update fica no outbox; o outro Barrel reencaminha | retry + R-multicast |
| Barrel volta a arrancar | Reconstrói do log e sincroniza com o peer | Sync + Digest |
| Barrel cai a meio de uma pesquisa | Gateway repete noutro Barrel | `RpcError` → retry |
| Downloader cai a meio | Lease expira, URL volta à fila | lease |
| Downloader cai depois de 1 ACK | O Barrel que recebeu reencaminha | R-multicast |
| Queue cai | Downloaders e Gateway fazem retry; estado em disco | persistência |
| Gateway cai | Clientes fazem retry e voltam a subscrever stats | retry |
| Cliente cai | Nada fica a meio; `Submit` é idempotente | idempotência |

## 10. Divisão de trabalho (opção 1 do enunciado)

- **Elemento A:** Queue, Downloader, multicast (`Apply`/reencaminhamento/`Sync`/`Digest` no Barrel).
- **Elemento B:** Gateway, Client, `Search`/`Inbound`/`Info`/persistência no Barrel, estatísticas.
- O contrato é `protos/googol.proto`: congelar já, mudanças só por acordo. Ambos têm de saber explicar tudo na defesa.

## 11. Ordem de implementação

1. Protótipo em memória num só ficheiro (fila + índice + pesquisa + ranking por backlinks).
2. Separar em processos (Queue, 1 Barrel, Gateway, Downloader, Client) só com o caminho feliz.
3. Persistência (log) e arranque a partir do log.
4. 2.º Barrel: outbox no Downloader, reencaminhamento, Sync/Digest.
5. Failover da Gateway e dos clientes; leases na Queue.
6. Vários Downloaders; estatísticas por stream.
7. Testes, README, relatório (secções: arquitetura, multicast, RPC, tarefas, testes; ~1200 palavras).

## 12. Testes (base para a tabela pass/fail)

1. Indexar 1 URL → aparece na pesquisa com título, URL e citação.
2. Pesquisa com 2 termos devolve só páginas com ambos.
3. Ordem por ligações recebidas; paginação de 10 em 10 estável.
4. Matar B1 durante pesquisas → continuam a responder (B2).
5. Matar B1, indexar páginas, reiniciar B1 → fica com o mesmo índice que B2.
6. Matar o Downloader a meio de um URL → o URL é reprocessado.
7. Enviar o mesmo `IndexUpdate` duas vezes → backlinks inalterados.
8. Matar a Gateway e reiniciar → o cliente retoma sem erro visível.
9. Stats: só mudam quando há alteração; top 10, Barrels ativos, tempos por Barrel.
10. 3 Downloaders em paralelo → nenhum URL processado duas vezes (sem falhas).

## 13. Fora do âmbito
Stop words (só grupos de 3), robots.txt/rate limiting, ranking além de backlinks, algoritmo de membership dinâmico.
