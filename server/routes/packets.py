from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect

from routes.security import require_authenticated_device_session
from schemas.packets import ServerRelayRequest, ServerRelayResult
from services.auth.sessions import (
    AuthenticatedDeviceSession,
    check_session_token,
    require_device_session,
)
from services.queue import (
    EnqueueResult,
    delete_queued_packet,
    enqueue_packet,
    fetch_queued_packets,
)

router = APIRouter(tags=["packets"])
logger = logging.getLogger(__name__)


class _OnlineClientManager:
    def __init__(self) -> None:
        self._connections_by_username: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def register(self, username: str, websocket: WebSocket) -> None:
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


@router.post("/packets/send", response_model=ServerRelayResult)
async def send_packet_via_server(
    req: ServerRelayRequest,
    authenticated_session: Annotated[AuthenticatedDeviceSession, Depends(require_authenticated_device_session)],
):
    envelope = {
        "sender": authenticated_session.username,
        "receiver": req.recipient,
        "payload": req.payload,
    }
    delivered = await online_clients.send_packet(req.recipient, envelope)
    if delivered > 0:
        return ServerRelayResult(delivered=True, queued=False)

    result = enqueue_packet(
        recipient=req.recipient,
        sender=authenticated_session.username,
        payload=req.payload,
    )
    if result is EnqueueResult.RECIPIENT_NOT_FOUND:
        raise HTTPException(status_code=404, detail="Recipient not found")
    if result is EnqueueResult.QUEUE_FULL:
        raise HTTPException(status_code=507, detail="Recipient queue is full")

    return ServerRelayResult(delivered=False, queued=True)


@router.websocket("/ws/packets")
async def connect_packet_stream(websocket: WebSocket):
    authenticated_session = await _require_packet_stream_session(websocket)
    if authenticated_session is None:
        return

    username = authenticated_session.username
    await websocket.accept()
    try:
        # Drain queued messages BEFORE registering as online.
        #
        # Strictly speaking, the repeated-init pattern (every outbound message
        # carries X3DH init metadata until acknowledged) makes session
        # establishment immune to message arrival order.  Even if a live
        # message overtakes a queued one, both carry valid init metadata, so
        # the recipient can establish the session from whichever arrives first.
        #
        # We still drain first as a belt-and-suspenders measure: it guarantees
        # messages reach the client in chronological order, avoiding unnecessary
        # UI reordering and keeping the protocol stack's assumptions simple.
        await _drain_queued_packets(username, websocket)
        await online_clients.register(username, websocket)
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await online_clients.disconnect(username, websocket)


async def _require_packet_stream_session(websocket: WebSocket) -> AuthenticatedDeviceSession | None:
    token = websocket.query_params.get("token", "")
    if not token:
        await _close_packet_stream(websocket, reason="Missing bearer token")
        return None

    try:
        return require_device_session(check_session_token(token))
    except HTTPException as exc:
        await _close_packet_stream(websocket, reason=_websocket_close_reason(exc))
        return None


async def _close_packet_stream(websocket: WebSocket, reason: str) -> None:
    await websocket.close(code=1008, reason=reason)


def _websocket_close_reason(exc: HTTPException) -> str:
    detail = exc.detail
    return detail if isinstance(detail, str) and detail else "Unauthorized"


async def _drain_queued_packets(username: str, websocket: WebSocket) -> None:
    packets = fetch_queued_packets(username)
    for packet in packets:
        envelope = {
            "sender": packet.sender,
            "receiver": username,
            "payload": packet.payload,
        }
        await websocket.send_json(envelope)
        delete_queued_packet(packet.id)
