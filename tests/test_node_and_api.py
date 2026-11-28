from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from aquila import TICKER, __version__
from aquila.api import create_app
from aquila.chain import ChainError
from aquila.mempool import Mempool
from aquila.network import NetworkError, normalise_peer_url
from aquila.node import Node
from aquila.transaction import Transaction, TransactionError
from aquila.wallet import Wallet
from tests.conftest import InMemoryNetwork, make_node, transfer

# ---------------------------------------------------------------------------------- mempool


def test_mempool_admits_valid_transfers_once(chain, wallet):
    mempool = Mempool()
    payment = transfer(chain, wallet, Wallet().address, 10)
    assert mempool.add(payment, chain)
    assert not mempool.add(payment, chain)
    assert mempool.contains(payment)
    assert mempool.pending_from(wallet.address) is payment
    assert len(mempool) == 1


def test_mempool_rejects_rewards_mined_and_stale_transfers(chain, wallet, params):
    mempool = Mempool()
    with pytest.raises(TransactionError, match="created by miners"):
        mempool.add(Transaction.reward(wallet.address, params), chain)

    mined = transfer(chain, wallet, Wallet().address, 10)
    stale = transfer(chain, wallet, Wallet().address, 10)
    chain.mine([mined])
    with pytest.raises(TransactionError, match="already in the chain"):
        mempool.add(mined, chain)
    with pytest.raises(TransactionError, match="does not match"):
        mempool.add(stale, chain)

    forged = transfer(chain, wallet, Wallet().address, 10)
    forged.output[wallet.address] += 5
    with pytest.raises(TransactionError, match="add up"):
        mempool.add(forged, chain)


def test_newer_transfer_from_the_same_sender_replaces_the_older(chain, wallet):
    mempool = Mempool()
    older = transfer(chain, wallet, Wallet().address, 10)
    newer = transfer(chain, wallet, Wallet().address, 20)
    assert mempool.add(newer, chain)
    assert not mempool.add(older, chain)
    assert mempool.transactions() == [newer]


def test_prune_drops_mined_transfers(chain, wallet):
    mempool = Mempool()
    payment = transfer(chain, wallet, Wallet().address, 10)
    mempool.add(payment, chain)
    chain.mine([payment])
    mempool.prune(chain)
    assert len(mempool) == 0


# ------------------------------------------------------------------------------------- node


def test_send_and_mine_on_a_single_node(params):
    node = Node(params)
    recipient = Wallet().address
    node.send(recipient, 100)
    node.send(recipient, 50)  # merged into the same pending transfer
    assert len(node.mempool) == 1
    assert node.wallet_info()["pending_balance"] == 850

    block = node.mine()
    assert len(block.data) == 2
    assert node.chain.balance(recipient) == 1150
    assert node.wallet_info() == {
        "address": node.wallet.address,
        "balance": 1000 - 150 + params.mining_reward,
        "pending_balance": None,
    }
    assert node.status()["height"] == 1
    assert not node.sync("http://nowhere")  # no network configured


def test_transactions_and_blocks_spread_to_every_peer(network):
    a, b, c = (make_node(network, port) for port in (1, 2, 3))
    b.join(a.public_url)
    c.join(b.public_url)
    assert a.peers == {b.public_url, c.public_url}
    assert c.peers == {a.public_url, b.public_url}

    payment = a.send(Wallet().address, 25)
    for node in (b, c):
        assert node.mempool.contains(payment)

    block = c.mine()
    for node in (a, b, c):
        assert node.chain.tip.hash == block.hash
        assert len(node.mempool) == 0


def test_a_new_node_downloads_the_chain_when_it_joins(network):
    a = make_node(network, 1)
    for _ in range(3):
        a.mine()
    b = make_node(network, 2)
    b.join(a.public_url)
    assert b.chain.blocks == a.chain.blocks


def test_a_node_that_falls_behind_catches_up_from_a_block_announcement(network):
    a, b = make_node(network, 1), make_node(network, 2)
    a.mine()
    a.mine()
    outcome = b.receive_block(a.chain.tip.to_dict(), a.public_url)
    assert outcome == "synced"
    assert b.chain.tip.hash == a.chain.tip.hash
    assert b.receive_block(a.chain.tip.to_dict(), a.public_url) == "known"


def test_forks_resolve_to_the_chain_with_more_work(network):
    a, b = make_node(network, 1), make_node(network, 2)
    a.mine()
    b.mine()
    b.mine()
    assert a.receive_block(b.chain.tip.to_dict(), b.public_url) == "synced"
    assert a.chain.blocks == b.chain.blocks
    assert b.receive_block(a.chain.blocks[1].to_dict(), a.public_url) == "known"


def test_lighter_fork_is_ignored(network):
    a, b = make_node(network, 1), make_node(network, 2)
    a.mine()
    a.mine()
    b.mine()
    assert a.receive_block(b.chain.tip.to_dict(), b.public_url) == "ignored"
    assert a.chain.height == 2


def test_invalid_block_from_a_peer_is_rejected(network):
    a, b = make_node(network, 1), make_node(network, 2)
    block = Node(a.params).mine().to_dict()
    block["data"] = [{"forged": True}]
    with pytest.raises(ChainError):
        a.receive_block(block)
    client = network.clients[a.public_url]
    response = client.post("/p2p/blocks", json={"block": block})
    assert response.status_code == 400
    assert not b.sync("http://node-unknown")


def test_unreachable_peers_do_not_break_the_node(network, caplog):
    a = make_node(network, 1)
    a.add_peer("http://node-offline")
    a.mine()
    a.send(Wallet().address, 1)
    assert "Could not reach http://node-offline" in caplog.text
    a.join("http://node-offline-too")
    assert "Could not sync" in caplog.text


def test_peer_list_ignores_itself_and_duplicates(network):
    a = make_node(network, 1)
    assert not a.add_peer(a.public_url)
    assert a.add_peer("http://node-2/")
    assert not a.add_peer("http://node-2")
    with pytest.raises(ValueError, match="http"):
        a.add_peer("ftp://node-3")


@pytest.mark.parametrize(
    ("url", "expected"),
    [("http://a:1/", "http://a:1"), (" https://a.b/x/ ", "https://a.b/x")],
)
def test_normalise_peer_url(url, expected):
    assert normalise_peer_url(url) == expected


def test_in_memory_network_reports_errors(network):
    with pytest.raises(NetworkError):
        network.get("http://nobody", "/p2p/chain")
    make_node(network, 1)
    with pytest.raises(NetworkError):
        network.get("http://node-1", "/api/blocks/99")


# -------------------------------------------------------------------------------------- api


@pytest.fixture
def node(params) -> Node:
    return Node(params)


@pytest.fixture
def client(node) -> TestClient:
    return TestClient(create_app(node, cors_origins=["http://localhost:5173"]))


def test_health_and_status(client, node):
    assert client.get("/api/health").json() == {"status": "ok", "version": __version__}
    status = client.get("/api/status").json()
    assert status["ticker"] == TICKER
    assert status["height"] == 0
    assert status["address"] == node.wallet.address


def test_send_mine_and_explore(client, node):
    recipient = Wallet().address
    response = client.post("/api/transactions", json={"recipient": recipient, "amount": 40})
    assert response.status_code == 201
    assert response.json()["output"][recipient] == 40
    assert len(client.get("/api/transactions/pending").json()) == 1

    assert client.post("/api/mine").status_code == 201
    assert client.get("/api/transactions/pending").json() == []
    assert client.get(f"/api/addresses/{recipient}").json()["balance"] == 1040
    assert recipient in client.get("/api/addresses").json()
    assert client.get("/api/wallet").json()["balance"] == 1000 - 40 + node.params.mining_reward

    for _ in range(4):
        client.post("/api/mine")
    page = client.get("/api/blocks", params={"offset": 0, "limit": 2}).json()
    assert page["total"] == 6
    assert [block["height"] for block in page["blocks"]] == [5, 4]
    assert client.get("/api/blocks/1").json()["data"][0]["output"][recipient] == 40
    assert client.get("/api/blocks/6").status_code == 404


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"recipient": "nobody", "amount": 1}, 400),
        ({"recipient": "aql" + "0" * 40, "amount": 5000}, 400),
        ({"recipient": "aql" + "0" * 40, "amount": 0}, 422),
        ({"recipient": "aql" + "0" * 40, "amount": "5"}, 422),
        ({"recipient": "aql" + "0" * 40, "amount": 1, "fee": 1}, 422),
    ],
)
def test_send_validates_input(client, body, status):
    assert client.post("/api/transactions", json=body).status_code == status


@pytest.mark.parametrize("query", [{"limit": 0}, {"limit": 51}, {"offset": -1}])
def test_block_pages_are_bounded(client, query):
    assert client.get("/api/blocks", params=query).status_code == 422


def test_p2p_endpoints(client, node):
    other = Wallet()
    payment = Transaction.transfer(other, Wallet().address, 5, balance=1000)
    assert client.post("/p2p/transactions", json=payment.to_dict()).json() == {"added": True}
    assert client.post("/p2p/transactions", json={"id": "x"}).status_code == 400
    assert client.post("/p2p/peers", json={"url": "http://peer:1"}).json() == {"added": True}
    assert client.post("/p2p/peers", json={"url": "peer"}).status_code == 400
    assert client.get("/p2p/peers").json() == ["http://peer:1"]
    assert len(client.get("/p2p/chain").json()) == 1


def test_cors_allows_the_configured_web_app_only(client):
    allowed = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_network_is_optional(params):
    assert isinstance(InMemoryNetwork(), InMemoryNetwork)
    assert Node(params).network is None
