"""Server-sent events: a ticker that runs only while someone is listening."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator

from app.engine import Engine

KEEP_ALIVE_SECONDS = 15
log = logging.getLogger(__name__)


class Hub:
    def __init__(self, engine: Engine, interval: float):
        self.engine, self.interval = engine, interval
        self.listeners: set[asyncio.Queue] = set()
        self.task: asyncio.Task | None = None

    async def _tick(self) -> None:
        while True:
            await asyncio.sleep(self.interval)
            try:
                event = await asyncio.to_thread(self.engine.live_event)
            except Exception:  # e.g. the database is briefly locked; try again next tick
                log.exception("Could not make a live event")
                continue
            if event:
                for queue in self.listeners:
                    if not queue.full():
                        queue.put_nowait(event)

    async def stream(self) -> AsyncIterator[str]:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self.listeners.add(queue)
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._tick())
        try:
            yield ": connected\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), KEEP_ALIVE_SECONDS)
                    yield f"data: {json.dumps(event)}\n\n"
                except TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            self.listeners.discard(queue)
            if not self.listeners and self.task:
                self.task.cancel()
                self.task = None
