"""A full node: chain, mempool, wallet and peers, with the rules for gossip and sync."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any, Literal

from aquila.block import Block, BlockError, Clock
from aquila.chain import Blockchain, ChainError
from aquila.mempool import Mempool
from aquila.network import Network, NetworkError, normalise_peer_url
from aquila.params import ChainParams
from aquila.transaction import Transaction, TransactionError
from aquila.wallet import Wallet

logger = logging.getLogger(__name__)

Dispatcher = Callable[[Callable[[], None]], None]
BlockOutcome = Literal["appended", "known", "synced", "ignored"]


def run_now(task: Callable[[], None]) -> None:
    """Default dispatcher: run broadcasts immediately, in the caller's thread."""
    task()


class Node:
    """One participant in the Aquila network.

    All state changes happen under one lock, so the HTTP server can call the node from several
    threads. Broadcasts to peers happen outside the lock, through ``dispatch``, which the server
    sets to a thread pool so a slow peer never blocks a request.
    """

    def __init__(
        self,
        params: ChainParams,
        wallet: Wallet | None = None,
        *,
        network: Network | None = None,
        public_url: str | None = None,
        clock: Clock = time.time_ns,
        dispatch: Dispatcher = run_now,
    ) -> None:
        self.params = params
        self.wallet = wallet or Wallet()
        self.chain = Blockchain(params)
        self.mempool = Mempool()
        self.network = network
        self.public_url = normalise_peer_url(public_url) if public_url else None
        self.peers: set[str] = set()
        self._clock = clock
        self._dispatch = dispatch
        self._lock = threading.RLock()

    # -- wallet -------------------------------------------------------------------------------

    def wallet_info(self) -> dict[str, Any]:
        with self._lock:
            pending = self.mempool.pending_from(self.wallet.address)
            return {
                "address": self.wallet.address,
                "balance": self.chain.balance(self.wallet.address),
                "pending_balance": (
                    pending.output.get(self.wallet.address, 0) if pending is not None else None
                ),
            }

    def send(self, recipient: str, amount: int) -> Transaction:
        """Create (or extend) this node's pending transfer and broadcast it."""
        with self._lock:
            pending = self.mempool.pending_from(self.wallet.address)
            if pending is not None:
                transaction = Transaction.from_dict(pending.to_dict())
                transaction.add_recipient(self.wallet, recipient, amount)
            else:
                balance = self.chain.balance(self.wallet.address)
                transaction = Transaction.transfer(self.wallet, recipient, amount, balance)
            self.mempool.add(transaction, self.chain)
        self._broadcast("/p2p/transactions", transaction.to_dict())
        return transaction

    # -- mining -------------------------------------------------------------------------------

    def mine(self) -> Block:
        """Mine the mempool's transfers plus a reward for this node, then broadcast the block."""
        with self._lock:
            transactions = [
                *self.mempool.transactions(),
                Transaction.reward(self.wallet.address, self.params),
            ]
            block = self.chain.mine(transactions, self._clock)
            self.mempool.prune(self.chain)
        logger.info("Mined block %s (%s)", block.height, block.hash[:12])
        self._broadcast("/p2p/blocks", {"block": block.to_dict(), "origin": self.public_url})
        return block

    # -- gossip -------------------------------------------------------------------------------

    def receive_transaction(self, data: Any) -> bool:
        """Validate a transaction from a peer; relay it if it was new to this node."""
        transaction = Transaction.from_dict(data)
        with self._lock:
            added = self.mempool.add(transaction, self.chain)
        if added:
            self._broadcast("/p2p/transactions", transaction.to_dict())
        return added

    def receive_block(self, data: Any, origin: str | None = None) -> BlockOutcome:
        """Handle a block announced by a peer.

        A block that extends the tip is validated and appended, then relayed. Any other new
        block means this node is behind or on a different fork, so it asks the announcing peer
        for its whole chain and adopts it if that chain carries more work.
        """
        block = Block.from_dict(data)
        with self._lock:
            if (
                block.height <= self.chain.height
                and self.chain.blocks[block.height].hash == block.hash
            ):
                return "known"
            if block.last_hash == self.chain.tip.hash:
                self.chain.append(block, now=self._clock())
                self.mempool.prune(self.chain)
                outcome: BlockOutcome = "appended"
            else:
                outcome = "ignored"
        if outcome == "appended":
            self._broadcast("/p2p/blocks", {"block": block.to_dict(), "origin": self.public_url})
            return outcome
        if origin and self.sync(origin):
            return "synced"
        return "ignored"

    def sync(self, peer: str) -> bool:
        """Download ``peer``'s chain and adopt it if it is valid and carries more work."""
        if self.network is None:
            return False
        try:
            data = self.network.get(normalise_peer_url(peer), "/p2p/chain")
            if not isinstance(data, list):
                raise ChainError("The peer did not send a list of blocks")
            candidate = Blockchain.from_list(data, self.params, now=self._clock())
        except (NetworkError, ChainError, BlockError, ValueError) as error:
            logger.warning("Could not sync from %s: %s", peer, error)
            return False
        with self._lock:
            try:
                self.chain.replace(candidate)
            except ChainError as error:
                logger.info("Kept the local chain: %s", error)
                return False
            self.mempool.prune(self.chain)
        logger.info("Adopted the chain of %s (height %s)", peer, candidate.height)
        return True

    # -- peers --------------------------------------------------------------------------------

    def add_peer(self, url: str) -> bool:
        """Remember a peer; return whether it was new."""
        peer = normalise_peer_url(url)
        with self._lock:
            if peer == self.public_url or peer in self.peers:
                return False
            self.peers.add(peer)
            return True

    def join(self, url: str) -> None:
        """Connect to a peer: learn its peers, take its chain if heavier, and announce this node."""
        peer = normalise_peer_url(url)
        self.add_peer(peer)
        self.sync(peer)
        if self.network is None:
            return
        try:
            for other in self.network.get(peer, "/p2p/peers"):
                self.add_peer(other)
            if self.public_url:
                for known in list(self.peers):
                    self.network.post(known, "/p2p/peers", {"url": self.public_url})
        except (NetworkError, ValueError, TypeError) as error:
            logger.warning("Could not exchange peers with %s: %s", peer, error)

    def _broadcast(self, path: str, body: Any) -> None:
        if self.network is None:
            return
        network = self.network
        for peer in list(self.peers):

            def send(peer: str = peer) -> None:
                try:
                    network.post(peer, path, body)
                except NetworkError as error:
                    logger.warning("Could not reach %s: %s", peer, error)

            self._dispatch(send)

    # -- reading ------------------------------------------------------------------------------

    def status(self) -> dict[str, Any]:
        with self._lock:
            tip = self.chain.tip
            return {
                "height": tip.height,
                "tip_hash": tip.hash,
                "difficulty": tip.difficulty,
                "total_work": str(self.chain.total_work),
                "mempool_size": len(self.mempool),
                "peers": sorted(self.peers),
                "address": self.wallet.address,
                "mining_reward": self.params.mining_reward,
                "target_block_time_ms": self.params.mine_rate_ns // 1_000_000,
            }


__all__ = ["BlockOutcome", "ChainError", "Node", "TransactionError", "run_now"]
