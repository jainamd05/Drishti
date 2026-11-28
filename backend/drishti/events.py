"""In-process event hub: pushes data changes, notifications and client actions to every
connected WebSocket, so the screen updates the moment an action completes."""
from __future__ import annotations

import asyncio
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


hub = EventHub()
