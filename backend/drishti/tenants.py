"""Multi-device mode: every phone or browser gets its own private Drishti.

Run with:  uvicorn drishti.tenants:create_router --factory

The key every client already sends (the X-Drishti-Token header, or ?key= on /ws and on links)
is used as a device ID. The clients generate a long random one on first launch. Each device gets
its own SQLite file, reminder scheduler and event hub by running a separate instance of the
normal single-user app (main.create_app). Devices share nothing except the static web files and
the AI provider configuration, so one person never sees another person's data or notifications.

The single-user entry point (drishti.main:create_app) is unchanged.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import traceback
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from fastapi import FastAPI
from starlette.responses import JSONResponse
from starlette.websockets import WebSocket

from .config import settings
from .db import Database
from .events import EventHub, current_hub
from .main import create_app

# Long enough that IDs cannot be guessed, and restricted so an ID can never form a file path.
DEVICE_ID = re.compile(r"^[A-Za-z0-9_-]{20,64}$")


class _Device:
    def __init__(self, app: FastAPI, hub: EventHub, db: Database) -> None:
        self.app, self.hub, self.db = app, hub, db


class DeviceRouter:
    """ASGI app that hands each request to the app instance of the device that sent it."""

    def __init__(self, data_dir: str, *, max_devices: int = 300, run_scheduler: bool | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.max_devices = max_devices
        self.run_scheduler = run_scheduler
        self.devices: dict[str, _Device] = {}
        self._lock: asyncio.Lock | None = None
        self._stack = AsyncExitStack()
        # Serves only the web files and /api/health. Every other /api path and /ws is routed to
        # a device below, so this throwaway in-memory database never holds anyone's data.
        self.public = create_app(Database(":memory:"), run_scheduler=False, access_token="")

    # ---- ASGI entry ------------------------------------------------------------
    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            await self._lifespan(receive, send)
            return
        path = scope.get("path", "")
        personal = scope["type"] == "websocket" or (path.startswith("/api/") and path != "/api/health")
        if not personal:
            await self.public(scope, receive, send)
            return

        key = _device_key(scope)
        if not key or not DEVICE_ID.match(key):
            await _reject(scope, receive, send, 401, "Device key missing or invalid. Please update the app.")
            return
        try:
            device = await self._device(key)
        except _Full:
            await _reject(scope, receive, send, 503, "This demo server is full. Please try again later.")
            return

        token = current_hub.set(device.hub)
        try:
            await device.app(scope, receive, send)
        finally:
            current_hub.reset(token)

    # ---- devices -----------------------------------------------------------------
    async def _device(self, key: str) -> _Device:
        name = hashlib.sha256(key.encode()).hexdigest()[:32]  # the ID itself never appears on disk
        device = self.devices.get(name)
        if device:
            return device
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            device = self.devices.get(name)
            if device:
                return device
            path = self.data_dir / f"{name}.db"
            if not path.exists() and len(self.devices) >= self.max_devices:
                raise _Full
            return await self._open(name, path)

    async def _open(self, name: str, path: Path) -> _Device:
        db = await asyncio.to_thread(Database, str(path))
        hub = EventHub()
        app = create_app(db, run_scheduler=self.run_scheduler, access_token="")
        # Start the device's lifespan (its reminder scheduler) with its own hub selected; the
        # scheduler task copies this context when it is created and keeps it.
        token = current_hub.set(hub)
        try:
            await self._stack.enter_async_context(app.router.lifespan_context(app))
        finally:
            current_hub.reset(token)
        device = _Device(app, hub, db)
        self.devices[name] = device
        return device

    async def _open_existing(self) -> None:
        """Reopen every saved device at startup so reminders keep firing after a restart."""
        if not self.data_dir.exists():
            return
        files = sorted(self.data_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in files[: self.max_devices]:
            try:
                await self._open(path.stem, path)
            except Exception:  # noqa: BLE001 - one bad file must not stop everyone else's reminders
                traceback.print_exc()

    async def _lifespan(self, receive: Any, send: Any) -> None:
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                try:
                    await self._open_existing()
                except Exception as exc:  # noqa: BLE001
                    await send({"type": "lifespan.startup.failed", "message": str(exc)})
                    return
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                await self._stack.aclose()
                for device in self.devices.values():
                    device.db.close()
                await send({"type": "lifespan.shutdown.complete"})
                return


class _Full(Exception):
    pass


def _device_key(scope: dict) -> str:
    for name, value in scope.get("headers") or []:
        if name == b"x-drishti-token" and value:
            return value.decode("latin-1").strip()
    query = parse_qs((scope.get("query_string") or b"").decode("latin-1"))
    return (query.get("key") or [""])[0].strip()


async def _reject(scope: dict, receive: Any, send: Any, status: int, detail: str) -> None:
    if scope["type"] == "websocket":
        await WebSocket(scope, receive, send).close(code=4000 + status)
    else:
        await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)


def create_router() -> DeviceRouter:
    data_dir = os.environ.get("DRISHTI_DEVICES_DIR") or str(Path(settings.db_path).parent / "devices")
    return DeviceRouter(data_dir, max_devices=int(os.environ.get("DRISHTI_MAX_DEVICES", "300")))
