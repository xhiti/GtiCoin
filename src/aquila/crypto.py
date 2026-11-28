"""Hashing and serialisation primitives shared by blocks, transactions and wallets."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(data: Any) -> bytes:
    """Serialise ``data`` the same way on every node: sorted keys, no whitespace, UTF-8.

    Hashes and signatures are computed over these bytes, so two nodes that hold equal data
    always compute equal hashes, whatever order the keys arrived in.
    """
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def sha256_hex(data: bytes) -> str:
    """SHA-256 digest of ``data`` as 64 lowercase hexadecimal characters."""
    return hashlib.sha256(data).hexdigest()


def hash_json(data: Any) -> str:
    """SHA-256 of the canonical JSON form of ``data``."""
    return sha256_hex(canonical_json(data))


def leading_zero_bits(hex_digest: str) -> int:
    """Count the zero bits at the start of a hexadecimal digest."""
    bits = len(hex_digest) * 4
    value = int(hex_digest, 16)
    return bits - value.bit_length()


def meets_difficulty(hex_digest: str, difficulty: int) -> bool:
    """Whether a digest starts with at least ``difficulty`` zero bits (the proof of work)."""
    return leading_zero_bits(hex_digest) >= difficulty
