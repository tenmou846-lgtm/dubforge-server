import asyncio
from collections import defaultdict
from typing import Any, Dict, Set

from fastapi import WebSocket


class WebSocketManager:
    """Manages per-project WebSocket subscribers for real-time progress updates."""

    def __init__(self):
        self._connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, project_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[project_id].add(websocket)

    async def disconnect(self, project_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections[project_id].discard(websocket)

    async def broadcast(self, project_id: str, event: Dict[str, Any]) -> None:
        async with self._lock:
            sockets = list(self._connections.get(project_id, set()))
        dead = []
        for ws in sockets:
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections[project_id].discard(ws)


ws_manager = WebSocketManager()
