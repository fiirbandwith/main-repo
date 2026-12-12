"""WebSocket hub: WS /ws/v1/live-lyrics?stage_id=<id> with per-stage rooms."""
from __future__ import annotations

import logging
from typing import Dict, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.booth_simulator import booth_manager

log = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])


class ConnectionManager:
    def __init__(self) -> None:
        self._rooms: Dict[str, Set[WebSocket]] = {}

    async def connect(self, ws: WebSocket, stage_id: str) -> None:
        await ws.accept()
        self._rooms.setdefault(stage_id, set()).add(ws)
        log.info("WS client connected to stage %s (%d total)", stage_id, len(self._rooms[stage_id]))

    def disconnect(self, ws: WebSocket, stage_id: str) -> None:
        room = self._rooms.get(stage_id)
        if room is not None:
            room.discard(ws)
            if not room:
                del self._rooms[stage_id]

    async def broadcast(self, stage_id: str, message: dict) -> None:
        room = self._rooms.get(stage_id)
        if not room:
            return
        import json

        payload = json.dumps(message, ensure_ascii=False)
        dead = []
        for ws in list(room):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws, stage_id)


manager = ConnectionManager()


async def _broadcast(stage_id: str, message: dict) -> None:
    await manager.broadcast(stage_id, message)


# Wire the booth manager to this hub.
booth_manager.set_broadcast_fn(_broadcast)


@router.websocket("/ws/v1/live-lyrics")
async def live_lyrics(ws: WebSocket, stage_id: str = "main-stage") -> None:
    await manager.connect(ws, stage_id)
    try:
        while True:
            data = await ws.receive_text()
            if data == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        log.debug("WS error on stage %s: %s", stage_id, exc)
    finally:
        manager.disconnect(ws, stage_id)