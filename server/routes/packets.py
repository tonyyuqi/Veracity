from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect

from routes.security import require_authenticated_session
from schemas.packets import SendPacketViaServerRequest, SendPacketViaServerResponse
from services.auth.sessions import AuthenticatedSession, check_session_token

router = APIRouter(tags=["packets"])
logger = logging.getLogger(__name__)


class _OnlineClientManager:
    def __init__(self) -> None:
        self._connections_by_username: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, username: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections_by_username[username].add(websocket)

    async def disconnect(self, username: str, websocket: WebSocket) -> None:
        async with self._lock:
            connections = self._connections_by_username.get(username)
            if connections is None:
                return
            connections.discard(websocket)
            if not connections:
                self._connections_by_username.pop(username, None)

    async def send_packet(self, username: str, packet: dict[str, object]) -> int:
        async with self._lock:
            targets = list(self._connections_by_username.get(username, set()))

        delivered = 0
        stale_connections: list[WebSocket] = []
        for target in targets:
            try:
                await target.send_json(packet)
                delivered += 1
            except Exception:
                stale_connections.append(target)

        if stale_connections:
            async with self._lock:
                live_connections = self._connections_by_username.get(username)
                if live_connections is not None:
                    for stale in stale_connections:
                        live_connections.discard(stale)
                    if not live_connections:
                        self._connections_by_username.pop(username, None)

        return delivered


online_clients = _OnlineClientManager()


@router.post("/packets/send", response_model=SendPacketViaServerResponse)
async def send_packet_via_server(
    req: SendPacketViaServerRequest,
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    envelope = {
        "sender": authenticated_session.username,
        "receiver": req.sender,
        "payload": req.payload,
    }
    delivered_connections = await online_clients.send_packet(req.sender, envelope)
    if delivered_connections == 0:
        logger.warning("packets.send.destination_offline: %s", req.sender)
    return SendPacketViaServerResponse(
        delivered=delivered_connections > 0,
        delivered_connections=delivered_connections,
    )


@router.websocket("/ws/packets")
async def connect_packet_stream(websocket: WebSocket):
    token = websocket.query_params.get("token", "")
    if not token:
        await websocket.close(code=1008, reason="Missing bearer token")
        return

    try:
        authenticated_session = check_session_token(token)
    except HTTPException:
        await websocket.close(code=1008, reason="Unauthorized")
        return

    username = authenticated_session.username
    await online_clients.connect(username, websocket)
    try:
        while True:
            # Keep the connection alive.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await online_clients.disconnect(username, websocket)
