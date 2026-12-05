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


# --- Nachreview #888 (N1): Keep-Alive 60 s statt SDK-Standard 5 s -------------------

def _pool(http):
    return http._transport._pool  # httpcore.AsyncConnectionPool hinter dem Standard-Transport


async def test_n1_keepalive_60s_sonst_sdk_standard():
    import anthropic
    import httpx

    for client in (_anth("sk-ant-api03-a"), _anth("sk-ant-oat01-a"), _mm("mm-a"),
                   ac._client("sk-ant-api03-b")[0]):
        http = client._client
        assert isinstance(http, anthropic.DefaultAsyncHttpxClient)
        pool = _pool(http)
        assert pool._keepalive_expiry == 60.0
        # Alles andere wie DefaultAsyncHttpxClient des SDK:
        std = anthropic.DEFAULT_CONNECTION_LIMITS
        assert pool._max_connections == std.max_connections
        assert pool._max_keepalive_connections == std.max_keepalive_connections
        assert http.follow_redirects is True
        assert any(opt[1] == __import__("socket").SO_KEEPALIVE for opt in pool._socket_options)
        # Timeout wie bisher: der an get_client übergebene Wert, am SDK-Client und am httpx-Client gleich.
        assert http.timeout == httpx.Timeout(client.timeout)


async def test_n1_timeout_wie_vorher():
    import httpx

    c = cache.get_client(api_key="k", timeout=123.0)
    assert c.timeout == 123.0
    assert c._client.timeout == httpx.Timeout(123.0)


async def test_n1_proxy_aus_umgebung_bleibt(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    http = cache.get_client(api_key="k")._client
    proxied = [t for t in http._mounts.values() if t is not None]
    assert proxied, "Proxy aus der Umgebung muss wie beim SDK-Standard greifen"
    assert all(t._pool._keepalive_expiry == 60.0 for t in proxied)


async def test_n1_cache_teilt_auch_den_http_client():
    a = _anth("sk-ant-api03-a")
    assert _anth("sk-ant-api03-a")._client is a._client
    b = _anth("sk-ant-api03-b")
    assert b._client is not a._client


async def test_n1_verworfener_client_wird_beim_aufraeumen_geschlossen(monkeypatch):
    """Lebensdauer wie bisher: das SDK schloss seinen eigenen httpx-Client in __del__."""
    geschlossen = []

    async def fake_aclose(self):
        geschlossen.append(id(self))

    alt = _anth("sk-ant-api03-alt")
    alt_id = id(alt._client)
    monkeypatch.setattr(type(alt._client), "aclose", fake_aclose)
    _anth("sk-ant-api03-neu")  # verdrängt den alten aus dem Cache
    del alt
    gc.collect()
    await asyncio.sleep(0)
    assert alt_id in geschlossen
