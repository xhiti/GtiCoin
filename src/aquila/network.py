"""How nodes talk to each other: JSON over HTTP.

The 2021 version relayed blocks and transactions through PubNub, a hosted publish/subscribe
service, with API keys committed to the repository. Nodes now call each other's ``/p2p``
endpoints directly, so the network needs nothing but the nodes themselves.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)


class NetworkError(RuntimeError):
    """A peer could not be reached or answered with an error."""


class Network(Protocol):
    """Transport used by a node to reach its peers."""

    def get(self, peer: str, path: str) -> Any: ...

    def post(self, peer: str, path: str, body: Any) -> Any: ...


def normalise_peer_url(url: str) -> str:
    """Return ``url`` without a trailing slash, or raise ``ValueError`` if it is not http(s)."""
    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError(f"Peer URL must be an http(s) URL: {url!r}")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


class HttpNetwork:
    """:class:`Network` over real HTTP connections."""

    def __init__(self, timeout: float = 5.0, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(timeout=timeout)

    def _call(self, method: str, peer: str, path: str, body: Any = None) -> Any:
        try:
            response = self._client.request(method, f"{peer}{path}", json=body)
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise NetworkError(f"{method} {peer}{path} failed: {error}") from error
        return response.json()

    def get(self, peer: str, path: str) -> Any:
        return self._call("GET", peer, path)

    def post(self, peer: str, path: str, body: Any) -> Any:
        return self._call("POST", peer, path, body)

    def close(self) -> None:
        self._client.close()
