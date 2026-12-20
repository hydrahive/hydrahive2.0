"""Embedding-Fenster für das Ende langer Ereignisse (Task c7fb2a82).

``events.embedding`` deckt nur die ersten 8000 Tokens ab (db/_embed_clip). Alles dahinter liegt als überlappende
Fenster (``_embed_clip.split_tail``) in ``event_embed_chunks`` – NUR Vektoren, kein Text: die Ereignisse selbst
bleiben unverändert (Session-Ansicht, Volltext, Export, Graph, Rechunk lesen weiter genau eine Zeile je Ereignis).
Abgeleitete Daten: bei Dimensionswechsel wird die Tabelle neu angelegt, beim Löschen des Ereignisses fällt sie
per ON DELETE CASCADE mit, der Nachtrag (``_mirror_tail_backfill``) füllt sie wieder.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

TABLE = "event_embed_chunks"
_PER_CALL = 16          # Fenster je Embedding-Aufruf (je ~2000 Tokens)
DONE_IDX = -1           # Zeile ohne Vektor: „Ereignis geprüft, alle Fenster gespeichert“ (auch wenn es keine gibt)


async def ensure_chunk_table(conn, dim: int) -> None:
    """Tabelle + Vektor-Index anlegen bzw. bei anderer Dimension neu aufbauen (``dim`` aus dem Embed-Modell)."""
    row = await conn.fetchrow(
        "SELECT format_type(atttypid, atttypmod) AS coltype FROM pg_attribute "
        f"WHERE attrelid = to_regclass('{TABLE}') AND attname = 'embedding' AND attnum > 0")
    if row and row["coltype"] != f"vector({dim})":
        logger.info("Embedding-Dimension geändert – %s neu anlegen (abgeleitete Daten)", TABLE)
        await conn.execute(f"DROP TABLE {TABLE}")
    await conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {TABLE} (
          event_id   TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
          chunk_idx  INTEGER NOT NULL,
          embedding  vector({int(dim)}),            -- NULL nur bei der Erledigt-Markierung (chunk_idx = -1)
          model      TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          PRIMARY KEY (event_id, chunk_idx)
        )""")
    try:
        await conn.execute(f"CREATE INDEX IF NOT EXISTS {TABLE}_hnsw ON {TABLE} "
                           "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)")
    except Exception as e:  # noqa: BLE001 — wie events: ohne HNSW läuft die Suche per Seq-Scan
        logger.warning("Kein HNSW-Index auf %s: %s", TABLE, e)


def full_text(e: dict) -> str | None:
    """Ungekürzter Embedding-Text eines Ereignisses (Kopf = clip davon, Fenster = split_tail davon)."""
    import json as _json
    ti = e.get("tool_input")
    base = e.get("text") or e.get("tool_output") or (_json.dumps(ti, ensure_ascii=False) if ti else None)
    if not base:
        return None
    name = e.get("tool_name", "")
    return f"{name}: {base}" if name else base


async def store_tails(pool, event_id: str, vecs: list, model: str) -> int:
    """Fenster-Vektoren schreiben (idempotent). Sind ALLE da, folgt die Erledigt-Markierung (chunk_idx = -1);
    fehlt eines, holt der Nachtrag das Ereignis später erneut. Rückgabe: Zahl gespeicherter Fenster."""
    if pool is None:
        return 0
    rows = [(event_id, i, "[" + ",".join(str(x) for x in v) + "]", model) for i, v in enumerate(vecs) if v is not None]
    try:
        async with pool.acquire() as conn:
            if rows:
                await conn.executemany(
                    f"INSERT INTO {TABLE} (event_id, chunk_idx, embedding, model) VALUES ($1,$2,$3::text::vector,$4) "
                    "ON CONFLICT (event_id, chunk_idx) DO NOTHING", rows)
            if len(rows) == len(vecs):
                await conn.execute(
                    f"INSERT INTO {TABLE} (event_id, chunk_idx, embedding, model) VALUES ($1,{DONE_IDX},NULL,$2) "
                    "ON CONFLICT (event_id, chunk_idx) DO NOTHING", event_id, model)
    except Exception as e:  # noqa: BLE001 — Ereignis weg (FK) oder Tabelle fehlt: nie Grund für Abbruch
        logger.warning("Embedding-Fenster nicht gespeichert (%s): %s", event_id, e)
        return 0
    return len(rows)


async def embed_tail(pool, event_id: str, windows: list[str], model: str) -> int:
    """Fenster eines Ereignisses einbetten und speichern. Schlägt ein Aufruf fehl, fehlt das Fenster (None)
    – der Nachtrag holt es später nach, weil nur vollständige Ereignisse als erledigt gelten."""
    if not windows or pool is None:
        return 0
    from hydrahive.llm.embed import aembed_batch
    vecs: list = []
    for i in range(0, len(windows), _PER_CALL):
        vecs.extend(await aembed_batch(windows[i:i + _PER_CALL], model))
    if any(v is None for v in vecs):
        logger.warning("Fenster-Embedding unvollständig für Ereignis %s (%d von %d)", event_id,
                       sum(v is not None for v in vecs), len(vecs))
    return await store_tails(pool, event_id, vecs, model)
