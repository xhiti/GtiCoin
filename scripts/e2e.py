"""End-to-end check: start three real nodes, send coins, mine, and confirm they agree.

Usage: python scripts/e2e.py
"""

from __future__ import annotations

import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_until_up(url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{url}/api/health", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"{url} did not start")


def eventually(check, timeout: float = 10.0) -> None:  # type: ignore[no-untyped-def]
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError("condition not met in time")
        time.sleep(0.2)


def main() -> int:
    processes: list[subprocess.Popen[bytes]] = []
    urls: list[str] = []
    with tempfile.TemporaryDirectory() as folder:
        try:
            for index in range(3):
                port = free_port()
                url = f"http://127.0.0.1:{port}"
                command = [
                    sys.executable,
                    "-m",
                    "aquila",
                    "node",
                    "--port",
                    str(port),
                    "--network",
                    "dev",
                    "--wallet",
                    str(Path(folder) / f"node{index}.pem"),
                ]
                if urls:
                    command += ["--peer", urls[-1]]
                processes.append(
                    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                )
                wait_until_up(url)
                urls.append(url)

            status = [httpx.get(f"{url}/api/status").json() for url in urls]
            assert all(len(s["peers"]) == 2 for s in status), status
            recipient = status[2]["address"]

            response = httpx.post(
                f"{urls[0]}/api/transactions", json={"recipient": recipient, "amount": 123}
            )
            assert response.status_code == 201, response.text
            eventually(
                lambda: all(
                    len(httpx.get(f"{u}/api/transactions/pending").json()) == 1 for u in urls
                )
            )

            block = httpx.post(f"{urls[1]}/api/mine").json()
            eventually(
                lambda: all(
                    httpx.get(f"{u}/api/status").json()["tip_hash"] == block["hash"] for u in urls
                )
            )
            balance = httpx.get(f"{urls[2]}/api/wallet").json()["balance"]
            assert balance == 1000 + 123, balance
            print(
                f"OK: 3 nodes agree on block {block['height']} ({block['hash'][:12]}); "
                f"recipient holds {balance} AQL"
            )
            return 0
        finally:
            for process in processes:
                process.terminate()
                process.wait(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
