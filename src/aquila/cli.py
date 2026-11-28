"""Command-line interface: ``aquila node`` runs a node, ``aquila wallet`` manages keys."""

from __future__ import annotations

import argparse
import logging
import random
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from aquila import TICKER, __version__
from aquila.network import HttpNetwork
from aquila.node import Node
from aquila.params import MAINNET, NANOSECONDS_PER_SECOND, ChainParams
from aquila.wallet import Wallet

#: A network for trying things out: one-second blocks and 1,000 coins for every new address.
DEVNET = ChainParams(
    mine_rate_ns=1 * NANOSECONDS_PER_SECOND,
    genesis_difficulty=3,
    starting_balance=1000,
    mining_reward=50,
)
NETWORKS = {"main": MAINNET, "dev": DEVNET}
DEFAULT_WALLET = Path(".aquila/wallet.pem")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aquila", description=f"Aquila ({TICKER}): a small proof-of-work cryptocurrency."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    node = commands.add_parser("node", help="run a node with its HTTP API")
    node.add_argument(
        "--host", default="127.0.0.1", help="interface to listen on (default: %(default)s)"
    )
    node.add_argument(
        "--port", type=int, default=5000, help="port to listen on (default: %(default)s)"
    )
    node.add_argument(
        "--public-url",
        help="URL other nodes use to reach this one (default: http://HOST:PORT)",
    )
    node.add_argument(
        "--peer", action="append", default=[], metavar="URL", help="join the network through URL"
    )
    node.add_argument(
        "--network",
        choices=sorted(NETWORKS),
        default="main",
        help="consensus rules (default: %(default)s)",
    )
    node.add_argument(
        "--wallet",
        type=Path,
        default=DEFAULT_WALLET,
        help="private key file, created if missing (default: %(default)s)",
    )
    node.add_argument(
        "--cors-origin",
        action="append",
        default=[],
        metavar="ORIGIN",
        help="allow a web app at ORIGIN to call the API (default: http://localhost:5173)",
    )
    node.add_argument(
        "--demo-data", action="store_true", help="mine a few blocks of sample transfers on start"
    )

    wallet = commands.add_parser("wallet", help="create a key file and print its address")
    wallet.add_argument("path", type=Path, help="where to write the private key")
    return parser


def seed_demo_data(node: Node, blocks: int = 4) -> None:
    """Mine some blocks of transfers from this node to new addresses, for a populated explorer."""
    rng = random.Random(7)
    recipients = [Wallet().address for _ in range(5)]
    node.mine()
    for _ in range(blocks):
        for recipient in rng.sample(recipients, 2):
            node.send(recipient, rng.randint(1, 10))
        node.mine()


def _run_node(arguments: argparse.Namespace) -> int:
    import uvicorn

    from aquila.api import create_app

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    params = NETWORKS[arguments.network]
    wallet = Wallet.load_or_create(arguments.wallet)
    public_url = arguments.public_url or f"http://{arguments.host}:{arguments.port}"
    executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="gossip")
    network = HttpNetwork()

    def dispatch(task: Callable[[], None]) -> None:
        executor.submit(task)

    node = Node(params, wallet, network=network, public_url=public_url, dispatch=dispatch)
    for peer in arguments.peer:
        node.join(peer)
    if arguments.demo_data:
        seed_demo_data(node)

    print(f"Aquila node {public_url}  address {wallet.address}  network {arguments.network}")
    origins = arguments.cors_origin or ["http://localhost:5173"]
    try:
        uvicorn.run(create_app(node, origins), host=arguments.host, port=arguments.port)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
        network.close()
    return 0


def _new_wallet(arguments: argparse.Namespace) -> int:
    if arguments.path.exists():
        print(f"error: {arguments.path} already exists", file=sys.stderr)
        return 1
    wallet = Wallet()
    wallet.save(arguments.path)
    print(wallet.address)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.command == "node":
        return _run_node(arguments)
    return _new_wallet(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
