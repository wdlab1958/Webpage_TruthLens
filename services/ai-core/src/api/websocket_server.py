"""WebSocket server for real-time progress updates and streaming detection."""

import json
import asyncio
from typing import Dict, Set
from loguru import logger

from fastapi import WebSocket, WebSocketDisconnect


class ConnectionManager:
    """Manages WebSocket connections for real-time updates."""

    def __init__(self):
        self._task_connections: Dict[str, Set[WebSocket]] = {}
        self._stream_connections: Dict[str, Set[WebSocket]] = {}

    async def connect_task(self, websocket: WebSocket, task_id: str):
        await websocket.accept()
        if task_id not in self._task_connections:
            self._task_connections[task_id] = set()
        self._task_connections[task_id].add(websocket)
        logger.debug(f"WebSocket connected for task {task_id}")

    async def connect_stream(self, websocket: WebSocket, session_id: str):
        await websocket.accept()
        if session_id not in self._stream_connections:
            self._stream_connections[session_id] = set()
        self._stream_connections[session_id].add(websocket)
        logger.debug(f"WebSocket connected for stream {session_id}")

    def disconnect_task(self, websocket: WebSocket, task_id: str):
        if task_id in self._task_connections:
            self._task_connections[task_id].discard(websocket)
            if not self._task_connections[task_id]:
                del self._task_connections[task_id]

    def disconnect_stream(self, websocket: WebSocket, session_id: str):
        if session_id in self._stream_connections:
            self._stream_connections[session_id].discard(websocket)
            if not self._stream_connections[session_id]:
                del self._stream_connections[session_id]

    async def send_task_progress(self, task_id: str, progress: int, step: str, data: dict = None):
        message = {
            "type": "progress",
            "task_id": task_id,
            "progress": progress,
            "step": step,
            "data": data or {},
        }
        await self._broadcast(self._task_connections.get(task_id, set()), message)

    async def send_task_result(self, task_id: str, result: dict):
        from core.usage_notice import usage_notice
        message = {
            "type": "result",
            "task_id": task_id,
            **result,
            "usage_notice": usage_notice(),   # T5: 판정 보조 — 단독 증거로 사용할 수 없음
        }
        await self._broadcast(self._task_connections.get(task_id, set()), message)

    async def send_stream_detection(self, session_id: str, detection: dict):
        message = {
            "type": "stream_detection",
            "session_id": session_id,
            **detection,
        }
        await self._broadcast(self._stream_connections.get(session_id, set()), message)

    async def _broadcast(self, connections: Set[WebSocket], message: dict):
        disconnected = set()
        for ws in connections:
            try:
                await ws.send_json(message)
            except Exception:
                disconnected.add(ws)
        connections -= disconnected


ws_manager = ConnectionManager()


async def websocket_task_endpoint(websocket: WebSocket, task_id: str):
    """WebSocket endpoint for task progress tracking."""
    await ws_manager.connect_task(websocket, task_id)
    try:
        while True:
            # Keep connection alive, listen for client messages
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect_task(websocket, task_id)


async def websocket_stream_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for real-time stream detection results."""
    await ws_manager.connect_stream(websocket, session_id)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect_stream(websocket, session_id)


async def progress_polling_task(task_id: str, interval: float = 1.0):
    """Background task that polls Redis for progress and sends via WebSocket."""
    from core.redis_client import get_redis_client

    redis = await get_redis_client()
    last_progress = -1

    while True:
        progress_data = await redis.get_progress(task_id)
        if progress_data:
            current = progress_data.get("progress", 0)
            if current != last_progress:
                await ws_manager.send_task_progress(
                    task_id, current, progress_data.get("step", "")
                )
                last_progress = current
                if current >= 100:
                    break
        await asyncio.sleep(interval)
