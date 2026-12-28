# Architecture

Local betting for physical Texas Hold'em: one laptop server, 2–10 phone players.
Cards and winner evaluation stay at the table. Assets work offline after installation.
Use Python 3.11+, FastAPI, SQLite, and vanilla HTML/CSS/JavaScript.

## Code map

| File | Responsibility |
| --- | --- |
| `main.py`, `start.sh` | CLI, LAN address discovery, virtual environment launcher |
| `poker/models.py` | Dataclasses, phases, chip validation, state serialization |
| `poker/engine.py` | Betting, dealing gates, pots, settlement, scheduling, undo |
| `poker/storage.py` | SQLite snapshots, sessions, recovery links, request receipts |
| `poker/server.py` | FastAPI routes, authorization, command lock, role-specific views |
| `static/common.js` | HTTP commands, WebSocket synchronization, retries, formatting |
| `static/player.js` | Phone scoreboard, betting, dealer tasks, wake lock |
| `static/host.js` | Setup, seats, sidebars, management, host fallback controls |
| `templates/*.html`, `static/style.css` | Page structure and responsive styling |
| `tests/test_*.py` | Engine, backend, and browser suites; see [TESTING.md](TESTING.md) |

## State flow

1. A client submits a command with its state revision and unique request ID.
2. `Table.command` authorizes it under one asynchronous lock and checks receipts/revision.
3. A trial engine validates and applies the change, checking chip invariants.
4. SQLite commits the snapshot, undo history, and receipt in one transaction.
5. The server adopts the new state and broadcasts role-specific snapshots.
6. Clients render snapshots; stale state is ignored and offline actions stay disabled.

The engine imports no web, database, or frontend code. Failed commands leave state intact.
The server owns gameplay; client controls only request actions.

## Boundaries

- One active table and one server process per database; no multi-worker operation.
- Host access requires loopback access and a host cookie; phones use player cookies.
- Ordinary phone views show their own state; dealer tasks expose required settlement data.
- SQLite uses WAL and full synchronization; credentials are stored as digests.
- Restart requires an explicit host resume; keep saved-state and undo compatibility.
- `data/` contains live games; `artifacts/` contains generated test screenshots. Both are ignored.
- No external services, accounts, virtual cards, hand evaluator, or real-money payments.

Gameplay and accounting conventions live in [RULES.md](RULES.md).
