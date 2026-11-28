"""Shared fixtures: fast consensus rules and an in-memory network of nodes."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from aquila.api import create_app
from aquila.chain import Blockchain
from aquila.network import NetworkError
from aquila.node import Node
from aquila.params import ChainParams
from aquila.transaction import Transaction
from aquila.wallet import Wallet

#: Blocks are always "slow" (mine_rate 0), so difficulty stays at one bit and tests run fast.
FAST = ChainParams(mine_rate_ns=0, genesis_difficulty=1, starting_balance=1000, mining_reward=50)


class InMemoryNetwork:
    """A network whose nodes are FastAPI apps called through test clients, without sockets."""

    def __init__(self) -> None:
        self.clients: dict[str, TestClient] = {}

    def add(self, url: str, node: Node) -> TestClient:
        client = TestClient(create_app(node))
        self.clients[url] = client
        return client

    def _client(self, peer: str) -> TestClient:
        if peer not in self.clients:
            raise NetworkError(f"{peer} is unreachable")
        return self.clients[peer]

    def get(self, peer: str, path: str) -> Any:
        response = self._client(peer).get(path)
        if response.status_code >= 400:
            raise NetworkError(f"GET {peer}{path}: {response.status_code}")
        return response.json()

    def post(self, peer: str, path: str, body: Any) -> Any:
        response = self._client(peer).post(path, json=body)
        if response.status_code >= 400:
            raise NetworkError(f"POST {peer}{path}: {response.status_code} {response.text}")
        return response.json()


@pytest.fixture
def params() -> ChainParams:
    return FAST


@pytest.fixture
def wallet() -> Wallet:
    return Wallet()


@pytest.fixture
def chain(params: ChainParams) -> Blockchain:
    return Blockchain(params)


@pytest.fixture
def network() -> InMemoryNetwork:
    return InMemoryNetwork()


def make_node(network: InMemoryNetwork, port: int, params: ChainParams = FAST) -> Node:
    url = f"http://node-{port}"
    node = Node(params, network=network, public_url=url)
    network.add(url, node)
    return node


def transfer(chain: Blockchain, sender: Wallet, recipient: str, amount: int) -> Transaction:
    return Transaction.transfer(sender, recipient, amount, chain.balance(sender.address))
