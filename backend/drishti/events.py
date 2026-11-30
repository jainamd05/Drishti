"""In-process event hub: pushes data changes, notifications and client actions to every
connected WebSocket, so the screen updates the moment an action completes."""
from __future__ import annotations

import asyncio
from contextvars import ContextVar
from typing import Any


class EventHub:
    def __init__(self) -> None:
        self.queues: set[asyncio.Queue] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def subscribe(self) -> asyncio.Queue:
        self.loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.queues.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.queues.discard(q)

    def publish(self, event: dict[str, Any]) -> None:
        """Safe to call from any thread."""
        if not self.queues or self.loop is None:
            return

        def put() -> None:
            for q in list(self.queues):
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(event)

        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            put()
        elif not self.loop.is_closed():
            self.loop.call_soon_threadsafe(put)


class _CurrentHub:
    """Forwards to the event hub of the device being served.

    In multi-device mode (see tenants.py) every device has its own EventHub, selected through a
    context variable that is set per request, per WebSocket and per scheduler task, so events
    never reach another device's screen. The value is read in the *calling* thread, before
    publish() hands off to the event loop. Without a device context (single-user mode and the
    tests) this is the one shared hub, exactly as before.
    """

    def __getattr__(self, name: str) -> Any:
        return getattr(current_hub.get(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(current_hub.get(), name, value)


_default_hub = EventHub()
current_hub: ContextVar[EventHub] = ContextVar("drishti_hub", default=_default_hub)
hub = _CurrentHub()
