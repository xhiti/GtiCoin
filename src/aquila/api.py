"""HTTP API of a node: ``/api`` for wallets and explorers, ``/p2p`` for other nodes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from aquila import TICKER, __version__
from aquila.block import BlockError
from aquila.chain import ChainError
from aquila.node import Node
from aquila.transaction import TransactionError

MAX_PAGE = 50


class SendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient: str = Field(examples=["aql" + "0" * 40])
    amount: StrictInt = Field(gt=0)


class PeerRequest(BaseModel):
    url: str


class BlockAnnouncement(BaseModel):
    block: dict[str, Any]
    origin: str | None = None


def _bad_request(error: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(error))


def create_app(node: Node, cors_origins: Sequence[str] = ()) -> FastAPI:
    """Build the HTTP application around ``node``."""
    app = FastAPI(
        title="Aquila node",
        version=__version__,
        description=f"Wallet, explorer and peer-to-peer API of an Aquila ({TICKER}) node.",
    )
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(cors_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )

    api = APIRouter(prefix="/api", tags=["wallet and explorer"])

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @api.get("/status")
    def status() -> dict[str, Any]:
        return {"ticker": TICKER, **node.status()}

    @api.get("/blocks")
    def blocks(
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 10,
    ) -> dict[str, Any]:
        """Blocks from newest to oldest, ``limit`` at a time."""
        chain = node.chain.blocks
        newest_first = chain[::-1][offset : offset + limit]
        return {"total": len(chain), "blocks": [block.to_dict() for block in newest_first]}

    @api.get("/blocks/{height}")
    def block(height: int) -> dict[str, Any]:
        chain = node.chain.blocks
        if not 0 <= height < len(chain):
            raise HTTPException(status_code=404, detail=f"No block at height {height}")
        return chain[height].to_dict()

    @api.get("/wallet")
    def wallet() -> dict[str, Any]:
        return node.wallet_info()

    @api.get("/addresses/{address}")
    def address(address: str) -> dict[str, Any]:
        return {"address": address, "balance": node.chain.balance(address)}

    @api.get("/addresses")
    def addresses() -> list[str]:
        return node.chain.known_addresses()

    @api.post("/transactions", status_code=201)
    def send(request: SendRequest) -> dict[str, Any]:
        try:
            return node.send(request.recipient, request.amount).to_dict()
        except TransactionError as error:
            raise _bad_request(error) from error

    @api.get("/transactions/pending")
    def pending() -> list[dict[str, Any]]:
        return [transaction.to_dict() for transaction in node.mempool.transactions()]

    @api.post("/mine", status_code=201)
    def mine() -> dict[str, Any]:
        return node.mine().to_dict()

    p2p = APIRouter(prefix="/p2p", tags=["peer to peer"])

    @p2p.get("/chain")
    def chain() -> list[dict[str, Any]]:
        return node.chain.to_list()

    @p2p.post("/blocks")
    def receive_block(announcement: BlockAnnouncement) -> dict[str, str]:
        try:
            outcome = node.receive_block(announcement.block, announcement.origin)
        except (BlockError, ChainError, TransactionError) as error:
            raise _bad_request(error) from error
        return {"outcome": outcome}

    @p2p.post("/transactions")
    def receive_transaction(transaction: dict[str, Any]) -> dict[str, bool]:
        try:
            return {"added": node.receive_transaction(transaction)}
        except TransactionError as error:
            raise _bad_request(error) from error

    @p2p.get("/peers")
    def peers() -> list[str]:
        return sorted(node.peers)

    @p2p.post("/peers")
    def add_peer(request: PeerRequest) -> dict[str, bool]:
        try:
            return {"added": node.add_peer(request.url)}
        except ValueError as error:
            raise _bad_request(error) from error

    app.include_router(api)
    app.include_router(p2p)
    return app
