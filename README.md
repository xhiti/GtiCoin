# Aquila

[![CI](https://github.com/xhiti/aquila/actions/workflows/ci.yml/badge.svg)](https://github.com/xhiti/aquila/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-3776AB)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Aquila (AQL)** is a small proof-of-work cryptocurrency built to show how a blockchain works end
to end: signed transfers, mining with adjustable difficulty, nodes that gossip blocks and agree on
the heaviest chain, and a web wallet to use it all.

![The Aquila web wallet](docs/screenshots/wallet.png)

> **Background.** This started in 2021 as *GtiCoin*, built by following David Joseph Katz's
> [Udemy course](https://www.udemy.com/course/python-js-react-blockchain/) on building a
> blockchain and cryptocurrency with Python, JavaScript and React. In 2026 it was renamed
> Aquila and rewritten: a typed FastAPI node, a TypeScript wallet, and fixes for several flaws
> in the original, including one that let anyone spend from any address. The 2021 version is
> preserved as tag [`v1.0.0`](https://github.com/xhiti/aquila/tree/v1.0.0), and
> [`CHANGELOG.md`](CHANGELOG.md) lists what changed and why.

## Features

- **Real ownership.** Addresses are derived from secp256k1 public keys, and every transfer is
  ECDSA-signed over canonical JSON. Only the key holder can spend, and nothing in a signed
  transfer can be changed or replayed.
- **Proof of work** with per-block difficulty adjustment towards a target block time.
- **Consensus by total work.** Nodes adopt the valid chain that took the most work to build,
  not merely the longest one.
- **Peer-to-peer over HTTP.** Nodes announce blocks and transfers to each other, catch up when
  they fall behind, and resolve forks, with no third-party service in between.
- **Web wallet and explorer** in React and TypeScript: balance, sending with validation,
  pending transfers, mining, and a paginated block explorer.
- **Tested rules.** 123 tests cover every consensus rule, including one per attack the 2021
  version allowed; an end-to-end check runs three real nodes in CI.

## Quick start

Requires Python 3.11+ and Node.js 20+.

```bash
git clone https://github.com/xhiti/aquila.git
cd aquila
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Terminal 1: a node on the dev network, with a few sample blocks
aquila node --network dev --port 5000 --demo-data

# Terminal 2: a second node that joins the first
aquila node --network dev --port 5001 --wallet .aquila/second.pem --peer http://127.0.0.1:5000

# Terminal 3: the web wallet, connected to the first node
cd frontend && npm ci && npm run dev      # http://localhost:5173
```

Mine a block on either node and watch it appear on the other. The node's interactive API
documentation is at <http://127.0.0.1:5000/docs>.

```bash
curl -X POST http://127.0.0.1:5001/api/mine
curl http://127.0.0.1:5000/api/status
```

`make help` lists shortcuts for all of this (`make node`, `make peer`, `make wallet`).

### Node options

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` / `--host` | `5000` / `127.0.0.1` | Where the API listens |
| `--peer URL` | none | Join the network through this node (repeatable) |
| `--network` | `main` | `main`, or `dev` for 1-second blocks and 1,000 AQL per new address |
| `--wallet PATH` | `.aquila/wallet.pem` | The node's private key, created if missing |
| `--public-url URL` | `http://HOST:PORT` | Address other nodes use to reach this one |
| `--cors-origin ORIGIN` | `http://localhost:5173` | Web app allowed to call the API (repeatable) |
| `--demo-data` | off | Mine a few blocks of sample transfers on start |

The web wallet reads the node URL from `VITE_API_URL` (see `frontend/.env.example`).

## How it works

```text
             ┌──────────────── node ─────────────────┐
 web wallet ─┤ /api   wallet, send, mine, explorer   │
             │ /p2p   chain, blocks, transfers, peers├──── other nodes
             │                                       │
             │ Blockchain  ── validated blocks,      │
             │                balances, total work   │
             │ Mempool     ── one pending transfer   │
             │                per sender, validated  │
             │ Wallet      ── secp256k1 key (PEM)    │
             └───────────────────────────────────────┘
```

| Module | Responsibility |
| --- | --- |
| `params` | Consensus parameters: target block time, difficulty, reward, starting balance |
| `crypto` | Canonical JSON, SHA-256, proof-of-work checks |
| `wallet` | Keys, address derivation, signing and verification |
| `transaction` | Transfers and rewards, and the rules each must satisfy on its own |
| `block` | Headers, mining and difficulty adjustment |
| `chain` | Validation against balances, the ledger, fork choice by total work |
| `mempool` | Pending transfers, validated before they are admitted |
| `node` | Sending, mining, gossip, sync and peers, thread-safe |
| `api` | FastAPI app: `/api` for wallets, `/p2p` for nodes |
| `network`, `cli` | HTTP transport between nodes; the `aquila` command |

Every rule a block or transfer must satisfy, and how nodes stay in sync, is documented in
[`docs/protocol.md`](docs/protocol.md).

![The block explorer](docs/screenshots/explorer.png)

## Project layout

```text
aquila/
├── src/aquila/            the node (Python package)
├── tests/                 123 tests: rules, attacks, gossip and sync, HTTP API, CLI
├── scripts/e2e.py         three real nodes over HTTP, checked in CI
├── frontend/              web wallet (React 19, TypeScript, Vite)
├── docs/protocol.md       consensus rules and network protocol
├── .github/workflows/     CI: lint, types, tests, end-to-end, wallet build
├── pyproject.toml
├── Makefile
└── CHANGELOG.md
```

## Development

```bash
make install   # editable install with ruff, mypy and pytest
make lint      # ruff and mypy (strict)
make test      # pytest with coverage
make e2e       # three real nodes: send, mine, agree
cd frontend && npm run typecheck && npm test && npm run build
```

## Limitations

Aquila is for learning. It has no transaction fees, no persistence across restarts (a node
resyncs from its peers), and no authentication on the HTTP API, so anyone who can reach a node
can spend from that node's wallet. Run nodes on a trusted network, and do not use the coin for
anything of value. See [`docs/protocol.md`](docs/protocol.md#what-aquila-leaves-out).

## License

[MIT](LICENSE). The project began as coursework following David Joseph Katz's Udemy course;
the 2026 code is a rewrite.
