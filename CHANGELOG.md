# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [2.0.0] - 2026-11-28

GtiCoin became **Aquila (AQL)**. The repository was renamed from `GtiCoin` to `aquila`, the
Flask backend was rewritten as a typed FastAPI package, and the React app was rebuilt as a web
wallet.

### Security

- **Anyone could spend from any address.** Addresses were random strings unrelated to the
  wallet's key, and validation checked the signature only against the key the transaction
  carried. Addresses are now derived from the public key, and a transfer is rejected unless its
  sender address belongs to the signing key.
- **Negative amounts created coins.** A transfer of −100 passed the balance check and raised the
  sender's change by 100 while the outputs still added up. Amounts must now be whole numbers
  greater than zero, and outputs must not be negative.
- **Transfers from peers were not checked.** Transactions arriving over the network went into
  the transaction pool without validation. Every transaction is now validated against the
  chain before it is accepted or relayed.
- **The transaction id was not signed**, so a signed transfer could be copied under a new id.
  The id is now part of the signed data.
- **API keys in the repository.** PubNub publish and subscribe keys were committed in
  `backend/pubsub.py`. The PubNub dependency was removed. The keys remain in the Git history and
  should be revoked if they are still active.
- **Free coins for every address.** Each new address started with 1,000 coins, so anyone could
  create money by generating addresses. On the main network addresses now start at zero and all
  coins are mined; the dev network keeps a starting balance for convenience.

### Fixed

- Coins received in a block before the recipient's own transfer in the same block were lost
  from its balance.
- The block validity check allowed any difficulty within one bit of the parent's; it now
  requires exactly the difficulty the adjustment rule gives. Timestamps must move forward and
  may not be far in the future.
- Fork choice used chain length; it now uses total proof of work.
- Signatures covered `json.dumps` output that depended on key order; they now cover canonical
  JSON.
- `GET /blockchain/range` without parameters crashed with HTTP 500; listing endpoints now
  validate their parameters, and invalid transfers return HTTP 400 with a reason.

### Changed

- Backend: Flask 1.1 and Python 3.7 replaced by a FastAPI package for Python 3.11+ with full
  type hints (mypy strict). Nodes talk to each other over HTTP (`/p2p/...`) instead of through
  PubNub.
- Command-line interface: `aquila node` (with `--peer`, `--network dev`, `--demo-data`) and
  `aquila wallet`. A node's key is stored in a PEM file and reused across restarts.
- Web wallet: React 16 with Create React App replaced by React 19, React Router 7, TypeScript
  and Vite. Pages for the wallet, sending, pending transfers and a paginated explorer, with form
  validation and error messages.
- Consensus parameters are one `ChainParams` object, so tests run on fast rules without
  sleeping.

### Added

- 123 tests (99% coverage), including one for each attack listed above, fork choice, gossip and
  sync between in-memory nodes, and the HTTP API.
- `scripts/e2e.py`, which starts three real nodes, sends coins, mines and checks that they agree.
- Web wallet unit tests (Vitest).
- GitHub Actions: lint, types, tests on Python 3.11 and 3.13, the end-to-end check, and the
  web wallet's type check, tests and build.
- Documentation: README, `docs/protocol.md`, this changelog and an MIT licence.

### Removed

- `blockchain-env/`, a Python 3.7 virtual environment committed by mistake (about 1,650 files),
  `.idea/` and `__pycache__` folders.
- The course's logo images.

## [1.0.0] - 2021-09-08

The project as built in 2021 by following David Joseph Katz's Udemy course on building a
blockchain and cryptocurrency with Python, JavaScript and React. Preserved as tag `v1.0.0`.

[2.0.0]: https://github.com/xhiti/aquila/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/xhiti/aquila/releases/tag/v1.0.0
