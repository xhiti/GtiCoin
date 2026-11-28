"""Blocks and proof of work."""

from __future__ import annotations

import copy
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from aquila.crypto import hash_json, meets_difficulty
from aquila.params import ChainParams

Clock = Callable[[], int]

_FIELDS = ("height", "timestamp", "last_hash", "data", "difficulty", "nonce", "hash")
GENESIS_LAST_HASH = "0" * 64


class BlockError(ValueError):
    """A block breaks a consensus rule."""


def adjust_difficulty(last: Block, timestamp: int, params: ChainParams) -> int:
    """Difficulty of a block mined at ``timestamp`` on top of ``last``.

    One bit harder if it came faster than the target rate, one bit easier otherwise, never
    below one bit.
    """
    if timestamp - last.timestamp < params.mine_rate_ns:
        return last.difficulty + 1
    return max(1, last.difficulty - 1)


def block_hash(
    height: int, timestamp: int, last_hash: str, data_hash: str, difficulty: int, nonce: int
) -> str:
    """Hash of a block header. The transactions are committed to through ``data_hash``."""
    return hash_json(
        {
            "height": height,
            "timestamp": timestamp,
            "last_hash": last_hash,
            "data_hash": data_hash,
            "difficulty": difficulty,
            "nonce": nonce,
        }
    )


@dataclass
class Block:
    """A block: a header with proof of work, and the transactions it records."""

    height: int
    timestamp: int
    last_hash: str
    data: list[dict[str, Any]]
    difficulty: int
    nonce: int
    hash: str

    @property
    def work(self) -> int:
        """Expected number of hashes needed to find this block."""
        return int(2**self.difficulty)

    def computed_hash(self) -> str:
        return block_hash(
            self.height,
            self.timestamp,
            self.last_hash,
            hash_json(self.data),
            self.difficulty,
            self.nonce,
        )

    def to_dict(self) -> dict[str, Any]:
        return {name: copy.deepcopy(getattr(self, name)) for name in _FIELDS}

    @classmethod
    def from_dict(cls, data: Any) -> Block:
        """Build a block from untrusted JSON, checking field names and types."""
        if not isinstance(data, dict) or set(data) != set(_FIELDS):
            raise BlockError(f"A block needs exactly the fields {', '.join(_FIELDS)}")
        for name in ("height", "timestamp", "difficulty", "nonce"):
            value = data[name]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise BlockError(f"Block {name} must be a non-negative integer")
        for name in ("last_hash", "hash"):
            if not isinstance(data[name], str):
                raise BlockError(f"Block {name} must be a string")
        if not isinstance(data["data"], list) or not all(isinstance(t, dict) for t in data["data"]):
            raise BlockError("Block data must be a list of transactions")
        return cls(**copy.deepcopy(data))

    @classmethod
    def genesis(cls, params: ChainParams) -> Block:
        """The first block of the network. Every node builds the same one."""
        difficulty = params.genesis_difficulty
        digest = block_hash(0, 0, GENESIS_LAST_HASH, hash_json([]), difficulty, 0)
        return cls(0, 0, GENESIS_LAST_HASH, [], difficulty, 0, digest)

    @classmethod
    def mine(
        cls,
        last: Block,
        data: list[dict[str, Any]],
        params: ChainParams,
        clock: Clock = time.time_ns,
    ) -> Block:
        """Search nonces until the block hash meets the difficulty.

        The timestamp, and with it the difficulty, is refreshed on every attempt, so a block
        that takes long to find ends up easier.
        """
        height = last.height + 1
        data_hash = hash_json(data)
        nonce = 0
        while True:
            timestamp = max(clock(), last.timestamp + 1)
            difficulty = adjust_difficulty(last, timestamp, params)
            digest = block_hash(height, timestamp, last.hash, data_hash, difficulty, nonce)
            if meets_difficulty(digest, difficulty):
                return cls(
                    height, timestamp, last.hash, copy.deepcopy(data), difficulty, nonce, digest
                )
            nonce += 1

    def validate_header(self, last: Block, params: ChainParams, now: int | None = None) -> None:
        """Check that this block may follow ``last``; raise :class:`BlockError` if not.

        Transactions are checked separately by the chain, which knows the balances.
        """
        if self.height != last.height + 1:
            raise BlockError("The block height must follow the previous block")
        if self.last_hash != last.hash:
            raise BlockError("The block last_hash must be correct")
        if self.timestamp <= last.timestamp:
            raise BlockError("The block timestamp must be later than the previous block")
        if now is not None and self.timestamp > now + params.max_future_drift_ns:
            raise BlockError("The block timestamp is too far in the future")
        if self.difficulty != adjust_difficulty(last, self.timestamp, params):
            raise BlockError("The block difficulty does not follow the adjustment rule")
        if self.hash != self.computed_hash():
            raise BlockError("The block hash must be correct")
        if not meets_difficulty(self.hash, self.difficulty):
            raise BlockError("The proof of work requirement was not met")
