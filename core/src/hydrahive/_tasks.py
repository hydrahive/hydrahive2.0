"""Fire-and-forget-Tasks mit gehaltener Referenz.

asyncio hält von create_task() nur eine schwache Referenz; eine Task ohne
eigene Referenz kann mitten im Lauf vom Garbage Collector eingesammelt werden
(Ruff RUF006). spawn() hält sie bis zum Ende in einem Set und loggt eine
unbehandelte Ausnahme, statt sie still zu verschlucken.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

logger = logging.getLogger(__name__)

_background: set[asyncio.Task[Any]] = set()


def _on_done(task: asyncio.Task[Any]) -> None:
    _background.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error("Hintergrund-Task %s fehlgeschlagen", task.get_name(), exc_info=exc)


def spawn(coro: Coroutine[Any, Any, Any], name: str | None = None) -> asyncio.Task[Any]:
    """Startet `coro` als Hintergrund-Task und hält die Referenz bis zum Ende."""
    task = asyncio.create_task(coro, name=name)
    _background.add(task)
    task.add_done_callback(_on_done)
    return task


async def drain(timeout: float) -> int:
    """Beim Herunterfahren: auf laufende spawn()-Tasks warten, gemeinsames Zeitlimit für alle.

    Was danach noch läuft, wird abgebrochen. Gibt die Anzahl abgebrochener Tasks zurück.
    """
    tasks = [t for t in _background if not t.done()]
    if not tasks:
        return 0
    _, pending = await asyncio.wait(tasks, timeout=timeout)
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
        logger.warning("%d Hintergrund-Task(s) beim Herunterfahren abgebrochen", len(pending))
    return len(pending)
