"""Mirror — Such-Funktionen (Volltext + semantisch) und embed_status."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from hydrahive.db._mirror_scope import where as scope_where

logger = logging.getLogger(__name__)


def _dt(s: str) -> datetime:
    """Parst ISO-Datum/-Datetime zu timezone-aware datetime für asyncpg."""
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        dt = datetime.fromisoformat(s + "T00:00:00")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _pool():
    from hydrahive.db import mirror
    return mirror._pool


async def embed_status() -> dict:
    from hydrahive.db import mirror
    from hydrahive.llm._config import load_config
    pool = mirror._pool
    if not pool:
        return {"active": False, "sessions": 0, "total": 0, "embedded": 0, "pending": 0, "model": "", "backfill_running": False}
    try:
        async with pool.acquire() as conn:
            sessions_cnt: int = (await conn.fetchval("SELECT COUNT(*)::int FROM sessions")) or 0
            try:
                row = await conn.fetchrow("""
                    SELECT
                        COUNT(*)::int AS total,
                        COUNT(embedding)::int AS embedded,
                        COUNT(*) FILTER (
                            WHERE embedding IS NULL
                              AND coalesce(embedding_model, '') NOT LIKE 'skip:%'
                              AND (nullif(text,'') IS NOT NULL OR nullif(tool_output,'') IS NOT NULL OR nullif(tool_input::text,'') IS NOT NULL)
                        )::int AS pending
                    FROM events
                """)
                total, embedded, pending = row["total"], row["embedded"], row["pending"]
                try:
                    tails = (await conn.fetchval("SELECT count(*)::int FROM event_embed_chunks WHERE chunk_idx >= 0")) or 0
                except Exception:   # Tabelle noch nicht angelegt
                    tails = 0
            except Exception:
                # embedding-Spalte fehlt (noch kein Embed-Model konfiguriert)
                total = (await conn.fetchval("SELECT COUNT(*)::int FROM events")) or 0
                embedded, pending, tails = 0, 0, 0
        model = load_config().get("embed_model", "")
        return {
            "active": True,
            "sessions": sessions_cnt,
            "total": total,
            "embedded": embedded,
            "pending": pending,
            "tail_windows": tails,
            "model": model,
            "backfill_running": mirror._backfill_running,
        }
    except Exception as e:
        logger.warning("embed_status fehlgeschlagen: %s", e)
        return {"active": False, "sessions": 0, "total": 0, "embedded": 0, "pending": 0, "model": "", "backfill_running": False}


async def search_events(
    q: str,
    *,
    event_type: str | None = None,
    agent_name: str | None = None,
    username: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    semantic: bool = False,
    limit: int = 20,
    scope: Any = None,
    hybrid: bool = False,
) -> list[dict[str, Any]]:
    """``scope`` (db._mirror_scope.Scope): Sicht eines Agenten. Ohne scope wie bisher (Oberfläche,
    Zahnfee) – Agenten-Werkzeuge MÜSSEN einen scope übergeben (tools/datamining.py).
    ``hybrid``: Wort + Bedeutung per RRF (G3, _mirror_hybrid); fällt still auf die Wortsuche zurück."""
    pool = _pool()
    if not pool:
        return []
    try:
        async with pool.acquire() as conn:
            if semantic:
                return await _semantic_search(conn, q, event_type, agent_name, username, from_date, to_date, limit,
                                              scope)
            if hybrid and (q or "").strip():
                rows = await _hybrid_search(conn, q, event_type, agent_name, username, from_date, to_date, limit,
                                            scope)
                if rows is not None:
                    return rows
            return await _text_search(conn, q, event_type, agent_name, username, from_date, to_date, limit, scope)
    except Exception as e:
        logger.warning("search_events fehlgeschlagen: %s", e)
        raise


async def _hybrid_search(conn, q, event_type, agent_name, username, from_date, to_date, limit, scope):
    """None = Rückfall auf die reine Wortsuche (Schalter aus, kein Modell, Einbetten gescheitert/zu langsam)."""
    from hydrahive.db import _mirror_hybrid as hy
    from hydrahive.db._mirror_textsearch import build
    if not hy.enabled():
        return None
    vec = await hy.query_vector(q)
    if vec is None:
        return None
    n = hy.candidates(limit)
    filters = dict(event_type=event_type, agent_name=agent_name, username=username, from_date=from_date,
                   to_date=to_date, limit=n)
    sql, params = build(q, **filters, scope=scope, dt=_dt, doc_key=True)
    word = [dict(r) for r in await conn.fetch(sql, *params)]
    try:
        sem = await hy.semantic_rows(conn, vec, *hy.semantic_sql(scope, **filters, dt=_dt))
    except Exception as e:
        logger.info("Hybrid: Bedeutungsteil fehlgeschlagen (%s) – nur Wortrang", type(e).__name__)
        sem = []
    return hy.strip(hy.fuse(word, sem, limit=limit) if sem else word[:limit])


async def _text_search(conn, q, event_type, agent_name, username, from_date, to_date, limit, scope=None):
    """Mit Suchwort: Gesamtindex (db/_mirror_textsearch.py, G2). Leere Anfrage: neueste Ereignisse wie bisher
    (Zahnfee holt so die Ereignisse eines Zeitraums)."""
    from hydrahive.db._mirror_textsearch import build
    built = build(q, event_type=event_type, agent_name=agent_name, username=username, from_date=from_date,
                  to_date=to_date, limit=limit, scope=scope, dt=_dt)
    if built is not None:
        sql, params = built
        return [dict(r) for r in await conn.fetch(sql, *params)]
    where = ["TRUE"]
    params: list = []
    idx = 1

    if event_type:
        where.append(f"event_type = ${idx}"); params.append(event_type); idx += 1
    if agent_name:
        where.append(f"agent_name = ${idx}"); params.append(agent_name); idx += 1
    if username:
        where.append(f"username = ${idx}"); params.append(username); idx += 1
    if from_date:
        where.append(f"created_at >= ${idx}"); params.append(_dt(from_date)); idx += 1
    if to_date:
        where.append(f"created_at <= ${idx}"); params.append(_dt(to_date)); idx += 1
    if scope is not None:
        conds, extra, idx = scope_where(scope, idx)
        where.extend(conds); params.extend(extra)
    params.append(limit)

    rows = await conn.fetch(f"""
        SELECT id, session_id, username, agent_name, event_type, created_at,
               tool_name, is_error,
               left(coalesce(text, tool_output, tool_input::text, ''), 300) AS snippet
        FROM events
        WHERE {' AND '.join(where)}
        ORDER BY created_at DESC
        LIMIT ${idx}
    """, *params)
    return [dict(r) for r in rows]


async def _semantic_search(conn, q, event_type, agent_name, username, from_date, to_date, limit, scope=None):
    from hydrahive.db import _mirror_hybrid as hy
    from hydrahive.llm._config import load_config
    from hydrahive.llm.embed import aembed

    model = load_config().get("embed_model", "")
    if not model:
        raise ValueError("Kein Embedding-Modell konfiguriert")
    vec = await aembed(q, model, embed_type="query")
    if vec is None:
        raise ValueError("Embedding fehlgeschlagen")

    # Ereignisse + Fenster für das Ende langer Ereignisse (event_embed_chunks); gleiche Sicht in beiden Zweigen.
    flt = dict(event_type=event_type, agent_name=agent_name, username=username, from_date=from_date,
               to_date=to_date, limit=limit)
    try:
        rows = await _semantic_rows(conn, vec, scope, flt, chunks=True)
    except Exception as e:
        if "event_embed_chunks" not in str(e):
            raise
        logger.warning("Semantische Suche ohne Fenster-Tabelle (noch nicht angelegt): %s", e)
        rows = await _semantic_rows(conn, vec, scope, flt, chunks=False)
    return hy.strip(rows)


async def _semantic_rows(conn, vec, scope, flt, *, chunks: bool) -> list[dict]:
    from hydrahive.db import _mirror_hybrid as hy
    sql, params = hy.semantic_sql(scope, **flt, dt=_dt, chunks=chunks)
    vec_str = "[" + ",".join(str(x) for x in vec) + "]"
    async with conn.transaction():
        await conn.execute(hy.ITERATIVE_SCAN)       # enge Sicht: HNSW sonst nach ef_search Kandidaten leer
        return [dict(r) for r in await conn.fetch(sql, vec_str, *params)]
