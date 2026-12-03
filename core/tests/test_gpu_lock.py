"""GPU-Sperre zwischen ComfyUI und Blender (Entscheidung Till 30.11.2026: Render wartet)."""
from __future__ import annotations

import asyncio

import pytest

from hydrahive.system import gpu_lock


@pytest.fixture(autouse=True)
def fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gpu_lock, "POLL_S", 0.01)
    monkeypatch.setattr(gpu_lock, "_holder", None)


async def test_second_user_waits_until_first_is_done() -> None:
    order: list[str] = []

    async def job(name: str, hold: float) -> None:
        async with gpu_lock.lease(name, max_wait_s=5):
            order.append(f"start {name}")
            await asyncio.sleep(hold)
            order.append(f"ende {name}")

    await asyncio.gather(job("comfyui", 0.1), job("blender", 0))
    assert order == ["start comfyui", "ende comfyui", "start blender", "ende blender"]


async def test_never_two_holders_at_once() -> None:
    seen: list[str | None] = []

    async def job(name: str) -> None:
        async with gpu_lock.lease(name, max_wait_s=5):
            seen.append(gpu_lock.holder())
            await asyncio.sleep(0.02)
            seen.append(gpu_lock.holder())

    await asyncio.gather(*(job(f"j{i}") for i in range(5)))
    for i in range(0, len(seen), 2):
        assert seen[i] == seen[i + 1] and seen[i] is not None


async def test_timeout_raises_gpu_busy_and_names_holder() -> None:
    async with gpu_lock.lease("comfyui", max_wait_s=5):
        with pytest.raises(gpu_lock.GpuBusy, match="comfyui"):
            async with gpu_lock.lease("blender", max_wait_s=0.05):
                pytest.fail("darf nicht laufen")


async def test_released_after_error() -> None:
    with pytest.raises(RuntimeError):
        async with gpu_lock.lease("blender", max_wait_s=1):
            raise RuntimeError("Render kaputt")
    assert gpu_lock.holder() is None


async def test_external_comfyui_job_blocks_until_free() -> None:
    state = {"busy": True, "calls": 0}

    async def extra() -> bool:
        state["calls"] += 1
        if state["calls"] >= 3:
            state["busy"] = False
        return state["busy"]

    async with gpu_lock.lease("blender", max_wait_s=5, extra_busy=extra):
        assert state["calls"] >= 3


async def test_external_busy_times_out() -> None:
    async def always() -> bool:
        return True

    with pytest.raises(gpu_lock.GpuBusy):
        async with gpu_lock.lease("blender", max_wait_s=0.05, extra_busy=always):
            pytest.fail("darf nicht laufen")
    assert gpu_lock.holder() is None


@pytest.mark.parametrize("base,local", [
    ("http://127.0.0.1:8188", True), ("http://localhost:8188", True), ("http://[::1]:8188", True),
    ("http://10.0.0.5:8188", False), ("https://comfy.example.org", False), ("", False),
])
def test_only_local_comfyui_counts(base: str, local: bool) -> None:
    assert gpu_lock.is_local_provider({"api_base": base}) is local


async def test_comfyui_busy_reads_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx
    monkeypatch.setattr("hydrahive.llm._config.load_config", lambda: {"media_backends": [
        {"id": "local-gpu", "type": "comfyui", "api_base": "http://127.0.0.1:8188"},
        {"id": "wks", "type": "comfyui", "api_base": "http://10.0.0.5:8188"},       # fremd: ignoriert
    ]})
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"queue_running": [["x"]], "queue_pending": []})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert await gpu_lock.comfyui_busy() is True
    assert seen == ["http://127.0.0.1:8188/queue"]


async def test_comfyui_unreachable_counts_as_free(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx
    monkeypatch.setattr("hydrahive.llm._config.load_config", lambda: {"media_backends": [
        {"id": "local-gpu", "type": "comfyui", "api_base": "http://127.0.0.1:8188"}]})

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("aus")

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert await gpu_lock.comfyui_busy() is False


async def test_idle_queue_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx
    monkeypatch.setattr("hydrahive.llm._config.load_config", lambda: {"media_backends": [
        {"id": "local-gpu", "type": "comfyui", "api_base": "http://127.0.0.1:8188"}]})
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"queue_running": [], "queue_pending": []})), **kw))
    assert await gpu_lock.comfyui_busy() is False


async def test_local_comfyui_runner_takes_the_lock(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """Ein lokaler ComfyUI-Lauf hält die GPU, damit Blender währenddessen wartet."""
    from hydrahive.llm.video_backends import _runner

    held: list[str | None] = []

    async def fake_run(*a, **k):
        held.append(gpu_lock.holder())
        return tmp_path / "x.png"

    monkeypatch.setattr(_runner, "_run", fake_run)
    await _runner.run_local_media(object(), {"api_base": "http://127.0.0.1:8188"}, "m", object(), tmp_path)
    await _runner.run_local_media(object(), {"api_base": "http://10.0.0.5:8188"}, "m", object(), tmp_path)
    assert held == ["comfyui", None]            # entfernter Arbeitsplatz: keine lokale Sperre
