"""The mempool: valid transfers waiting to be mined."""

from __future__ import annotations

from aquila.chain import Blockchain
from aquila.transaction import Transaction, TransactionError


class Mempool:
    """Pending transfers, at most one per sender.

    Every transaction is validated against the chain before it is admitted. (In the 2021
    version, transactions arriving from other nodes went into the pool unchecked.)
    """

    def __init__(self) -> None:
        self._by_sender: dict[str, Transaction] = {}

    def __len__(self) -> int:
        return len(self._by_sender)

    def transactions(self) -> list[Transaction]:
        return list(self._by_sender.values())

    def pending_from(self, address: str) -> Transaction | None:
        return self._by_sender.get(address)

    def contains(self, transaction: Transaction) -> bool:
        current = self._by_sender.get(transaction.sender or "")
        return current is not None and current.to_dict() == transaction.to_dict()

    def add(self, transaction: Transaction, chain: Blockchain) -> bool:
        """Admit ``transaction`` if valid; return whether the pool changed.

        A newer transfer from the same sender replaces the older one, which is how a sender adds
        recipients to a transfer that has not been mined yet.
        """
        if transaction.is_reward:
            raise TransactionError("Mining rewards are created by miners, not sent to the pool")
        transaction.validate(chain.params)
        if chain.contains_transaction(transaction.id):
            raise TransactionError(f"Transaction {transaction.id} is already in the chain")
        sender = transaction.input["address"]
        if transaction.input["amount"] != chain.balance(sender):
            raise TransactionError("The input amount does not match the sender's balance")

        current = self._by_sender.get(sender)
        if current is not None:
            if current.to_dict() == transaction.to_dict():
                return False
            if transaction.input["timestamp"] <= current.input["timestamp"]:
                return False
        self._by_sender[sender] = transaction
        return True

    def prune(self, chain: Blockchain) -> None:
        """Drop transfers that were mined or that no longer match the sender's balance."""
        self._by_sender = {
            sender: transaction
            for sender, transaction in self._by_sender.items()
            if not chain.contains_transaction(transaction.id)
            and transaction.input["amount"] == chain.balance(sender)
        }
