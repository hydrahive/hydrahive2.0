"""Nachtrag: Embedding-Fenster für BESTEHENDE lange Ereignisse (Task c7fb2a82).

Nur Ereignisse, deren Text > 8000 Tokens hat, bekommen Fenster. Vorfilter in SQL: > 8000 Bytes (ein Token deckt
mindestens ein Byte) und noch ohne Erledigt-Markierung (``event_embed_chunks.chunk_idx = -1``); die genaue
Token-Zählung (``split_tail``) läuft danach in Python. Ereignisse mit ≤ 8000 Tokens bekommen nur die Markierung
(keine API-Kosten). Idempotent: zweiter Lauf = 0. Schreibt nur NEUE Zeilen in event_embed_chunks – ``events``
bleibt unangetastet.
"""
from __future__ import annotations

import logging

from hydrahive.db._embed_clip import split_tail
from hydrahive.db._mirror_chunks import DONE_IDX, TABLE, embed_tail, store_tails

logger = logging.getLogger(__name__)

PAGE = 50
_CONTENT = "coalesce(nullif(e.text,''), nullif(e.tool_output,''), nullif(e.tool_input::text,''))"
_WHERE = f"""
  coalesce(e.embedding_model,'') NOT LIKE 'skip:%'
  AND octet_length({_CONTENT}) > $1
  AND NOT EXISTS (SELECT 1 FROM {TABLE} c WHERE c.event_id = e.id AND c.chunk_idx = {DONE_IDX})
"""
_PAGE_SQL = f"""
SELECT e.id, e.tool_name, {_CONTENT} AS content FROM events e
WHERE {_WHERE} AND e.id > $2 ORDER BY e.id LIMIT $3
"""
_COUNT_SQL = f"SELECT count(*) FROM events e WHERE {_WHERE}"


def _text(r) -> str:
    return f"{r['tool_name']}: {r['content']}" if r["tool_name"] else r["content"]


async def estimate(pool, *, max_tokens: int | None = None, sample: int = 200) -> dict:
    """Zählung ohne Schreiben/Einbetten: Kandidaten (Bytes-Vorfilter) und Fenster einer Stichprobe hochgerechnet."""
    from hydrahive.db import _embed_clip as ec
    limit = max_tokens or ec.MAX_TOKENS
    async with pool.acquire() as conn:
        n = await conn.fetchval(_COUNT_SQL, limit, timeout=600)
        rows = await conn.fetch(_PAGE_SQL, limit, "", sample, timeout=600)
    long_ = [w for r in rows if (w := split_tail(_text(r), limit))]
    return {"candidates": n, "sample": len(rows), "sample_long": len(long_),
            "sample_windows": sum(len(w) for w in long_)}


async def backfill_tails(pool, model: str | None = None, *, max_events: int | None = None) -> dict:
    """Fenster für alle langen Bestands-Ereignisse nachtragen. Rückgabe: Zähler."""
    stats = {"checked": 0, "marked_only": 0, "with_windows": 0, "windows": 0, "incomplete": 0}
    if pool is None:
        return stats
    if model is None:
        from hydrahive.llm._config import load_config
        model = load_config().get("embed_model", "")
    if not model:
        return stats
    from hydrahive.db._embed_clip import MAX_TOKENS
    after = ""
    while max_events is None or stats["checked"] < max_events:
        async with pool.acquire() as conn:
            rows = await conn.fetch(_PAGE_SQL, MAX_TOKENS, after, PAGE, timeout=600)
        if not rows:
            break
        after = rows[-1]["id"]
        for r in rows:
            stats["checked"] += 1
            windows = split_tail(_text(r))
            if not windows:
                await store_tails(pool, r["id"], [], model)           # nur Markierung
                stats["marked_only"] += 1
                continue
            n = await embed_tail(pool, r["id"], windows, model)
            stats["windows"] += n
            stats["with_windows" if n == len(windows) else "incomplete"] += 1
    logger.info("Fenster-Nachtrag: %s", stats)
    return stats
