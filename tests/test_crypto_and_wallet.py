from __future__ import annotations

import stat

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from aquila.crypto import canonical_json, hash_json, leading_zero_bits, meets_difficulty
from aquila.wallet import Wallet, address_from_public_key, is_address, verify_signature


def test_canonical_json_ignores_key_order_and_whitespace():
    assert canonical_json({"b": 1, "a": [1, 2]}) == b'{"a":[1,2],"b":1}'
    assert hash_json({"b": 1, "a": 2}) == hash_json({"a": 2, "b": 1})
    assert hash_json({"a": 1}) != hash_json({"a": 2})


@pytest.mark.parametrize(
    ("digest", "bits"),
    [("f" + "0" * 63, 0), ("7" + "f" * 63, 1), ("0f" + "0" * 62, 4), ("00" + "1" * 62, 11)],
)
def test_leading_zero_bits(digest, bits):
    assert leading_zero_bits(digest) == bits
    assert meets_difficulty(digest, bits)
    assert not meets_difficulty(digest, bits + 1)


def test_leading_zero_bits_of_an_all_zero_digest():
    assert leading_zero_bits("0" * 64) == 256


def test_address_is_derived_from_the_public_key(wallet):
    assert is_address(wallet.address)
    assert wallet.address == address_from_public_key(wallet.public_key)
    assert len(bytes.fromhex(wallet.public_key)) == 33  # compressed secp256k1 point
    assert Wallet().address != wallet.address


@pytest.mark.parametrize("value", ["aql" + "0" * 39, "AQL" + "0" * 40, "btc" + "0" * 40, 7, None])
def test_malformed_addresses_are_rejected(value):
    assert not is_address(value)


def test_signature_verifies_only_for_the_signed_data_and_key(wallet):
    data = {"amount": 5, "to": "x"}
    signature = wallet.sign(data)
    assert verify_signature(wallet.public_key, data, signature)
    assert verify_signature(wallet.public_key, {"to": "x", "amount": 5}, signature)
    assert not verify_signature(wallet.public_key, {"amount": 6, "to": "x"}, signature)
    assert not verify_signature(Wallet().public_key, data, signature)


@pytest.mark.parametrize(
    ("public_key", "signature"), [("zz", "00"), ("02" + "00" * 32, "00"), ("", ""), (None, "00")]
)
def test_malformed_keys_and_signatures_are_invalid_not_errors(wallet, public_key, signature):
    key = wallet.public_key if public_key is None else public_key
    assert not verify_signature(key, {"a": 1}, signature)


def test_wallet_round_trips_through_a_private_key_file(tmp_path, wallet):
    path = tmp_path / "keys" / "wallet.pem"
    wallet.save(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert Wallet.load(path).address == wallet.address
    assert repr(wallet) == f"Wallet(address={wallet.address!r})"


def test_load_or_create_creates_once(tmp_path):
    path = tmp_path / "wallet.pem"
    first = Wallet.load_or_create(path)
    assert path.exists()
    assert Wallet.load_or_create(path).address == first.address


def test_load_rejects_a_key_on_another_curve(tmp_path):
    path = tmp_path / "p256.pem"
    key = ec.generate_private_key(ec.SECP256R1())
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    with pytest.raises(ValueError, match="secp256k1"):
        Wallet.load(path)
