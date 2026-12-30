from __future__ import annotations

import json
from typing import Any

from fastapi import WebSocket


class LiveHub:
    """Workspace-scoped WebSocket broadcast hub."""

    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = {}

    async def connect(self, ws: WebSocket, workspace_id: str = "default") -> None:
        await ws.accept()
        self._rooms.setdefault(workspace_id, set()).add(ws)

    def disconnect(self, ws: WebSocket, workspace_id: str | None = None) -> None:
        if workspace_id is not None:
            room = self._rooms.get(workspace_id)
            if room is not None:
                room.discard(ws)
            return
        for room in self._rooms.values():
            room.discard(ws)

    async def broadcast(self, payload: dict[str, Any], workspace_id: str = "default") -> None:
        clients = self._rooms.get(workspace_id)
        if not clients:
            return
        raw = json.dumps(payload)
        dead: list[WebSocket] = []
        for ws in list(clients):
            try:
                await ws.send_text(raw)
            except Exception:
                dead.append(ws)
        for ws in dead:
            clients.discard(ws)
