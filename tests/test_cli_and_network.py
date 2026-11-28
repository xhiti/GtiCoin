from __future__ import annotations

import json
import logging

import httpx
import pytest

from aquila import cli
from aquila.network import HttpNetwork, NetworkError
from aquila.node import Node
from aquila.params import ChainParams
from aquila.wallet import Wallet, is_address


def test_http_network_sends_json_and_reports_failures():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url), request.content))
        if request.url.path == "/broken":
            return httpx.Response(500)
        return httpx.Response(200, json={"ok": True})

    network = HttpNetwork(client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert network.get("http://peer", "/p2p/chain") == {"ok": True}
    assert network.post("http://peer", "/p2p/peers", {"url": "x"}) == {"ok": True}
    assert seen[1] == ("POST", "http://peer/p2p/peers", b'{"url":"x"}')
    with pytest.raises(NetworkError, match="500"):
        network.get("http://peer", "/broken")
    network.close()


@pytest.mark.parametrize(
    "change",
    [
        {"mine_rate_ns": -1},
        {"genesis_difficulty": 0},
        {"genesis_difficulty": 256},
        {"starting_balance": -1},
        {"mining_reward": -1},
        {"max_future_drift_ns": -1},
    ],
)
def test_params_reject_impossible_values(change):
    with pytest.raises(ValueError, match=r"must|cannot"):
        ChainParams(**change)


def test_wallet_command_writes_a_key_and_prints_the_address(tmp_path, capsys):
    path = tmp_path / "alice.pem"
    assert cli.main(["wallet", str(path)]) == 0
    address = capsys.readouterr().out.strip()
    assert is_address(address)
    assert Wallet.load(path).address == address
    assert cli.main(["wallet", str(path)]) == 1
    assert "already exists" in capsys.readouterr().err


def test_demo_data_fills_the_chain():
    node = Node(cli.DEVNET)
    cli.seed_demo_data(node, blocks=2)
    assert node.chain.height == 3
    assert len(node.chain.known_addresses()) > 2


def test_node_command_wires_everything_together(tmp_path, monkeypatch, capsys):
    started = {}

    def fake_run(app, host, port):
        started.update(app=app, host=host, port=port)

    monkeypatch.setattr("uvicorn.run", fake_run)
    monkeypatch.setattr(logging, "basicConfig", lambda **_: None)
    joined = []
    monkeypatch.setattr(Node, "join", lambda self, url: joined.append(url))
    wallet_path = tmp_path / "node.pem"
    code = cli.main(
        [
            "node",
            "--port",
            "5050",
            "--network",
            "dev",
            "--wallet",
            str(wallet_path),
            "--peer",
            "http://127.0.0.1:5000",
            "--demo-data",
        ]
    )
    assert code == 0
    assert started["port"] == 5050
    assert joined == ["http://127.0.0.1:5000"]
    assert wallet_path.exists()
    output = capsys.readouterr().out
    assert "http://127.0.0.1:5050" in output
    assert Wallet.load(wallet_path).address in output


def test_version_flag(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert "aquila" in capsys.readouterr().out


def test_devnet_differs_from_mainnet_only_in_speed_and_starting_balance():
    from aquila.params import MAINNET

    assert cli.DEVNET.starting_balance == 1000
    assert MAINNET.starting_balance == 0
    assert json.dumps(cli.NETWORKS["main"].mining_reward) == "50"
