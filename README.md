# Googol - Distributed Search Engine 🔎🌐

## Overview

This project is a full implementation of **Googol**, a distributed web search engine developed in **Python** for the
*Distributed Systems* course at the University of Coimbra. It crawls web pages, builds a replicated inverted index
and answers searches ranked by relevance (number of incoming links), while staying available when components fail.

The system is split into independent processes that talk to each other through **gRPC**: a URL Queue, parallel
Downloaders (crawlers), replicated Index Storage Barrels, a Gateway and a console Client. On top of it, a
**FastAPI web server** adds a browser interface with real-time statistics over **WebSockets**, a **GitHub OAuth 2.0**
integration and an **AI-generated analysis** of the results through a REST API.

Group project by **José Pedro** and **Francisco Bernardo**.

## ⚙️ Key Features

### Distributed Crawling & Indexing

- **URL Queue with Leases:** Downloaders take URLs on a 60 s lease. A background sweeper puts expired leases back
  in the queue (up to 3 attempts), so a crashed Downloader never loses work. A `seen` set prevents duplicates.
- **Atomic Persistence:** The queue is saved every 5 s to a temporary file and swapped in with `os.replace`, so a
  crash never leaves a half-written file.
- **Parallel Downloaders:** Any number of crawlers fetch and parse pages (title, quote, words, links) and only
  acknowledge a URL to the queue after it was delivered to the index (*at-least-once*).
- **Request Priority:** URLs submitted by users enter at the **front** of the queue, through a backwards-compatible
  `priority` field in the `.proto` contract. A submitted page becomes searchable in ~3 s even with 16 000 URLs pending.

### Replication & Fault Tolerance

- **Reliable Multicast:** Every index update is sent to all Barrels through a per-Barrel *outbox* with retries and
  exponential backoff (0.5 s → 5 s). Barrels re-forward each update once (R-multicast), so an update reaches all
  replicas even if the sender crashes.
- **Idempotent Updates:** Each update carries a unique `MsgId (sender, seq)`; duplicates are discarded, so
  retransmissions are always safe.
- **Write-Ahead Log:** Barrels write every update to disk before applying it in memory and rebuild their index from
  the log on restart.
- **Anti-Entropy Sync:** A restarted or new Barrel stays `SYNCING` while it pulls missing updates from its peers
  (`Sync` + `Digest`), and only then becomes `ACTIVE` and starts answering searches (eventual consistency).
- **Load Balancing & Failover:** The Gateway spreads searches across active Barrels (round-robin) and transparently
  retries on another replica when one fails.

### Web Interface (FastAPI)

- **MVC Architecture:** `controllers/` (HTTP and WebSocket routes), `services/` (gRPC and REST clients),
  `templates/` (Jinja2) and `static/` (CSS and JavaScript).
- **Real-Time Statistics:** Top 10 searches, active Barrels with index sizes and average response times, pushed to
  the browser over WebSockets from a gRPC server-streaming call (no polling).
- **Paginated Results:** 10 results per page, plus the list of pages linking to a given URL.

### REST Integrations & Security

- **GitHub OAuth 2.0 (implemented by hand):** Authorization-code flow with a random `state` checked with
  `compare_digest` (CSRF protection) and a server-to-server code-for-token exchange, so the `client_secret` never
  reaches the browser.
- **Index Files from GitHub:** Calls the GitHub REST API (`/search/code`) with a Bearer token and sends 5 matching
  files to the crawler. Uses **Post/Redirect/Get** so a page refresh never resubmits.
- **AI-Generated Analysis:** The results page loads instantly and requests an analysis of the result quotes via
  **AJAX**. The server calls a *chat completions* REST API (Gemini via its OpenAI-compatible endpoint), with input
  limits and graceful degradation if the AI is unavailable.
- **Hardened Web Layer:** HTTPS with TLS, cookies set as `HttpOnly`, `Secure` and `SameSite=Lax`, open-redirect
  validation, and AI output written with `textContent` to prevent XSS.

## 🛠️ Tech Stack

- **Language:** Python 3.12+
- **Frameworks & Libraries:** gRPC / Protocol Buffers, FastAPI, Uvicorn, Jinja2, Requests, BeautifulSoup
- **Tools:** Git, OpenSSL, VS Code
- **Concepts:** RPC, Reliable Multicast, Replication, Fault Tolerance, Eventual Consistency, Leases, Write-Ahead
  Logging, WebSockets, REST, OAuth 2.0, TLS/HTTPS, MVC.

## 🚀 How to Run

> Scripts are for Windows (PowerShell/cmd). On Linux/macOS use `gen-proto.sh` and the manual commands below.
> Full instructions (in Portuguese) are in [`docs/INSTRUCOES.md`](docs/INSTRUCOES.md).

### 1. Install

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\gen-proto.bat            # generates the gRPC stubs from protos/googol.proto
```

### 2. Start the System

```bash
arrancar.bat                          # one window per component: queue, b1, b2, gateway, downloader, client, web
arrancar.bat fila b1 gateway          # or only some of them
```

Or by hand, each in its own terminal inside `src/`:

```bash
python -m queue_server
python -m barrel --id b1
python -m barrel --id b2
python -m gateway
python -m downloader        # run as many as you want
python -m client            # console client
python -m web               # web server
```

### 3. Enable the Web Features (optional)

```bash
copy segredos.example.json segredos.json   # fill in the GitHub OAuth App and AI API keys (never committed)
.\gerar-certificado.bat                    # self-signed certificate -> the web server starts on HTTPS
```

Then open **https://localhost:8000** (or `http://` without a certificate).

### 4. Run on Two Machines

Set the real IPs in `config2pc.json` on both machines and point the processes to it:

```bash
$env:GOOGOL_CONFIG = "$PWD\config2pc.json"
.\arrancar.bat fila b1 gateway downloader cliente      # machine 1
.\arrancar.bat b2 web                                  # machine 2
```

## 📄 Documentation

- [`docs/DESIGN.md`](docs/DESIGN.md) - design decisions and failure matrix
- [`docs/RELATORIO.md`](docs/RELATORIO.md) - report, part 1 (gRPC system)
- [`docs/RELATORIO_META2.md`](docs/RELATORIO_META2.md) - report, part 2 (web server)
- [`protos/googol.proto`](protos/googol.proto) - gRPC contract between components

## 👥 Authors

- **José Pedro** - URL Queue, Downloader, reliable multicast and Barrel sync; GitHub OAuth 2.0, AI analysis, queue
  priority and HTTPS
- **Francisco Bernardo** - Barrel index and search, Gateway, Client; web pages, WebSockets and real-time statistics
