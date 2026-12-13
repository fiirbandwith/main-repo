import json
from typing import Any, Dict, Set
from fastapi import WebSocket


class ConnectionManager:
    """
    Manager WebSockets în timp real (/ws/ops).
    Sincronizează instantaneu Desktop (Next.js), Mobile (React Native + Expo)
    și alte module conectate în proiectul final.
    """

    def __init__(self) -> None:
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections.discard(websocket)

    async def send_personal(self, websocket: WebSocket, event_type: str, data: Any) -> None:
        message = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
        await websocket.send_text(message)

    async def broadcast(self, event_type: str, data: Any) -> None:
        if not self.active_connections:
            return
        message = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
        stale: list[WebSocket] = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception:
                stale.append(connection)
        for conn in stale:
            self.disconnect(conn)


ws_manager = ConnectionManager()
# /ws/public: doar programul și întârzierile — niciodată date CCTV sau AI.
public_ws_manager = ConnectionManager()
