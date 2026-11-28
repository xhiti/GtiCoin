"""Transactions: signed transfers between addresses, and the miner's reward.

Aquila uses an account model. A transfer spends the sender's whole balance: its input records
that balance, and its outputs give part of it to the recipients and the rest back to the sender
as change. A node accepts a transfer only if the input amount equals the sender's balance on the
chain, which makes a transfer impossible to replay once it is mined.
"""

from __future__ import annotations

import copy
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from aquila.params import ChainParams
from aquila.wallet import Wallet, address_from_public_key, is_address, verify_signature

REWARD_ADDRESS = "aql-mining-reward"
REWARD_INPUT: dict[str, Any] = {"address": REWARD_ADDRESS}
_ID_PATTERN = re.compile(r"[0-9a-f]{32}")
_TRANSFER_INPUT_KEYS = {"timestamp", "amount", "address", "public_key", "signature"}


class TransactionError(ValueError):
    """A transaction is malformed, unsigned, or spends more than it may."""


def _is_amount(value: object) -> bool:
    # bool is a subclass of int; True must not count as one coin.
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _signed_payload(
    transaction_id: str, output: dict[str, int], tx_input: dict[str, Any]
) -> dict[str, Any]:
    """What the sender signs: everything except the signature and the public key itself."""
    return {
        "id": transaction_id,
        "output": output,
        "timestamp": tx_input["timestamp"],
        "amount": tx_input["amount"],
        "address": tx_input["address"],
    }


@dataclass
class Transaction:
    """A transaction as it travels between nodes and is stored in blocks."""

    id: str
    input: dict[str, Any]
    output: dict[str, int] = field(default_factory=dict)

    # -- construction -------------------------------------------------------------------------

    @classmethod
    def transfer(cls, wallet: Wallet, recipient: str, amount: int, balance: int) -> Transaction:
        """Create a signed transfer of ``amount`` from ``wallet`` (whose balance is ``balance``)."""
        _check_transfer_amount(recipient, amount, available=balance, sender=wallet.address)
        output = {recipient: amount, wallet.address: balance - amount}
        transaction = cls(id=uuid.uuid4().hex, input={}, output=output)
        transaction._sign(wallet, balance)
        return transaction

    @classmethod
    def reward(cls, miner_address: str, params: ChainParams) -> Transaction:
        """Create the transaction that pays the miner of a block."""
        if not is_address(miner_address):
            raise TransactionError(f"Invalid miner address: {miner_address!r}")
        return cls(
            id=uuid.uuid4().hex,
            input=dict(REWARD_INPUT),
            output={miner_address: params.mining_reward},
        )

    def add_recipient(self, wallet: Wallet, recipient: str, amount: int) -> None:
        """Send ``amount`` more to ``recipient`` from the change of this pending transfer."""
        if self.is_reward or self.input.get("address") != wallet.address:
            raise TransactionError("Only the sender can add recipients to a transfer")
        change = self.output[wallet.address]
        _check_transfer_amount(recipient, amount, available=change, sender=wallet.address)
        self.output[recipient] = self.output.get(recipient, 0) + amount
        self.output[wallet.address] = change - amount
        self._sign(wallet, self.input["amount"])

    def _sign(self, wallet: Wallet, balance: int) -> None:
        tx_input = {
            "timestamp": time.time_ns(),
            "amount": balance,
            "address": wallet.address,
            "public_key": wallet.public_key,
        }
        tx_input["signature"] = wallet.sign(_signed_payload(self.id, self.output, tx_input))
        self.input = tx_input

    # -- serialisation ------------------------------------------------------------------------

    @property
    def is_reward(self) -> bool:
        return self.input == REWARD_INPUT

    @property
    def sender(self) -> str | None:
        """The spending address, or ``None`` for a reward."""
        return None if self.is_reward else self.input.get("address")

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "input": copy.deepcopy(self.input), "output": dict(self.output)}

    @classmethod
    def from_dict(cls, data: Any) -> Transaction:
        """Build a transaction from untrusted JSON, checking its shape (not its validity)."""
        if not isinstance(data, dict) or set(data) != {"id", "input", "output"}:
            raise TransactionError("A transaction needs exactly the fields id, input and output")
        if not isinstance(data["input"], dict) or not isinstance(data["output"], dict):
            raise TransactionError("Transaction input and output must be objects")
        return cls(id=data["id"], input=copy.deepcopy(data["input"]), output=dict(data["output"]))

    # -- validation ---------------------------------------------------------------------------

    def validate(self, params: ChainParams) -> None:
        """Check everything that can be checked without the chain; raise :class:`TransactionError`.

        The caller must also check that a transfer's input amount equals the sender's balance.
        """
        if not isinstance(self.id, str) or _ID_PATTERN.fullmatch(self.id) is None:
            raise TransactionError("Transaction id must be 32 lowercase hex characters")
        if not self.output:
            raise TransactionError("A transaction must have at least one output")
        for address, amount in self.output.items():
            if not is_address(address):
                raise TransactionError(f"Invalid output address: {address!r}")
            if not _is_amount(amount):
                raise TransactionError(
                    f"Output amounts must be whole, non-negative coins: {amount!r}"
                )

        if self.is_reward:
            if len(self.output) != 1 or next(iter(self.output.values())) != params.mining_reward:
                raise TransactionError("Invalid mining reward")
            return

        if set(self.input) != _TRANSFER_INPUT_KEYS:
            raise TransactionError("Invalid transaction input")
        sender = self.input["address"]
        if not _is_amount(self.input["amount"]):
            raise TransactionError("The input amount must be a whole, non-negative number")
        if not isinstance(self.input["public_key"], str):
            raise TransactionError("Invalid public key")
        try:
            derived = address_from_public_key(self.input["public_key"])
        except ValueError as error:
            raise TransactionError("Invalid public key") from error
        if derived != sender:
            raise TransactionError("The sender address does not belong to the signing key")
        if sum(self.output.values()) != self.input["amount"]:
            raise TransactionError("Outputs must add up to the input amount")
        if not any(address != sender and amount > 0 for address, amount in self.output.items()):
            raise TransactionError("A transfer must send coins to someone other than the sender")
        if not isinstance(self.input["signature"], str) or not verify_signature(
            self.input["public_key"],
            _signed_payload(self.id, self.output, self.input),
            self.input["signature"],
        ):
            raise TransactionError("Invalid signature")


def _check_transfer_amount(recipient: str, amount: int, *, available: int, sender: str) -> None:
    if not is_address(recipient):
        raise TransactionError(f"Invalid recipient address: {recipient!r}")
    if recipient == sender:
        raise TransactionError("Cannot send coins to yourself")
    if not _is_amount(amount) or amount == 0:
        raise TransactionError("The amount must be a whole number of coins greater than zero")
    if amount > available:
        raise TransactionError(f"Amount exceeds balance ({amount} > {available})")
