from __future__ import annotations

import itertools

import pytest

from aquila.block import Block, BlockError, adjust_difficulty
from aquila.chain import Blockchain, ChainError
from aquila.crypto import meets_difficulty
from aquila.params import ChainParams
from aquila.transaction import Transaction
from aquila.wallet import Wallet
from tests.conftest import transfer

SECOND = 1_000_000_000
TIMED = ChainParams(mine_rate_ns=10 * SECOND, genesis_difficulty=2, starting_balance=1000)


def at(timestamp: int):
    return lambda: timestamp


# ----------------------------------------------------------------------------------- blocks


def test_genesis_is_the_same_on_every_node(params):
    assert Block.genesis(params) == Block.genesis(params)
    assert Block.genesis(params).hash == Block.genesis(params).computed_hash()
    assert Block.genesis(params).height == 0


def test_mined_block_meets_its_difficulty(params):
    genesis = Block.genesis(params)
    block = Block.mine(genesis, [{"x": 1}], params)
    assert block.height == 1
    assert block.last_hash == genesis.hash
    assert block.hash == block.computed_hash()
    assert meets_difficulty(block.hash, block.difficulty)
    block.validate_header(genesis, params)


def test_difficulty_rises_for_fast_blocks_and_falls_for_slow_ones():
    genesis = Block.genesis(TIMED)
    fast = Block.mine(genesis, [], TIMED, at(1 * SECOND))
    assert fast.difficulty == genesis.difficulty + 1
    slow = Block.mine(fast, [], TIMED, at(fast.timestamp + 20 * SECOND))
    assert slow.difficulty == fast.difficulty - 1


def test_difficulty_never_drops_below_one():
    genesis = Block.genesis(TIMED)
    block = Block.mine(genesis, [], TIMED, at(20 * SECOND))
    block = Block.mine(block, [], TIMED, at(block.timestamp + 20 * SECOND))
    assert adjust_difficulty(block, block.timestamp + 20 * SECOND, TIMED) == 1


def test_timestamps_always_move_forward(params):
    genesis = Block.genesis(params)
    block = Block.mine(genesis, [], params, at(0))  # a clock behind the previous block
    assert block.timestamp == genesis.timestamp + 1


@pytest.fixture
def pair():
    genesis = Block.genesis(TIMED)
    return genesis, Block.mine(genesis, [], TIMED, at(5 * SECOND))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"height": 5}, "height"),
        ({"last_hash": "evil"}, "last_hash must be correct"),
        ({"timestamp": 0}, "later than the previous"),
        ({"difficulty": 9}, "adjustment rule"),
        ({"data": [{"forged": True}]}, "hash must be correct"),
    ],
)
def test_header_rules(pair, change, message):
    last, block = pair
    data = block.to_dict() | change
    with pytest.raises(BlockError, match=message):
        Block.from_dict(data).validate_header(last, TIMED)


def test_proof_of_work_is_required(pair):
    last, block = pair
    for nonce in itertools.count():
        block.nonce = nonce
        block.hash = block.computed_hash()
        if not meets_difficulty(block.hash, block.difficulty):
            break
    with pytest.raises(BlockError, match="proof of work"):
        block.validate_header(last, TIMED)


def test_blocks_from_the_future_are_rejected(pair):
    last, block = pair
    with pytest.raises(BlockError, match="future"):
        block.validate_header(last, TIMED, now=block.timestamp - TIMED.max_future_drift_ns - 1)
    block.validate_header(last, TIMED, now=block.timestamp)


@pytest.mark.parametrize(
    "change",
    [{"height": -1}, {"nonce": "1"}, {"timestamp": True}, {"hash": 5}, {"data": {}}, {"extra": 1}],
)
def test_block_from_dict_checks_the_shape(pair, change):
    data = pair[1].to_dict() | change
    with pytest.raises(BlockError):
        Block.from_dict(data)


# ------------------------------------------------------------------------------------ chain


def test_mining_pays_the_reward(chain, wallet, params):
    chain.mine([Transaction.reward(wallet.address, params)])
    assert chain.height == 1
    assert chain.balance(wallet.address) == params.starting_balance + params.mining_reward
    assert wallet.address in chain.known_addresses()


def test_transfers_move_coins(chain, wallet):
    alice, bob = wallet, Wallet()
    chain.mine([transfer(chain, alice, bob.address, 300)])
    assert chain.balance(alice.address) == 700
    assert chain.balance(bob.address) == 1300


def test_coins_received_in_the_same_block_as_a_spend_are_kept(chain):
    """2021: a payment listed before the recipient's own transfer in a block was lost."""
    alice, bob, carol = Wallet(), Wallet(), Wallet()
    to_alice = transfer(chain, bob, alice.address, 100)
    from_alice = transfer(chain, alice, carol.address, 50)
    chain.mine([to_alice, from_alice])
    assert chain.balance(alice.address) == 1000 - 50 + 100
    assert chain.balance(bob.address) == 900
    assert chain.balance(carol.address) == 1050


def test_total_supply_only_grows_by_rewards(chain, params):
    wallets = [Wallet() for _ in range(4)]
    miner = Wallet()
    for sender, recipient in itertools.pairwise(wallets):
        chain.mine(
            [
                transfer(chain, sender, recipient.address, 7),
                Transaction.reward(miner.address, params),
            ]
        )
    addresses = [w.address for w in [*wallets, miner]]
    supply = sum(chain.balance(address) for address in addresses)
    assert supply == 5 * params.starting_balance + 3 * params.mining_reward


def test_a_spent_transfer_cannot_be_mined_again(chain, wallet):
    payment = transfer(chain, wallet, Wallet().address, 10)
    chain.mine([payment])
    with pytest.raises(ChainError, match="not unique"):
        chain.mine([payment])
    assert chain.contains_transaction(payment.id)


def test_stale_balance_is_rejected(chain, wallet):
    first = transfer(chain, wallet, Wallet().address, 10)
    second = transfer(chain, wallet, Wallet().address, 10)  # signed against the old balance
    chain.mine([first])
    with pytest.raises(ChainError, match="invalid input amount"):
        chain.mine([second])


def test_one_reward_and_one_transfer_per_sender_per_block(chain, wallet, params):
    with pytest.raises(ChainError, match="one mining reward"):
        chain.mine(
            [Transaction.reward(wallet.address, params), Transaction.reward(wallet.address, params)]
        )
    with pytest.raises(ChainError, match="two transfers"):
        chain.mine(
            [
                transfer(chain, wallet, Wallet().address, 1),
                transfer(chain, wallet, Wallet().address, 2),
            ]
        )
    payment = transfer(chain, wallet, Wallet().address, 1)
    with pytest.raises(ChainError, match="not unique"):
        chain.mine([payment, payment])
    assert chain.height == 0


def test_invalid_transactions_are_rejected(chain, wallet):
    payment = transfer(chain, wallet, Wallet().address, 10)
    payment.output[wallet.address] += 1
    with pytest.raises(ChainError, match="invalid transaction"):
        chain.mine([payment])


def test_chain_round_trips_through_json(chain, wallet, params):
    for _ in range(3):
        chain.mine(
            [
                transfer(chain, wallet, Wallet().address, 5),
                Transaction.reward(wallet.address, params),
            ]
        )
    rebuilt = Blockchain.from_list(chain.to_list(), params)
    assert rebuilt.blocks == chain.blocks
    assert rebuilt.balance(wallet.address) == chain.balance(wallet.address)
    assert rebuilt.total_work == chain.total_work


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda blocks: blocks.clear(), "at least the genesis"),
        (lambda blocks: blocks[0].update(hash="evil"), "genesis block must be valid"),
        (lambda blocks: blocks[0].pop("nonce"), "Invalid genesis"),
        (lambda blocks: blocks[2].pop("nonce"), "Block 2 is malformed"),
        (lambda blocks: blocks[2].update(last_hash="evil"), "last_hash"),
    ],
)
def test_from_list_rejects_a_bad_chain(chain, params, mutate, message):
    for _ in range(3):
        chain.mine([])
    blocks = chain.to_list()
    mutate(blocks)
    with pytest.raises(ChainError, match=message):
        Blockchain.from_list(blocks, params)


def build_timed(spacings: list[int]) -> Blockchain:
    chain = Blockchain(TIMED)
    for spacing in spacings:
        chain.mine([], at(chain.tip.timestamp + spacing))
    return chain


def test_fork_choice_follows_work_not_length():
    heavy = build_timed([1 * SECOND] * 3)  # fast blocks: difficulty 3, 4, 5
    long = build_timed([20 * SECOND] * 5)  # slow blocks: difficulty 1 each
    assert len(long) > len(heavy)
    assert heavy.total_work > long.total_work

    with pytest.raises(ChainError, match="more work"):
        heavy.replace(long)
    long.replace(heavy)
    assert long.blocks == heavy.blocks


def test_replace_refuses_a_chain_with_other_rules(chain, params):
    other = Blockchain(ChainParams(mine_rate_ns=0, genesis_difficulty=1, starting_balance=1))
    other.mine([])
    other.mine([])
    with pytest.raises(ChainError, match="different rules"):
        chain.replace(other)
