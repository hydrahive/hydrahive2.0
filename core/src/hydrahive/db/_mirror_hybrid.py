"""Datamining-Hybrid-Suche: Wortrang (event_docs, G2) + Bedeutungsrang (events.embedding) → RRF (G3).

Spec docs/specs/datamining-gesamtindex.md §3.3 Punkt 3. Zusammengeführt wird je DOKUMENT (Schlüssel wie
``event_docs.doc_id``: ``r:<tool_use_id>`` für Werkzeug-Ergebnisse, sonst Ereignis-id), nicht je Sitzung: Die Wortsuche
liefert schon je Dokument ein Ereignis, die Bedeutungssuche liefert Stücke – über denselben Schlüssel werden die
Stücke eines Ergebnisses zu einem Eintrag (bester Rang zählt). So sind beide Listen vergleichbar und das Antwortformat
bleibt „Ereignisse mit snippet“. Je Sitzung wäre gröber (eine Sitzung = ein Treffer) und änderte das Format.

Rückfall auf reine Wortsuche (identisch zu heute) ohne Fehlermeldung: Schalter aus, kein Embed-Modell, Einbetten
scheitert oder dauert länger als EMBED_TIMEOUT_S, Bedeutungs-Abfrage scheitert oder findet nichts.
Die Sicht (_mirror_scope.where) gilt in BEIDEN Teilen.
"""
from __future__ import annotations

import asyncio
import logging
import os

from hydrahive.db._mirror_docs import DOC_KEY
from hydrahive.db._mirror_scope import where as scope_where

logger = logging.getLogger(__name__)

RRF_K = 60                      # wie catalog/search.py
EMBED_TIMEOUT_S = 2.0           # Zieldokument: Einbetten der Anfrage höchstens 2 s
SEM_STATEMENT_TIMEOUT = "1500ms"
ITERATIVE_SCAN = "SET LOCAL hnsw.iterative_scan = relaxed_order"   # wie _mirror_cards_search
CHUNK_FACTOR = 3                # Fenster-Zweig der Bedeutungssuche holt limit × 3 Fenster (vgl. semantic_sql)
HYBRID_DEFAULT = "0"            # Till 06.12.: erst beobachten (DATAMINING_HYBRID=1), dann Standard AN – Task e9527e75


def enabled() -> bool:
    """Schalter DATAMINING_HYBRID (0/false/off/aus → aus)."""
    v = os.environ.get("DATAMINING_HYBRID", HYBRID_DEFAULT).strip().lower()
    return v not in ("0", "false", "off", "no", "aus", "")


def candidates(limit: int) -> int:
    """Tiefe je Rangliste: mehr als limit, damit Treffer aus nur einer Liste mitspielen können."""
    return min(max(limit * 2, 20), 100)


def fuse(word: list[dict], semantic: list[dict], *, limit: int) -> list[dict]:
    """RRF: Summe 1/(RRF_K + Rang) je ``doc_key``. Gleichstand: Reihenfolge des ersten Auftretens (Wort vor Bedeutung).

    Wortzeile gewinnt Ausschnitt/Felder (Fundstelle des Worts). Neue Felder: ``match`` (["word"], ["semantic"] oder
    beide), ``word_rank`` (ts_rank), ``similarity``; ``rank`` ist der RRF-Wert."""
    score: dict[str, float] = {}
    rows: dict[str, dict] = {}
    order: list[str] = []
    for source, ranking, own in (("word", word, "rank"), ("semantic", semantic, "similarity")):
        pos = 0
        seen: set[str] = set()
        for r in ranking:
            key = r["doc_key"]
            if key in seen:            # weiteres Stück desselben Dokuments – zählt nicht erneut
                continue
            seen.add(key)
            pos += 1
            score[key] = score.get(key, 0.0) + 1.0 / (RRF_K + pos)
            if key not in rows:
                order.append(key)
                rows[key] = {**r, "match": []}
            row = rows[key]
            row["match"].append(source)
            row["word_rank" if source == "word" else "similarity"] = r.get(own)
    first = {k: i for i, k in enumerate(order)}
    ranked = sorted(order, key=lambda k: (-score[k], first[k]))[:limit]
    out = []
    for k in ranked:
        row = rows[k]
        row["rank"] = round(score[k], 6)
        out.append(row)
    return out


def semantic_sql(scope, *, event_type, agent_name, username, from_date, to_date, limit, dt,
                 chunks: bool = True) -> tuple[str, list]:
    """Bedeutungsrangliste je Ereignis. $1 = Anfrage-Vektor; Werte nur als Parameter.

    Mit ``chunks`` (Standard) zählt auch das Ende langer Ereignisse: ``event_embed_chunks`` (Fenster hinter den
    ersten 8000 Tokens, Task c7fb2a82) wird mit denselben Filtern und derselben Sicht abgefragt, je Ereignis gilt die
    kleinste Distanz (GROUP BY). Jeder Zweig hat sein eigenes ORDER BY … LIMIT, damit der HNSW-Index greift – ein
    ORDER BY erst nach dem GROUP BY liefe als Seq-Scan. Der Fenster-Zweig holt ``limit * CHUNK_FACTOR`` Fenster,
    weil mehrere Fenster desselben Ereignisses zusammenfallen."""
    where = []
    params: list = []
    i = 2
    for cond, val in (("e.event_type", event_type), ("e.agent_name", agent_name), ("e.username", username)):
        if val:
            where.append(f"{cond} = ${i}"); params.append(val); i += 1
    if from_date:
        where.append(f"e.created_at >= ${i}"); params.append(dt(from_date)); i += 1
    if to_date:
        where.append(f"e.created_at <= ${i}"); params.append(dt(to_date)); i += 1
    if scope is not None:
        conds, extra, i = scope_where(scope, i, alias="e")
        where.extend(conds); params.extend(extra)
    params.append(limit)
    lim = f"${i}"
    flt = "".join(f" AND {w}" for w in where)
    head = f"""SELECT e.id AS event_id, e.embedding <=> $1::text::vector AS dist
FROM events e WHERE e.embedding IS NOT NULL{flt}
ORDER BY e.embedding <=> $1::text::vector LIMIT {lim}"""
    if chunks:
        tail = f"""SELECT c.event_id, c.embedding <=> $1::text::vector AS dist
FROM event_embed_chunks c JOIN events e ON e.id = c.event_id WHERE c.embedding IS NOT NULL{flt}
ORDER BY c.embedding <=> $1::text::vector LIMIT {lim} * {CHUNK_FACTOR}"""
        hits = f"(\n{head}\n) UNION ALL (\n{tail}\n)"
    else:
        hits = f"{head}"
    sql = f"""
WITH hits AS (
{hits}
), best AS (
  SELECT event_id, min(dist) AS dist FROM hits GROUP BY event_id ORDER BY min(dist) LIMIT {lim}
)
SELECT e.id, e.session_id, e.username, e.agent_name, e.event_type, e.created_at, e.tool_name, e.is_error,
       left(coalesce(e.text, e.tool_output, ''), 300) AS snippet,
       round((1 - b.dist)::numeric, 3)::float8 AS similarity,
       {DOC_KEY.format(a='e')} AS doc_key
FROM best b JOIN events e ON e.id = b.event_id
ORDER BY b.dist, e.id"""
    return sql, params


async def query_vector(q: str) -> list[float] | None:
    """Anfrage einbetten – None bei fehlendem Modell, Fehler oder Zeitüberschreitung (dann Wortsuche)."""
    from hydrahive.llm._config import load_config
    from hydrahive.llm.embed import aembed
    model = load_config().get("embed_model", "")
    if not model:
        return None
    try:
        return await asyncio.wait_for(aembed(q, model, embed_type="query"), EMBED_TIMEOUT_S)
    except Exception as e:   # TimeoutError eingeschlossen
        logger.info("Hybrid: Einbetten der Anfrage nicht möglich (%s) – Wortsuche", type(e).__name__)
        return None


async def semantic_rows(conn, vec: list[float], sql: str, params: list) -> list[dict]:
    vec_str = "[" + ",".join(str(x) for x in vec) + "]"
    async with conn.transaction():
        # Bei enger Sicht filtert HNSW sonst nach ef_search Kandidaten weg (gemessen bei den Karten 40 von 93).
        await conn.execute(ITERATIVE_SCAN)
        await conn.execute(f"SET LOCAL statement_timeout = '{SEM_STATEMENT_TIMEOUT}'")
        return [dict(r) for r in await conn.fetch(sql, vec_str, *params)]


def strip(rows: list[dict]) -> list[dict]:
    """Interner Schlüssel raus – Antwort = Ereignis-Felder + snippet + rank (+ match/word_rank/similarity)."""
    return [{k: v for k, v in r.items() if k != "doc_key"} for r in rows]
