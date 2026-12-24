# budgetgate

[![CI](https://github.com/andypaling/budgetgate/actions/workflows/ci.yml/badge.svg)](https://github.com/andypaling/budgetgate/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Rust 2024](https://img.shields.io/badge/rust-2024_edition-orange.svg)](https://doc.rust-lang.org/edition-guide/rust-2024/)

A limits gateway with a Rust core. Reserve against a budget, then commit
or release; concurrent reserves never exceed the limit.

## Quickstart

```python
import asyncio
from budgetgate import BudgetExceeded, Store
from budgetgate.client import Client
from budgetgate.gateway import Gateway


async def main() -> None:
    async with Gateway(Store(), port=7878), await Client.connect(port=7878) as client:
        await client.set_limit("acct-1", 1_000)  # minor units, e.g. pence
        rid = await client.reserve("acct-1", 400)  # hold 400 against the limit
        await client.commit(rid, 350)  # settle for 350; 50 freed
        print(await client.view("acct-1"))
        # BudgetView(limit=1000, used=350, committed=350, reserved=0)

        try:
            await client.reserve("acct-1", 700)
        except BudgetExceeded as e:
            print(e)  # budget exceeded: requested: 700, available: 650


asyncio.run(main())
```

## Running the gateway

```sh
budgetgate serve --limit team-a=50000 --limit team-b=20000
```

Starts the gateway on `127.0.0.1:7878` with those budgets. Clients can connect with `Client.connect()`. Use `--host`/`--port` to change the address and `--log-level` (or `BUDGETGATE_LOG_LEVEL`) for logging.

## Architecture

```mermaid
%%{init: {"flowchart": {"htmlLabels": false}}}%%
flowchart TB
    C1[Client] -- TCP --> F
    C2[Client] -- TCP --> F
    subgraph G [Gateway · asyncio]
        F[Framing] --> D[Codec] --> S[Session]
    end
    S --> R[(budgetcore\nRust store)]
```
## Protocol

Custom RPC over TCP: a 4-byte preamble (BG, wire version, format byte), then length-prefixed frames (4-byte big-endian length, max 64 KiB). Payloads are JSON (`J`) or Protocol Buffers (`P`, `uv sync --extra protobuf`).

## Performance

Protobuf vs JSON codec (`benchmark/codec_benchmark.py`, µs per message):

| message | JSON / protobuf bytes | encode µs | decode µs |
|---|---|---|---|
| commit | 100 / 25 | 20.7 / 3.1 | 8.0 / 5.4 |
| reserve_ok | 80 / 22 | 18.7 / 2.7 | 6.7 / 4.8 |
| view_ok | 87 / 14 | 9.5 / 3.2 | 6.9 / 4.6 |

End to end (`benchmark/load.py`, 8 connections, closed-loop, client and gateway on one
machine): JSON 16.8k req/s at p50 472 µs, protobuf 24.6k req/s at p50 304 µs.

A client disconnecting with 100k reservations stalled other connections for 68 ms; batched release cut that to 11 ms.

## Limitations

In-memory only (a restart clears usage), no authentication or TLS, single process.

## Roadmap

- Crash recovery (wrtie ahaed log)
- Reservation expirary
- Client sessions - such that after reconnect, prior reservations can be committed / released
- Idempotent commit
- Authentication
