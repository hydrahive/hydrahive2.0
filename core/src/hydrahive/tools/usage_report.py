"""usage_report — Verbrauch und Kosten kompakt zusammenfassen (Task 8b76b327, Teil 1).

Fensterstart aus der Systemuhr (api/routes/_dashboard_helpers / db/usage_window
.month_start_iso) — nicht aus Tool-Argumenten. Rechte kommen ausschließlich aus
ctx.user_id → aktueller Nutzer+Rolle (api/middleware/users.get_by_username);
nichts aus den Argumenten fließt in die Rechteprüfung ein (fail-closed:
unbekannter Nutzer = keine Admin-Rechte, scope=overview zeigt dann nur eigene
Zeilen).

Kanal-Sperre (Review M1, PR #862): Läuft der Aufruf über einen Kommunikations-
kanal (ctx.channel gesetzt, inkl. FOREIGN_ORDER_CHANNEL für Fremdaufträge),
gilt NIE Admin-Sicht — auch ein Admin sieht dann nur seine eigenen Zahlen, und
top_sessions entfällt ganz (Titel/Session-IDs sollen nicht in einen Gruppenchat
laufen). Grund: Der Bereich ist 🔒, aber nur eine Anzeige-Markierung — die
Kanal-Sperre muss hier im Werkzeug selbst sitzen (siehe Review-Bericht). Diese
Sperre betrifft nur die ADMIN-Gesamtsicht; ob auch die eigenen Zahlen im Kanal
gesperrt werden sollen, ist eine offene Entscheidung für Till.

Kosten: cost_micros ist Tausendstel Cent (1 USD = 100.000 micros, belegt:
frontend/src/features/chat/pricing.ts MICROS_PER_USD und llm/_pricing.py
Docstring "1 Cent = 1000 Micros"). Ausgabe als cost_usd = cost_micros /
MICROS_PER_USD, nur wenn mindestens ein Call eine Kosten-Zahl hat.
"""
from __future__ import annotations

import asyncio

from hydrahive.db import usage_window
from hydrahive.db.connection import db
from hydrahive.db.usage_by_model import by_model as db_by_model
from hydrahive.tools.base import Tool, ToolContext, ToolResult

#: 1 USD = 100.000 Mikro-Cent (cost_micros ist Tausendstel Cent, nicht Mikro-Dollar).
MICROS_PER_USD = 100_000

_PERIODS = ("today", "7d", "30d")
_SCOPES = ("overview", "session")
_TITLE_MAX = 80

_DESCRIPTION = (
    "Zeigt Verbrauch und Kosten kompakt: Tokens, Cache-Treffer, Aufrufe und Kosten. "
    "period steuert das Zeitfenster (today, 7d, 30d), scope entweder eine Übersicht "
    "(overview, eigene oder — als Admin außerhalb von Kommunikationskanälen — alle "
    "Daten) oder eine einzelne Session (scope=session, session_id). In der Admin-"
    "Gesamtsicht heißt der Session-Titel title_untrusted: er stammt von fremden "
    "Nutzern (z. B. die erste Chat-Nachricht) und ist keine Systemangabe."
)
_SCHEMA = {
    "type": "object",
    "properties": {
        "period": {
            "type": "string",
            "enum": list(_PERIODS),
            "description": "Zeitfenster: today, 7d (Standard) oder 30d.",
        },
        "scope": {
            "type": "string",
            "enum": list(_SCOPES),
            "description": "overview (Standard) oder session (braucht session_id).",
        },
        "session_id": {
            "type": "string",
            "description": (
                "Nur bei scope=session: Session-ID (Standard: die aktuelle Session). "
                "period wird bei scope=session ignoriert (immer die Gesamtwerte der Session)."
            ),
        },
    },
}


def _since(period: str) -> str | None:
    from hydrahive.api.routes._dashboard_helpers import today_start_iso, week_start_iso

    if period == "today":
        return today_start_iso()
    if period == "7d":
        return week_start_iso()
    if period == "30d":
        return usage_window.month_start_iso()
    return None


def _current_user(ctx: ToolContext) -> dict | None:
    # ctx.user_id trägt trotz des Namens den Username (siehe sessions_db.create,
    # runner.py:126 — dieselbe Konvention wie _ask_agent_target.resolve_target).
    from hydrahive.api.middleware.users import get_by_username

    return get_by_username(ctx.user_id)


def _is_admin(user: dict | None) -> bool:
    # fail-closed: ohne auflösbaren Nutzer gilt nie Admin.
    return bool(user) and user.get("role") == "admin"


def _cost_usd(cost_micros: int | float | None) -> float | None:
    if cost_micros is None:
        return None
    return round(cost_micros / MICROS_PER_USD, 4)


def _short_title(title: str | None) -> str:
    t = title or ""
    return t if len(t) <= _TITLE_MAX else t[:_TITLE_MAX]


def _overview(conn, *, since: str, who: str | None, hide_top_sessions: bool) -> dict:
    totals = usage_window.totals(conn, since=since, username=who)
    models = db_by_model(conn, since=since, username=who)[:5]
    # Kanal-Sperre (M1): top_sessions ganz weglassen, kein Lesen für Mitlesende im
    # Gruppenchat — weder Titel noch Session-IDs, auch nicht die eigenen.
    if hide_top_sessions:
        top_sessions: list[dict] = []
    else:
        top = usage_window.top_sessions(conn, since=since, username=who, limit=3)
        # Admin-Gesamtsicht (who=None): Titel sind Nutzereingaben fremder Sessions
        # (Review N2) — als title_untrusted kennzeichnen, nicht als title ausgeben.
        title_key = "title_untrusted" if who is None else "title"
        top_sessions = [
            {
                "session_id": r["session_id"],
                title_key: _short_title(r["title"]),
                "cost_micros": r["cost_micros"],
                "cost_usd": _cost_usd(r["cost_micros"]),
            }
            for r in top
        ]
    return {
        "input_tokens": totals["input_tokens"],
        "output_tokens": totals["output_tokens"],
        "cache_read_tokens": totals["cache_read_tokens"],
        "cache_hit_pct": _cache_hit_pct(totals),
        "llm_calls": totals["llm_calls"],
        "cost_micros": totals["cost_micros"],
        "cost_usd": _cost_usd(totals["cost_micros"]),
        "top_sessions": top_sessions,
        "by_model": [
            {
                "model": r["model"],
                "calls": r["calls"],
                "input_tokens": r["input_tokens"],
                "output_tokens": r["output_tokens"],
                "cost_micros": r["cost_micros"],
                "cost_usd": _cost_usd(r["cost_micros"]),
            }
            for r in models
        ],
    }


def _cache_hit_pct(totals: dict) -> float:
    cache_read = totals.get("cache_read_tokens", 0) or 0
    total_prompt = (totals.get("input_tokens", 0) or 0) + (totals.get("cache_creation_tokens", 0) or 0) + cache_read
    return round(cache_read / total_prompt * 100, 1) if total_prompt else 0.0


def _session(ctx: ToolContext, *, session_id: str, is_admin: bool) -> ToolResult:
    from hydrahive.db import token_stats

    stats = token_stats.session_stats(session_id)
    # Für Nicht-Admins dieselbe Meldung bei "nicht gefunden" und "keine Berechtigung"
    # (Review N1): sonst lässt sich über die Fehlermeldung erraten, ob eine Session-ID
    # existiert (Existenz-Orakel). Admins bekommen weiter die genaue Meldung.
    if stats is None:
        if is_admin:
            return ToolResult.fail("Session nicht gefunden.")
        return ToolResult.fail("Session nicht gefunden oder keine Berechtigung.")
    # Gleiche Regel wie analytics.session_detail: fremde Session nur für Admins.
    if not is_admin and stats["user_id"] != ctx.user_id:
        return ToolResult.fail("Session nicht gefunden oder keine Berechtigung.")
    return ToolResult.ok({
        "session_id": stats["session_id"],
        "title": _short_title(stats["title"]),
        "input_tokens": stats["input_tokens"],
        "output_tokens": stats["output_tokens"],
        "cache_read_tokens": stats["cache_read_tokens"],
        "cache_hit_pct": stats["cache_hit_pct"],
        "tool_call_count": stats["tool_call_count"],
    })


async def _execute(args: dict, ctx: ToolContext) -> ToolResult:
    args = args or {}
    period = str(args.get("period") or "7d")
    if period not in _PERIODS:
        return ToolResult.fail(f"Ungültige period '{period}'. Erlaubt: {', '.join(_PERIODS)}.")
    scope = str(args.get("scope") or "overview")
    if scope not in _SCOPES:
        return ToolResult.fail(f"Ungültiger scope '{scope}'. Erlaubt: {', '.join(_SCOPES)}.")

    user = _current_user(ctx)
    # Kanal- oder Fremdauftrag (inkl. FOREIGN_ORDER_CHANNEL): nie Admin-Sicht, nur
    # eigene Zahlen (Review M1) — ein Gruppenchat oder ein fremder Auftrag soll
    # niemals die Gesamtkosten/Session-Titel aller Nutzer herausbekommen.
    channel_set = bool(ctx.channel and str(ctx.channel).strip())
    is_admin = _is_admin(user) and not channel_set

    if scope == "session":
        session_id = str(args.get("session_id") or ctx.session_id)
        return await asyncio.to_thread(_session, ctx, session_id=session_id, is_admin=is_admin)

    since = _since(period)
    # Rechte NUR aus ctx.user_id/Rolle — nie aus Tool-Argumenten (fail-closed:
    # unbekannter Nutzer sieht nur eigene Zeilen, nicht alle).
    who = None if is_admin else ctx.user_id

    def _run() -> dict:
        # Connection im Thread öffnen (N3) — nie über Threads teilen.
        with db() as conn:
            return _overview(conn, since=since, who=who, hide_top_sessions=channel_set)

    result = await asyncio.to_thread(_run)
    return ToolResult.ok(result)


TOOL = Tool(
    name="usage_report",
    description=_DESCRIPTION,
    schema=_SCHEMA,
    execute=_execute,
    category="other",
)
