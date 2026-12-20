"""Ende-Abdeckung der semantischen Suche ohne Datenbank (Task c7fb2a82). Echter pgvector-Lauf: test_semantic_tail_pg.py."""
from __future__ import annotations

import asyncio
from unittest.mock import patch

from hydrahive.db import _mirror_embed as me
from hydrahive.db import _mirror_hybrid as hy
from hydrahive.db import _mirror_search as ms
from hydrahive.db import _mirror_tasks
from hydrahive.db._mirror_scope import Scope

LONG = " ".join(f"wort{i}" for i in range(12_000))


def test_kurzes_ereignis_hat_keine_fenster():
    assert me.tail_windows({"id": "e", "text": "kurz"}) == []
    assert me.tail_windows({"id": "e", "tool_name": "Bash", "tool_input": {"command": "ls"}}) == []


def test_langes_ereignis_hat_fenster_mit_dem_ende():
    w = me.tail_windows({"id": "e", "text": LONG})
    assert w and "wort11999" in w[-1] and "wort11999" not in me.embed_text({"id": "e", "text": LONG})


def test_queue_embed_plant_fenster_nur_fuer_lange(monkeypatch):
    started: list = []

    async def fake_event(pool, eid, text, model):
        started.append(("head", eid))

    async def fake_tail(pool, eid, windows, model):
        started.append(("tail", eid, len(windows)))
    monkeypatch.setattr(me, "embed_event", fake_event)
    monkeypatch.setattr("hydrahive.db._mirror_chunks.embed_tail", fake_tail)
    monkeypatch.setattr(_mirror_tasks, "closing", False)

    async def body():
        with patch("hydrahive.llm._config.load_config", return_value={"embed_model": "m"}):
            me.queue_embed(object(), [{"id": "s", "text": "kurz"}, {"id": "l", "text": LONG}])
        await asyncio.sleep(0.01)
    asyncio.run(body())
    assert ("head", "s") in started and ("head", "l") in started
    assert [x for x in started if x[0] == "tail"] and all(x[1] == "l" for x in started if x[0] == "tail")


def _sql(chunks=True, scope=None):
    return hy.semantic_sql(scope, event_type=None, agent_name=None, username="till", from_date="2026-01-01",
                           to_date=None, limit=5, dt=ms._dt, chunks=chunks)


def test_sql_beide_zweige_mit_gleicher_sicht_und_filter():
    sc = Scope(username="till", scope="project", projects=("P1",), max_level="normal")
    sql, params = _sql(scope=sc)
    head, tail = sql.split("UNION ALL")
    for part in (head, tail):
        assert "e.username = $2" in part and "e.created_at >= $3" in part and "project_id = ANY" in part
    assert "event_embed_chunks" in tail and "event_embed_chunks" not in head
    assert "GROUP BY event_id" in sql and "min(dist)" in sql
    assert "P1" not in sql and ["P1"] in params                   # Werte nur als Parameter


def test_sql_ohne_fenster_ist_der_alte_pfad():
    sql, _ = _sql(chunks=False)
    assert "event_embed_chunks" not in sql and "UNION ALL" not in sql


def test_ohne_nutzer_kein_treffer_auch_im_fensterzweig():
    sql, _ = hy.semantic_sql(Scope(username=""), event_type=None, agent_name=None, username=None, from_date=None,
                             to_date=None, limit=5, dt=ms._dt)
    assert sql.count("FALSE") >= 2


def test_semantic_search_faellt_ohne_fenstertabelle_auf_events_zurueck():
    calls: list = []

    class Conn:
        async def execute(self, sql, *a): pass

        def transaction(self):
            class T:
                async def __aenter__(s): return None
                async def __aexit__(s, *a): return False
            return T()

        async def fetch(self, sql, *a):
            calls.append(sql)
            if "event_embed_chunks" in sql:
                raise RuntimeError('relation "event_embed_chunks" does not exist')
            return [{"id": "e1", "doc_key": "e1", "similarity": 0.9}]

    async def vec(*a, **k):
        return [0.1]
    with patch("hydrahive.llm._config.load_config", return_value={"embed_model": "m"}), \
         patch("hydrahive.llm.embed.aembed", side_effect=vec):
        rows = asyncio.run(ms._semantic_search(Conn(), "q", None, None, "till", None, None, 5, None))
    assert rows == [{"id": "e1", "similarity": 0.9}] and len(calls) == 2
