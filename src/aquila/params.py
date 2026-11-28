"""Consensus parameters.

Every rule that two nodes must agree on lives in :class:`ChainParams`, so a test network can use
a fast, cheap configuration without touching the code that enforces the rules.
"""

from __future__ import annotations

from dataclasses import dataclass

NANOSECONDS_PER_SECOND = 1_000_000_000


@dataclass(frozen=True)
class ChainParams:
    """Rules of one Aquila network.

    Attributes:
        mine_rate_ns: Target time between blocks. A block mined faster than this raises the
            difficulty of the next one by one bit; a slower block lowers it by one bit.
        genesis_difficulty: Difficulty of the genesis block, in leading zero bits.
        starting_balance: Balance of an address that has never sent or received anything. Zero
            on the main network, so every coin in circulation was mined; a test network can set
            it higher to give every address coins to spend.
        mining_reward: Coins created by the reward transaction of each block.
        max_future_drift_ns: How far ahead of a node's clock a block timestamp may be.
    """

    mine_rate_ns: int = 4 * NANOSECONDS_PER_SECOND
    genesis_difficulty: int = 3
    starting_balance: int = 0
    mining_reward: int = 50
    max_future_drift_ns: int = 120 * NANOSECONDS_PER_SECOND

    def __post_init__(self) -> None:
        if self.mine_rate_ns < 0:
            raise ValueError("mine_rate_ns cannot be negative")
        if not 1 <= self.genesis_difficulty <= 255:
            raise ValueError("genesis_difficulty must be between 1 and 255")
        if self.starting_balance < 0 or self.mining_reward < 0:
            raise ValueError("balances and rewards cannot be negative")
        if self.max_future_drift_ns < 0:
            raise ValueError("max_future_drift_ns cannot be negative")


MAINNET = ChainParams()
