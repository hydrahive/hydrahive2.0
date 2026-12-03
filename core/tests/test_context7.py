"""context7_search / context7_docs — gemockt gegen httpx.MockTransport, kein echtes Netz."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from hydrahive.credentials import store as cred_store
from hydrahive.credentials.models import Credential
from hydrahive.tools import context7
from hydrahive.tools._context7_client import Context7Error
from hydrahive.tools.base import ToolContext

SECRET = "ctx7-" + "s" * 20


def _ctx(user: str = "u1") -> ToolContext:
    return ToolContext(session_id="s", agent_id="a", user_id=user, workspace=Path("/tmp"))


def _mock(monkeypatch, handler) -> list[httpx.Request]:
    """Ersetzt httpx.AsyncClient im Client-Modul durch einen MockTransport. Gibt die
    Liste der empfangenen Requests zurück (wird vom handler befüllt)."""
    import hydrahive.tools._context7_client as client_mod
    real = httpx.AsyncClient
    sent: list[httpx.Request] = []

    def _wrapped(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return handler(request)

    def fake_client(*a, **kw):
        kw["transport"] = httpx.MockTransport(_wrapped)
        return real(*a, **kw)

    monkeypatch.setattr(client_mod.httpx, "AsyncClient", fake_client)
    return sent


SEARCH_PAYLOAD = {
    "results": [
        {"id": "/mrdoob/three.js", "title": "three.js", "description": "3D-Lib",
         "versions": ["r169"], "trustScore": 9, "benchmarkScore": 8,
         "lastUpdateDate": "2026-11-01", "totalSnippets": 500},
    ]
}


# ---------------------------------------------------------------- Registry/Schema

def test_tools_in_registry():
    from hydrahive.tools import REGISTRY
    assert "context7_search" in REGISTRY
    assert "context7_docs" in REGISTRY


def test_search_schema_required():
    from hydrahive.tools import REGISTRY
    schema = REGISTRY["context7_search"].schema
    assert schema["required"] == ["library_name", "query"]


def test_docs_schema_required():
    from hydrahive.tools import REGISTRY
    schema = REGISTRY["context7_docs"].schema
    assert schema["required"] == ["library_id", "query"]


def test_in_web_category():
    from hydrahive.catalog.categories import CATEGORY_MAP
    assert "context7_search" in CATEGORY_MAP["web"]
    assert "context7_docs" in CATEGORY_MAP["web"]


# ---------------------------------------------------------------- Auth: anonym vs. Bearer

def test_anonymous_without_credential(monkeypatch):
    sent = _mock(monkeypatch, lambda req: httpx.Response(200, json=SEARCH_PAYLOAD))
    res = asyncio.run(context7._search_execute(
        {"library_name": "three.js", "query": "setMeshoptDecoder"}, _ctx("ohne-credential")))
    assert res.success is True
    assert res.metadata["anonymous"] is True
    assert "ohne Schlüssel" in res.metadata["hinweis"]
    assert "Authorization" not in sent[0].headers


def test_bearer_header_wenn_credential_vorhanden(monkeypatch):
    user = "mit-credential"
    ok, err = cred_store.save_credential(user, Credential(name="context7_api", type="bearer", value=SECRET))
    assert ok, err
    try:
        sent = _mock(monkeypatch, lambda req: httpx.Response(200, json=SEARCH_PAYLOAD))
        res = asyncio.run(context7._search_execute(
            {"library_name": "three.js", "query": "setMeshoptDecoder"}, _ctx(user)))
        assert res.success is True
        assert res.metadata["anonymous"] is False
        assert "hinweis" not in res.metadata
        assert sent[0].headers["Authorization"] == f"Bearer {SECRET}"
    finally:
        cred_store.delete_credential(user, "context7_api")


def test_schluessel_taucht_nie_im_ergebnis_oder_fehler_auf(monkeypatch):
    user = "secret-leak-check"
    ok, err = cred_store.save_credential(user, Credential(name="context7_api", type="bearer", value=SECRET))
    assert ok, err
    try:
        _mock(monkeypatch, lambda req: httpx.Response(500, text="kaputt"))
        res = asyncio.run(context7._search_execute(
            {"library_name": "three.js", "query": "x"}, _ctx(user)))
        assert res.success is False
        assert SECRET not in (res.error or "")
        assert SECRET not in json.dumps(res.metadata)
    finally:
        cred_store.delete_credential(user, "context7_api")


# ---------------------------------------------------------------- Suche: Ergebnis-Form

def test_search_liefert_kompakte_liste(monkeypatch):
    _mock(monkeypatch, lambda req: httpx.Response(200, json=SEARCH_PAYLOAD))
    res = asyncio.run(context7._search_execute(
        {"library_name": "three.js", "query": "setMeshoptDecoder"}, _ctx()))
    assert res.success is True
    hit = res.output["results"][0]
    assert hit["id"] == "/mrdoob/three.js"
    assert hit["title"] == "three.js"
    assert hit["versions"] == ["r169"]
    assert hit["trustScore"] == 9
    assert hit["benchmarkScore"] == 8
    assert hit["lastUpdateDate"] == "2026-11-01"
    assert "description" not in hit
    assert "totalSnippets" not in hit


def test_search_kappt_bei_zehn(monkeypatch):
    payload = {"results": [{"id": f"/org/repo{i}", "title": f"r{i}"} for i in range(25)]}
    _mock(monkeypatch, lambda req: httpx.Response(200, json=payload))
    res = asyncio.run(context7._search_execute({"library_name": "x", "query": "y"}, _ctx()))
    assert len(res.output["results"]) == 10


def test_search_fehlende_felder():
    res = asyncio.run(context7._search_execute({"query": "x"}, _ctx()))
    assert res.success is False
    res2 = asyncio.run(context7._search_execute({"library_name": "x"}, _ctx()))
    assert res2.success is False


# ---------------------------------------------------------------- library_id Validierung

@pytest.mark.parametrize("bad_id", [
    "mrdoob/three.js", "/mrdoob", "/mrdoob/three.js/r169/extra",
    "/mrdoob/three js", "", "/a/b;rm", "//", "/a//b",
])
def test_invalid_library_id_abgelehnt(bad_id):
    res = asyncio.run(context7._docs_execute({"library_id": bad_id, "query": "x"}, _ctx()))
    assert res.success is False
    assert "library_id" in res.error


@pytest.mark.parametrize("good_id", ["/mrdoob/three.js", "/mrdoob/three.js/r169"])
def test_valid_library_id_akzeptiert(monkeypatch, good_id):
    _mock(monkeypatch, lambda req: httpx.Response(200, text="### Titel\nSource: https://x\nCode"))
    res = asyncio.run(context7._docs_execute({"library_id": good_id, "query": "x"}, _ctx()))
    assert res.success is True


# ---------------------------------------------------------------- 429 Rate-Limit

def test_429_liefert_verstaendlichen_fehler_mit_wartezeit(monkeypatch):
    def handler(req):
        return httpx.Response(429, headers={"Retry-After": "30"})
    _mock(monkeypatch, handler)
    res = asyncio.run(context7._search_execute({"library_name": "x", "query": "y"}, _ctx()))
    assert res.success is False
    assert "30" in res.error
    assert "Rate-Limit" in res.error


def test_429_ohne_retry_after_noch_lesbar(monkeypatch):
    _mock(monkeypatch, lambda req: httpx.Response(429))
    res = asyncio.run(context7._docs_execute({"library_id": "/a/b", "query": "y"}, _ctx()))
    assert res.success is False
    assert "Rate-Limit" in res.error


# ---------------------------------------------------------------- docs: Kürzung

def test_docs_kuerzt_bei_max_chars(monkeypatch):
    long_text = "### Titel\nSource: https://x\n" + ("Code " * 5000)
    _mock(monkeypatch, lambda req: httpx.Response(200, text=long_text))
    res = asyncio.run(context7._docs_execute(
        {"library_id": "/a/b", "query": "y", "max_chars": 100}, _ctx()))
    assert res.success is True
    assert res.metadata["truncated"] is True
    assert len(res.output) > 100  # Hinweistext kommt dazu
    assert res.output.startswith(long_text[:100])
    assert "abgeschnitten" in res.output


def test_docs_max_chars_obergrenze(monkeypatch):
    _mock(monkeypatch, lambda req: httpx.Response(200, text="kurz"))
    res = asyncio.run(context7._docs_execute(
        {"library_id": "/a/b", "query": "y", "max_chars": 999_999}, _ctx()))
    assert res.success is True
    assert res.metadata["truncated"] is False


def test_docs_kein_hinweis_bei_vollstaendigem_text(monkeypatch):
    _mock(monkeypatch, lambda req: httpx.Response(200, text="### Titel\nSource: https://x\nCode"))
    res = asyncio.run(context7._docs_execute({"library_id": "/a/b", "query": "y"}, _ctx()))
    assert res.success is True
    assert res.metadata["truncated"] is False
    assert "abgeschnitten" not in res.output


# ---------------------------------------------------------------- Eingaben begrenzen

def test_query_wird_gekappt(monkeypatch):
    sent = _mock(monkeypatch, lambda req: httpx.Response(200, json=SEARCH_PAYLOAD))
    long_query = "x" * 1000
    asyncio.run(context7._search_execute({"library_name": "y", "query": long_query}, _ctx()))
    sent_query = sent[0].url.params.get("query")
    assert len(sent_query) == context7._QUERY_MAX


def test_library_name_wird_gekappt(monkeypatch):
    sent = _mock(monkeypatch, lambda req: httpx.Response(200, json=SEARCH_PAYLOAD))
    long_name = "y" * 500
    asyncio.run(context7._search_execute({"library_name": long_name, "query": "x"}, _ctx()))
    sent_name = sent[0].url.params.get("libraryName")
    assert len(sent_name) == context7._NAME_MAX


def test_context7_error_text_enthaelt_keinen_schluessel():
    err = Context7Error("Context7: HTTP 500")
    assert "Bearer" not in str(err)
