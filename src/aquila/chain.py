"""The chain: validated blocks, the balances they imply, and fork choice."""

from __future__ import annotations

import time
from collections.abc import Iterable, Sequence
from typing import Any

from aquila.block import Block, BlockError, Clock
from aquila.params import ChainParams
from aquila.transaction import Transaction, TransactionError


class ChainError(ValueError):
    """A block or chain was rejected."""


class Ledger:
    """Balances implied by a sequence of blocks."""

    def __init__(self, params: ChainParams) -> None:
        self._params = params
        self._balances: dict[str, int] = {}

    def balance(self, address: str) -> int:
        return self._balances.get(address, self._params.starting_balance)

    def copy(self) -> Ledger:
        ledger = Ledger(self._params)
        ledger._balances = dict(self._balances)
        return ledger

    def apply(self, block: Block) -> None:
        """Update balances with the transactions of ``block``.

        A sender's balance becomes the change output of its transfer; anything it receives in
        the same block, before or after its own transfer, is added on top. (The 2021 version
        processed transactions in order and lost coins received earlier in the same block.)
        """
        change: dict[str, int] = {}
        received: dict[str, int] = {}
        for data in block.data:
            sender = data["input"].get("address") if "signature" in data["input"] else None
            for address, amount in data["output"].items():
                if address == sender:
                    change[address] = amount
                else:
                    received[address] = received.get(address, 0) + amount
            if sender is not None and sender not in data["output"]:
                change[sender] = 0
        for address in change.keys() | received.keys():
            base = change[address] if address in change else self.balance(address)
            self._balances[address] = base + received.get(address, 0)

    def addresses(self) -> set[str]:
        return set(self._balances)


def validate_transactions(
    block: Block, ledger: Ledger, seen_ids: set[str], params: ChainParams
) -> None:
    """Check the transactions of ``block`` against the balances before it.

    Rules: every transaction is well-formed and correctly signed; no transaction id appears
    twice in the chain; at most one mining reward per block; at most one transfer per sender
    per block; and each transfer spends exactly the sender's balance.
    """
    ids_in_block: set[str] = set()
    senders: set[str] = set()
    rewards = 0
    for data in block.data:
        try:
            transaction = Transaction.from_dict(data)
            transaction.validate(params)
        except TransactionError as error:
            raise ChainError(f"Block {block.height} has an invalid transaction: {error}") from error

        if transaction.id in seen_ids or transaction.id in ids_in_block:
            raise ChainError(f"Transaction {transaction.id} is not unique")
        ids_in_block.add(transaction.id)

        if transaction.is_reward:
            rewards += 1
            if rewards > 1:
                raise ChainError(f"There can only be one mining reward per block ({block.height})")
            continue

        sender = transaction.input["address"]
        if sender in senders:
            raise ChainError(f"Block {block.height} has two transfers from {sender}")
        senders.add(sender)
        if transaction.input["amount"] != ledger.balance(sender):
            raise ChainError(f"Transaction {transaction.id} has an invalid input amount")


class Blockchain:
    """A validated chain of blocks starting at the genesis block."""

    def __init__(self, params: ChainParams) -> None:
        self.params = params
        self._blocks: list[Block] = [Block.genesis(params)]
        self._ledger = Ledger(params)
        self._ids: set[str] = set()
        self._work = self._blocks[0].work

    # -- reading ------------------------------------------------------------------------------

    @property
    def blocks(self) -> Sequence[Block]:
        return tuple(self._blocks)

    @property
    def tip(self) -> Block:
        return self._blocks[-1]

    @property
    def height(self) -> int:
        return self.tip.height

    @property
    def total_work(self) -> int:
        return self._work

    def __len__(self) -> int:
        return len(self._blocks)

    def balance(self, address: str) -> int:
        return self._ledger.balance(address)

    def contains_transaction(self, transaction_id: str) -> bool:
        return transaction_id in self._ids

    def known_addresses(self) -> list[str]:
        return sorted(self._ledger.addresses())

    def to_list(self) -> list[dict[str, Any]]:
        return [block.to_dict() for block in self._blocks]

    # -- writing ------------------------------------------------------------------------------

    def append(self, block: Block, now: int | None = None) -> None:
        """Validate ``block`` against the tip and add it; raise :class:`ChainError` if invalid."""
        try:
            block.validate_header(self.tip, self.params, now)
        except BlockError as error:
            raise ChainError(str(error)) from error
        validate_transactions(block, self._ledger, self._ids, self.params)
        self._ledger.apply(block)
        self._ids.update(data["id"] for data in block.data)
        self._blocks.append(block)
        self._work += block.work

    def mine(self, transactions: Iterable[Transaction], clock: Clock = time.time_ns) -> Block:
        """Mine a block of ``transactions`` on the tip and append it."""
        data = [transaction.to_dict() for transaction in transactions]
        candidate = Block(self.height + 1, 0, self.tip.hash, data, 0, 0, "")
        validate_transactions(candidate, self._ledger, self._ids, self.params)
        block = Block.mine(self.tip, data, self.params, clock)
        self.append(block)
        return block

    @classmethod
    def from_list(
        cls, blocks: Sequence[Any], params: ChainParams, now: int | None = None
    ) -> Blockchain:
        """Rebuild and fully validate a chain received as JSON."""
        if not blocks:
            raise ChainError("A chain needs at least the genesis block")
        chain = cls(params)
        try:
            genesis = Block.from_dict(blocks[0])
        except BlockError as error:
            raise ChainError(f"Invalid genesis block: {error}") from error
        if genesis != chain.tip:
            raise ChainError("The genesis block must be valid")
        for position, data in enumerate(blocks[1:], start=1):
            try:
                block = Block.from_dict(data)
            except BlockError as error:
                raise ChainError(f"Block {position} is malformed: {error}") from error
            chain.append(block, now)
        return chain

    def replace(self, candidate: Blockchain) -> None:
        """Adopt ``candidate`` if it carries more proof of work than this chain.

        Comparing total work rather than length means a long chain of easy blocks cannot
        displace a shorter chain that took more effort to build.
        """
        if candidate.params != self.params:
            raise ChainError("Cannot replace. The incoming chain follows different rules.")
        if candidate.total_work <= self.total_work:
            raise ChainError("Cannot replace. The incoming chain must carry more work.")
        self._blocks = list(candidate.blocks)
        self._ledger = candidate._ledger.copy()
        self._ids = set(candidate._ids)
        self._work = candidate.total_work
