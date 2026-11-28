"""Transactions, including the attacks the 2021 version let through."""

from __future__ import annotations

import pytest

from aquila.transaction import REWARD_INPUT, Transaction, TransactionError
from aquila.wallet import Wallet


@pytest.fixture
def recipient() -> str:
    return Wallet().address


def test_transfer_pays_the_recipient_and_returns_change(wallet, recipient, params):
    transaction = Transaction.transfer(wallet, recipient, 30, balance=100)
    assert transaction.output == {recipient: 30, wallet.address: 70}
    assert transaction.input["amount"] == 100
    assert transaction.sender == wallet.address
    assert not transaction.is_reward
    transaction.validate(params)


def test_transaction_round_trips_through_json(wallet, recipient, params):
    transaction = Transaction.transfer(wallet, recipient, 1, balance=10)
    restored = Transaction.from_dict(transaction.to_dict())
    assert restored == transaction
    restored.validate(params)


@pytest.mark.parametrize(
    ("amount", "balance", "message"),
    [
        (0, 10, "greater than zero"),
        (-5, 10, "greater than zero"),
        (11, 10, "exceeds balance"),
        (True, 10, "greater than zero"),
        (1.5, 10, "greater than zero"),
    ],
)
def test_transfer_rejects_bad_amounts(wallet, recipient, amount, balance, message):
    with pytest.raises(TransactionError, match=message):
        Transaction.transfer(wallet, recipient, amount, balance)


def test_transfer_rejects_bad_recipients(wallet):
    with pytest.raises(TransactionError, match="Invalid recipient"):
        Transaction.transfer(wallet, "recipient", 1, balance=10)
    with pytest.raises(TransactionError, match="yourself"):
        Transaction.transfer(wallet, wallet.address, 1, balance=10)


def test_negative_output_cannot_mint_coins(wallet, recipient, params):
    """2021: a negative amount passed the balance check and grew the sender's change."""
    transaction = Transaction.transfer(wallet, recipient, 1, balance=100)
    transaction.output = {recipient: -100, wallet.address: 200}
    transaction._sign(wallet, 100)
    with pytest.raises(TransactionError, match="non-negative"):
        transaction.validate(params)


def test_cannot_spend_from_someone_elses_address(wallet, recipient, params):
    """2021: addresses were random strings, so any key could sign for any address."""
    victim = Wallet()
    thief = wallet
    transaction = Transaction.transfer(thief, recipient, 100, balance=100)
    transaction.input["address"] = victim.address
    transaction.output = {recipient: 100, victim.address: 0}
    transaction.input["signature"] = thief.sign(
        {
            "id": transaction.id,
            "output": transaction.output,
            "timestamp": transaction.input["timestamp"],
            "amount": 100,
            "address": victim.address,
        }
    )
    with pytest.raises(TransactionError, match="does not belong to the signing key"):
        transaction.validate(params)


def test_tampering_with_outputs_breaks_the_signature(wallet, recipient, params):
    transaction = Transaction.transfer(wallet, recipient, 10, balance=100)
    transaction.output = {recipient: 20, wallet.address: 80}
    with pytest.raises(TransactionError, match="Invalid signature"):
        transaction.validate(params)


def test_a_copied_transfer_with_a_new_id_is_invalid(wallet, recipient, params):
    """The id is signed, so a transfer cannot be replayed under a fresh id."""
    transaction = Transaction.transfer(wallet, recipient, 10, balance=100)
    transaction.id = "f" * 32
    with pytest.raises(TransactionError, match="Invalid signature"):
        transaction.validate(params)


def test_outputs_must_add_up_to_the_input(wallet, recipient, params):
    transaction = Transaction.transfer(wallet, recipient, 10, balance=100)
    transaction.output[wallet.address] = 95
    transaction._sign(wallet, 100)
    with pytest.raises(TransactionError, match="add up"):
        transaction.validate(params)


def test_a_transfer_must_pay_someone_else(wallet, recipient, params):
    transaction = Transaction.transfer(wallet, recipient, 10, balance=100)
    transaction.output = {wallet.address: 100}
    transaction._sign(wallet, 100)
    with pytest.raises(TransactionError, match="someone other than the sender"):
        transaction.validate(params)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"id": "short"}, "32 lowercase hex"),
        ({"output": {}}, "at least one output"),
        ({"output": {"not-an-address": 1}}, "Invalid output address"),
        ({"input": {"address": "x"}}, "Invalid transaction input"),
    ],
)
def test_malformed_transactions_are_rejected(wallet, recipient, params, change, message):
    data = Transaction.transfer(wallet, recipient, 10, balance=100).to_dict()
    data.update(change)
    with pytest.raises(TransactionError, match=message):
        Transaction.from_dict(data).validate(params)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("amount", -1, "input amount"),
        ("public_key", 7, "Invalid public key"),
        ("public_key", "zz", "Invalid public key"),
        ("signature", 7, "Invalid signature"),
    ],
)
def test_malformed_inputs_are_rejected(wallet, recipient, params, field, value, message):
    transaction = Transaction.transfer(wallet, recipient, 10, balance=100)
    transaction.input[field] = value
    with pytest.raises(TransactionError, match=message):
        transaction.validate(params)


@pytest.mark.parametrize("data", [None, [], {"id": "x"}, {"id": "x", "input": [], "output": {}}])
def test_from_dict_checks_the_shape(data):
    with pytest.raises(TransactionError):
        Transaction.from_dict(data)


def test_reward_pays_the_miner_exactly_the_reward(wallet, params):
    reward = Transaction.reward(wallet.address, params)
    assert reward.is_reward
    assert reward.sender is None
    assert reward.input == REWARD_INPUT
    assert reward.output == {wallet.address: params.mining_reward}
    reward.validate(params)

    reward.output[wallet.address] += 1
    with pytest.raises(TransactionError, match="Invalid mining reward"):
        reward.validate(params)
    with pytest.raises(TransactionError, match="Invalid miner address"):
        Transaction.reward("miner", params)


def test_add_recipient_spends_from_the_change(wallet, recipient, params):
    other = Wallet().address
    transaction = Transaction.transfer(wallet, recipient, 10, balance=100)
    transaction.add_recipient(wallet, other, 20)
    transaction.add_recipient(wallet, recipient, 5)
    assert transaction.output == {recipient: 15, other: 20, wallet.address: 65}
    transaction.validate(params)

    with pytest.raises(TransactionError, match="exceeds balance"):
        transaction.add_recipient(wallet, other, 66)
    with pytest.raises(TransactionError, match="Only the sender"):
        transaction.add_recipient(Wallet(), other, 1)
