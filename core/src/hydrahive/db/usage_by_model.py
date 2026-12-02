"""Pro-Modell-Aufschlüsselung der Nutzung (Task 8b76b327, Teil 1).

Fasst die zwei admin/user-Varianten aus api/routes/analytics.py (overview)
zu einer parametrisierten Abfrage zusammen. ``username=None`` = alle
Zeilen (Admin); sonst nur ``lc.user_id = ?`` (eigene Zeilen).
"""
from __future__ import annotations


def by_model(conn, *, since: str, username: str | None) -> list[dict]:
    """Aufschlüsselung pro Modell seit ``since`` (nach created_at).

    Liefert je Modell: calls, input_tokens, output_tokens,
    cache_read_tokens, cost_micros, tok_per_s, avg_ms.
    tok_per_s/avg_ms nur über Calls mit total_ms > 0 UND completion_tokens > 0
    gemittelt (NULL wenn ein Modell keine auswertbaren Calls hat) — Calls
    ohne Timing/Output verzerren sonst den Wert.
    """
    if username is None:
        where = "lc.created_at >= ?"
        params: tuple = (since,)
    else:
        where = "lc.created_at >= ? AND lc.user_id = ?"
        params = (since, username)

    rows = conn.execute(
        f"""SELECT lc.model,
                   COUNT(*) AS calls,
                   SUM(lc.prompt_tokens) AS input_tokens,
                   SUM(lc.completion_tokens) AS output_tokens,
                   SUM(lc.cache_read_tokens) AS cache_read_tokens,
                   SUM(lc.cost_micros) AS cost_micros,
                   AVG(CASE WHEN lc.total_ms > 0 AND lc.completion_tokens > 0
                            THEN lc.completion_tokens * 1000.0 / lc.total_ms END) AS tok_per_s,
                   AVG(CASE WHEN lc.total_ms > 0 AND lc.completion_tokens > 0
                            THEN lc.total_ms END) AS avg_ms
            FROM llm_calls lc
            WHERE {where}
            GROUP BY lc.model
            ORDER BY cost_micros DESC""",
        params,
    ).fetchall()
    return [dict(r) for r in rows]
