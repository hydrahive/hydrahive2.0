"""spawn(): Hintergrund-Tasks mit gehaltener Referenz (Review Dez. 2026, Auftrag 5)."""
from __future__ import annotations

import asyncio
import gc
import logging

import pytest

from hydrahive import _tasks
from hydrahive._tasks import spawn


@pytest.mark.asyncio
async def test_spawn_haelt_referenz_ueber_gc():
    gate = asyncio.Event()
    done = []

    async def job():
        await gate.wait()
        done.append(True)

    task = spawn(job(), name="t-gc")
    assert task.get_name() == "t-gc"
    del task
    gc.collect()
    assert len(_tasks._background) == 1
    gate.set()
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert done == [True]
    assert not _tasks._background


@pytest.mark.asyncio
async def test_spawn_loggt_ausnahme_und_leert_set(caplog):
    async def boom():
        raise RuntimeError("kaputt")

    with caplog.at_level(logging.ERROR, logger="hydrahive._tasks"):
        task = spawn(boom(), name="t-boom")
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.sleep(0)
    assert not _tasks._background
    assert any("t-boom" in r.getMessage() and r.exc_info for r in caplog.records)


@pytest.mark.asyncio
async def test_spawn_abbruch_wird_nicht_als_fehler_geloggt(caplog):
    async def ewig():
        await asyncio.sleep(3600)

    with caplog.at_level(logging.ERROR, logger="hydrahive._tasks"):
        task = spawn(ewig())
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.sleep(0)
    assert not _tasks._background
    assert not caplog.records
