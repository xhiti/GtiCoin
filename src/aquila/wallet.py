"""Keys, addresses and signatures.

An address is derived from the public key (``aql`` followed by 40 hex characters of its
SHA-256), so only the holder of the matching private key can spend from it. The 2021 version
gave each wallet a random address unrelated to its key, which let anyone sign a transfer out of
any address with their own key.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from aquila.crypto import canonical_json, sha256_hex

ADDRESS_PREFIX = "aql"
ADDRESS_PATTERN = re.compile(r"aql[0-9a-f]{40}")
_CURVE = ec.SECP256K1()


def address_from_public_key(public_key_hex: str) -> str:
    """Derive the address that belongs to a compressed public key given in hex."""
    return ADDRESS_PREFIX + sha256_hex(bytes.fromhex(public_key_hex))[:40]


def is_address(value: object) -> bool:
    """Whether ``value`` is a well-formed Aquila address."""
    return isinstance(value, str) and ADDRESS_PATTERN.fullmatch(value) is not None


def verify_signature(public_key_hex: str, data: Any, signature_hex: str) -> bool:
    """Check that ``signature_hex`` signs ``data`` with the key ``public_key_hex``.

    Malformed keys or signatures count as invalid rather than raising, because they arrive from
    the network.
    """
    try:
        public_key = ec.EllipticCurvePublicKey.from_encoded_point(
            _CURVE, bytes.fromhex(public_key_hex)
        )
        public_key.verify(
            bytes.fromhex(signature_hex), canonical_json(data), ec.ECDSA(hashes.SHA256())
        )
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


class Wallet:
    """A secp256k1 key pair and the address derived from it."""

    def __init__(self, private_key: ec.EllipticCurvePrivateKey | None = None) -> None:
        self._private_key = private_key or ec.generate_private_key(_CURVE)
        self.public_key = (
            self._private_key.public_key()
            .public_bytes(
                encoding=serialization.Encoding.X962,
                format=serialization.PublicFormat.CompressedPoint,
            )
            .hex()
        )
        self.address = address_from_public_key(self.public_key)

    def __repr__(self) -> str:
        return f"Wallet(address={self.address!r})"

    def sign(self, data: Any) -> str:
        """Sign the canonical JSON form of ``data``; returns a DER signature in hex."""
        return self._private_key.sign(canonical_json(data), ec.ECDSA(hashes.SHA256())).hex()

    def save(self, path: str | Path) -> None:
        """Write the private key to ``path`` as unencrypted PKCS#8 PEM, readable by the owner."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pem = self._private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        path.write_bytes(pem)
        path.chmod(0o600)

    @classmethod
    def load(cls, path: str | Path) -> Wallet:
        """Read a wallet written by :meth:`save`."""
        key = serialization.load_pem_private_key(Path(path).read_bytes(), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != _CURVE.name:
            raise ValueError(f"{path} does not hold a secp256k1 private key")
        return cls(key)

    @classmethod
    def load_or_create(cls, path: str | Path) -> Wallet:
        """Load the wallet at ``path``, creating and saving a new one if the file is missing."""
        path = Path(path)
        if path.exists():
            return cls.load(path)
        wallet = cls()
        wallet.save(path)
        return wallet
