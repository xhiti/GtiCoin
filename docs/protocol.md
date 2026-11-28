# Protocol

How an Aquila node decides what is valid, and how nodes keep each other up to date. The rules
are enforced in `src/aquila/` and every rule below has a test.

## Addresses and keys

- Keys are secp256k1 key pairs. Public keys travel as 33-byte compressed points in hex.
- An address is `aql` followed by the first 40 hex characters of the SHA-256 of the public key.
  A transfer is valid only if its sender address is derived from the key that signed it.
- Signatures are ECDSA with SHA-256 over the canonical JSON of the signed fields (keys sorted, no
  whitespace, UTF-8), encoded as DER in hex.

## Transactions

Aquila uses an account model. A transfer spends the sender's whole balance and returns change:

```json
{
  "id": "c23f2c396926484394bcc538951b2da6",
  "input": {
    "timestamp": 1795906138546257028,
    "amount": 1000,
    "address": "aql5a1f…",
    "public_key": "03…",
    "signature": "3045…"
  },
  "output": { "aqlf512…": 123, "aql5a1f…": 877 }
}
```

A transfer is valid when:

| Rule | Why |
| --- | --- |
| The id is 32 lowercase hex characters | Ids are compared across the chain |
| Every output address is a valid address and every amount a whole number ≥ 0 | A negative output would create coins |
| The sender address is derived from `public_key` | Only the key holder can spend |
| The outputs add up to the input amount | No coins appear or disappear |
| At least one output pays someone other than the sender | A transfer moves coins |
| The signature covers `id`, `output`, `timestamp`, `amount` and `address` | Nothing can be changed or replayed under a new id |
| The input amount equals the sender's balance on the chain | A transfer cannot be spent twice |

The mining reward has the input `{"address": "aql-mining-reward"}` and exactly one output of
`mining_reward` coins.

## Blocks

```json
{
  "height": 6, "timestamp": 1795906139702113418, "last_hash": "02ca70b7…",
  "data": [ … transactions … ], "difficulty": 6, "nonce": 16, "hash": "042979a2…"
}
```

- `hash` is the SHA-256 of the canonical JSON of the header: `height`, `timestamp`,
  `last_hash`, `difficulty`, `nonce` and `data_hash`, the SHA-256 of the transactions.
- **Proof of work.** The hash must start with `difficulty` zero bits.
- **Difficulty.** A block mined less than `mine_rate` after its parent is one bit harder than
  the parent; any other block is one bit easier, never below one bit. A block must carry exactly
  the difficulty this rule gives for its timestamp.
- **Time.** A timestamp must be later than the parent's and at most two minutes ahead of the
  receiving node's clock.
- **Transactions.** At most one mining reward and at most one transfer per sender per block; no
  transaction id may appear twice in the chain; every transfer must satisfy the rules above
  against the balances before the block.

The genesis block is built from the consensus parameters, so every node creates the same one.

## Balances

An address starts with `starting_balance` (zero on the main network, so every coin was mined).
In each block, a sender's balance becomes the change output of its transfer; everything it
receives in the same block is added on top.

## Network

Nodes talk JSON over HTTP:

| Endpoint | Purpose |
| --- | --- |
| `GET /p2p/chain` | The whole chain, for a node that is catching up |
| `POST /p2p/blocks` | Announce a block: `{"block": …, "origin": "http://…"}` |
| `POST /p2p/transactions` | Announce a pending transfer |
| `GET /p2p/peers`, `POST /p2p/peers` | Exchange peer addresses |

- A node relays a block or transfer only if it was new to it, so announcements stop once every
  node has them.
- A block that extends the tip is validated and appended. Any other unknown block means the
  node is behind or on a different fork: it downloads the announcing peer's chain, validates it
  from the genesis block, and adopts it if it carries more total work (the sum of 2^difficulty
  over its blocks). Total work, not length, decides, so a long chain of easy blocks cannot
  replace a shorter chain that took more effort.
- A node that joins asks its first peer for its chain and peer list, then announces itself to
  every peer it learned about.

## Parameters

| Parameter | Main network | Dev network (`--network dev`) |
| --- | --- | --- |
| Target block time | 4 s | 1 s |
| Genesis difficulty | 3 bits | 3 bits |
| Mining reward | 50 AQL | 50 AQL |
| Starting balance | 0 AQL | 1,000 AQL |

## What Aquila leaves out

Aquila is built to show how the parts of a blockchain fit together, not to hold real value.
Compared with production systems it has no transaction fees, no mempool or block size limits, no
persistence across restarts (a restarted node resyncs from its peers), no authentication on the
HTTP API (anyone who can reach a node can spend from its wallet), and a simple account model
in which each sender may have one transfer per block.
