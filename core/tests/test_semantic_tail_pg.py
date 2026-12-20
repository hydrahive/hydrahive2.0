"""Ende langer Ereignisse semantisch auffindbar – gegen ECHTES Postgres + pgvector (Task c7fb2a82).

Läuft nur mit ``HH_TEST_PG_DSN`` (Postgres mit installierter pgvector-Erweiterung, Rolle darf Datenbanken anlegen);
sonst übersprungen (CI-Runner hat kein pgvector). Es wird eine eigene Wegwerf-Datenbank angelegt und wieder gelöscht.
Embeddings sind deterministisch (Stichwort → Dimension), kein API-Aufruf.
"""
from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

DSN = os.environ.get("HH_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="HH_TEST_PG_DSN nicht gesetzt (Postgres + pgvector nötig)")

DIM = 8
KEYS = ["zebra", "otter", "filler"]            # Dimension i = Stichwort i vorhanden (binär), Rest 0
FILLER = " ".join(f"filler{i % 50}" for i in range(14_000))


def _vec(text: str) -> list[float]:
    v = [1.0 if k in text else 0.0 for k in KEYS] + [0.0] * (DIM - len(KEYS))
    n = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / n for x in v]


async def _fake_batch(texts, model, embed_type="db", _retry=3):
    return [_vec(t) for t in texts]


async def _fake_one(text, model, embed_type="db"):
    return _vec(text)


async def _make_db():
    import asyncpg
    from hydrahive.db._mirror_chunks import ensure_chunk_table
    from hydrahive.db._mirror_ddl import DDL_TABLES
    from hydrahive.db._mirror_docs import DDL as DOCS_DDL
    name = f"hh_tail_{uuid.uuid4().hex[:8]}"
    admin = await asyncpg.connect(DSN)
    await admin.execute(f"CREATE DATABASE {name}")
    await admin.close()
    dsn = DSN.rsplit("/", 1)[0] + "/" + name if "?" not in DSN else DSN.replace("/postgres?", f"/{name}?")
    pool = await asyncpg.create_pool(dsn, min_size=1, max_size=4)
    async with pool.acquire() as c:
        await c.execute("CREATE EXTENSION IF NOT EXISTS vector")
        await c.execute(DDL_TABLES)
        await c.execute(f"ALTER TABLE events ADD COLUMN embedding vector({DIM}), ADD COLUMN embedding_model TEXT, "
                        "ADD COLUMN embedded_at TIMESTAMPTZ")
        await c.execute(DOCS_DDL)
        await ensure_chunk_table(c, DIM)
    return pool, name


async def _drop_db(pool, name):
    import asyncpg
    await pool.close()
    admin = await asyncpg.connect(DSN)
    await admin.execute(f"DROP DATABASE {name} WITH (FORCE)")
    await admin.close()


async def _insert(pool, eid, text, user="till", project="P1", etype="assistant_text"):
    async with pool.acquire() as c:
        await c.execute(
            "INSERT INTO events (id, message_id, session_id, block_index, username, project_id, event_type, text, "
            "created_at) VALUES ($1,$1,'s1',0,$2,$3,$4,$5,$6)",
            eid, user, project, etype, text, datetime(2026, 1, 5, tzinfo=timezone.utc))


def _run(coro_fn):
    async def body():
        pool, name = await _make_db()
        try:
            return await coro_fn(pool)
        finally:
            await _drop_db(pool, name)
    with patch("hydrahive.llm.embed.aembed_batch", _fake_batch), patch("hydrahive.llm.embed.aembed", _fake_one), \
         patch("hydrahive.llm._config.load_config", return_value={"embed_model": "fake"}):
        return asyncio.run(body())


async def _search(pool, q, **kw):
    from hydrahive.db._mirror_search import _semantic_search
    async with pool.acquire() as c:
        return await _semantic_search(c, q, kw.get("event_type"), None, kw.get("username"), kw.get("from_date"),
                                      kw.get("to_date"), kw.get("limit", 5), kw.get("scope"))


async def _embed_live(pool, eid, text):
    """Schreibweg wie queue_embed: Kopf (events.embedding) + Fenster (event_embed_chunks)."""
    from hydrahive.db import _mirror_embed as me
    ev = {"id": eid, "text": text}
    await me.embed_event(pool, eid, me.embed_text(ev), "fake")
    from hydrahive.db._mirror_chunks import embed_tail
    await embed_tail(pool, eid, me.tail_windows(ev), "fake")


LONG = FILLER + " am Ende steht das Wort zebra."


def test_ende_eines_langen_ereignisses_wird_gefunden_nur_mit_fenstern():
    async def body(pool):
        await _insert(pool, "long", LONG)
        await _embed_live(pool, "long", LONG)
        hits = await _search(pool, "zebra")
        async with pool.acquire() as c:
            head = await c.fetchval("SELECT embedding::text FROM events WHERE id='long'")
            n = await c.fetchval("SELECT count(*) FROM event_embed_chunks WHERE chunk_idx >= 0")
            await c.execute("DELETE FROM event_embed_chunks WHERE chunk_idx >= 0")
        return hits, head, n, await _search(pool, "zebra")
    hits, head, n, without = _run(body)
    assert [h["id"] for h in hits] == ["long"] and hits[0]["similarity"] > 0.5
    assert n >= 4                                           # mehrere Fenster
    assert without == [] or without[0]["similarity"] < 0.1  # ohne Fenster: Ende unsichtbar (Beleg für die Lücke)


def test_kurzes_ereignis_unveraendert_keine_fenster_ergebnis_je_ereignis_einmal():
    async def body(pool):
        await _insert(pool, "short", "ein kurzer otter text")
        await _embed_live(pool, "short", "ein kurzer otter text")
        await _insert(pool, "long", LONG)
        await _embed_live(pool, "long", LONG)
        async with pool.acquire() as c:
            tails = await c.fetchval("SELECT count(*) FROM event_embed_chunks WHERE event_id='short'")
            cnt = await c.fetchval("SELECT count(*) FROM events")
        return tails, cnt, await _search(pool, "otter"), await _search(pool, "zebra", limit=10)
    tails, cnt, otter, zebra = _run(body)
    assert tails == 0 and cnt == 2                           # events-Zeilen unverändert (keine Zusatz-Ereignisse)
    assert otter[0]["id"] == "short"
    ids = [h["id"] for h in zebra]
    assert ids.count("long") == 1                            # mehrere Fenster → EIN Treffer (MIN-Distanz)


def test_sicht_gilt_auch_fuer_fenster():
    from hydrahive.db._mirror_scope import Scope

    async def body(pool):
        await _insert(pool, "mine", LONG, user="till", project="P1")
        await _insert(pool, "theirs", LONG, user="anna", project="P1")
        await _insert(pool, "otherproj", LONG, user="till", project="P2")
        for e in ("mine", "theirs", "otherproj"):
            await _embed_live(pool, e, LONG)
        sc = Scope(username="till", scope="project", projects=("P1",), max_level="normal")
        return await _search(pool, "zebra", scope=sc, limit=10), await _search(pool, "zebra", scope=Scope(username=""))
    seen, nobody = _run(body)
    assert [h["id"] for h in seen] == ["mine"] and nobody == []


def test_datumsfilter_und_typfilter_wirken_auf_fenster():
    async def body(pool):
        await _insert(pool, "long", LONG)
        await _embed_live(pool, "long", LONG)
        return (await _search(pool, "zebra", from_date="2026-02-01"), await _search(pool, "zebra", to_date="2026-01-31"),
                await _search(pool, "zebra", event_type="thinking"), await _search(pool, "zebra", event_type="assistant_text"))
    later, within, other_type, same_type = _run(body)
    assert later == [] and other_type == [] and len(within) == 1 and len(same_type) == 1


def test_bestandsnachtrag_nur_lange_idempotent_und_zaehlung():
    from hydrahive.db import _mirror_tail_backfill as tb

    async def body(pool):
        await _insert(pool, "long", LONG)
        await _insert(pool, "short", "kurz otter")
        est = await tb.estimate(pool)
        s1 = await tb.backfill_tails(pool, "fake")
        s2 = await tb.backfill_tails(pool, "fake")
        async with pool.acquire() as c:
            marks = await c.fetchval("SELECT count(*) FROM event_embed_chunks WHERE chunk_idx = -1")
            wins = await c.fetchval("SELECT count(*) FROM event_embed_chunks WHERE chunk_idx >= 0")
            await c.execute("DELETE FROM events WHERE id='long'")
            left = await c.fetchval("SELECT count(*) FROM event_embed_chunks WHERE event_id='long'")
        return est, s1, s2, marks, wins, left
    est, s1, s2, marks, wins, left = _run(body)
    assert est["candidates"] == 1 and est["sample_long"] == 1 and est["sample_windows"] >= 4   # kurzes: Bytes-Vorfilter
    assert s1["with_windows"] == 1 and s1["windows"] == wins >= 4 and marks == 1
    assert s2["checked"] == 0                                # zweiter Lauf: nichts mehr zu tun
    assert left == 0                                         # ON DELETE CASCADE


def test_ensure_chunk_table_baut_bei_dimensionswechsel_neu():
    from hydrahive.db._mirror_chunks import ensure_chunk_table

    async def body(pool):
        async with pool.acquire() as c:
            await ensure_chunk_table(c, 4)
            return await c.fetchval(
                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid='event_embed_chunks'::regclass AND attname='embedding'")
    assert _run(body) == "vector(4)"
