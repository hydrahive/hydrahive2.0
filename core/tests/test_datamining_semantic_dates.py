"""datamining_semantic reicht from_date/to_date an die Suche durch (Task c7fb2a82)."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from hydrahive.tools import datamining as dm
from hydrahive.tools._datamining_schemas import _SEMANTIC_SCHEMA


def test_semantic_reicht_datumsfilter_durch(monkeypatch):
    seen: dict = {}

    async def fake_search(q, **kw):
        seen.update(kw)
        return []
    monkeypatch.setattr("hydrahive.db.mirror_query.search_events", fake_search)
    monkeypatch.setattr(dm, "_scope", lambda ctx: None)
    ctx = SimpleNamespace(user_id="till", agent_id="a", project_id=None)
    asyncio.run(dm._semantic({"query": "x", "from_date": "2026-01-01", "to_date": "2026-02-01"}, ctx))
    assert seen["from_date"] == "2026-01-01" and seen["to_date"] == "2026-02-01" and seen["semantic"] is True


def test_schema_kennt_datumsfelder():
    assert {"from_date", "to_date"} <= set(_SEMANTIC_SCHEMA["properties"])
