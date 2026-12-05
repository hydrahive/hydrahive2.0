"""Review Dez. 2026, Auftrag 2: ein AsyncAnthropic-Client je Schlüssel statt je Aufruf.

F1: gleicher Schlüssel/base_url → dasselbe Objekt; anderer Schlüssel → anderer Client.
F2: Schlüsselwechsel wirkt sofort (kein veralteter Schlüssel aus dem Cache).
"""
from __future__ import annotations

import asyncio
import gc

import pytest

from hydrahive.llm import _anthropic_calls as ac
from hydrahive.llm import _anthropic_client_cache as cache
from hydrahive.runner._anthropic_payload import build_anthropic_kwargs, build_minimax_kwargs

MSGS = [{"role": "user", "content": "hi"}]


@pytest.fixture(autouse=True)
def _leer():
    cache.clear()
    yield
    cache.clear()


def _anth(key: str):
    client, _ = build_anthropic_kwargs(
        key=key, model="claude-x", system_prompt="s", volatile_system=None,
        summary_system=None, cache_ttl="5m", messages=MSGS, tools=[],
        temperature=0.5, max_tokens=10, reasoning_effort=None,
    )
    return client


def _mm(key: str):
    client, _ = build_minimax_kwargs(
        api_key=key, model="MiniMax-M2", system_prompt="s", volatile_system=None,
        summary_system=None, messages=MSGS, tools=[], temperature=0.5,
        max_tokens=10, reasoning_effort=None,
    )
    return client


async def test_f1_runner_gleicher_schluessel_gleiches_objekt():
    assert _anth("sk-ant-api03-a") is _anth("sk-ant-api03-a")
    assert _anth("sk-ant-oat01-a") is _anth("sk-ant-oat01-a")
    assert _mm("mm-a") is _mm("mm-a")


async def test_f1_llm_client_gleicher_schluessel_gleiches_objekt():
    c1, o1 = ac._client("sk-ant-api03-a")
    c2, o2 = ac._client(" sk-ant-api03-a\n")
    assert c1 is c2 and o1 is o2 is False


async def test_f1_anderer_schluessel_oder_base_url_anderer_client():
    a = _anth("sk-ant-api03-a")
    b = _anth("sk-ant-api03-b")
    assert a is not b
    assert a.api_key == "sk-ant-api03-a" and b.api_key == "sk-ant-api03-b"
    # MiniMax (andere base_url) teilt sich nie den Client mit Anthropic.
    m = _mm("sk-ant-api03-b")
    assert m is not b
    assert str(m.base_url) != str(b.base_url)


async def test_f2_schluesselwechsel_wirkt_sofort():
    alt = _anth("sk-ant-api03-alt")
    neu = _anth("sk-ant-api03-neu")
    assert neu is not alt and neu.api_key == "sk-ant-api03-neu"
    # Nach dem Wechsel kommt der alte Client nie wieder aus dem Cache …
    assert _anth("sk-ant-api03-neu") is neu
    # … und es liegt je Platz nur noch genau ein Client (der neue) im Cache.
    slots = cache._CACHE[asyncio.get_running_loop()]
    clients = [c for _, c in slots.values()]
    assert neu in clients and alt not in clients

    mm_alt = _mm("mm-alt")
    mm_neu = _mm("mm-neu")
    assert mm_neu is not mm_alt
    assert mm_neu.api_key == "mm-neu"
    assert mm_neu._custom_headers["Authorization"] == "Bearer mm-neu"


async def test_f2_oauth_wechsel_ueber_llm_client():
    c1, _ = ac._client("sk-ant-oat01-alt")
    c2, oauth = ac._client("sk-ant-oat01-neu")
    assert oauth is True and c1 is not c2 and c2.auth_token == "sk-ant-oat01-neu"


async def test_kein_klartext_schluessel_im_cache_schluessel():
    _anth("sk-ant-api03-geheim")
    slots = cache._CACHE[asyncio.get_running_loop()]
    for slot, (fp, _c) in slots.items():
        assert "geheim" not in repr(slot) and "geheim" not in fp


def test_pro_event_loop_getrennt_und_ohne_loop_kein_cache():
    async def hole():
        return _anth("sk-ant-api03-a")
    a = asyncio.run(hole())
    b = asyncio.run(hole())
    assert a is not b  # httpx-Pools sind an den Loop gebunden
    assert _anth("sk-ant-api03-a") is not _anth("sk-ant-api03-a")  # ohne Loop
    gc.collect()
    assert len(cache._CACHE) == 0  # beendete Loops halten keinen Cache-Eintrag
