"""context7_search / context7_docs — aktuelle Bibliotheks-Doku von Context7 (context7.com).

Externer Dienst: Die Anfrage (library_name/library_id + query) geht an context7.com —
nie Geheimnisse oder interne/vertrauliche Daten in query packen. Mit Credential
'context7_api' (Bearer, siehe /credentials) läuft die Anfrage authentifiziert,
sonst anonym mit strengerem Rate-Limit (wird im Ergebnis klar benannt).
"""
from __future__ import annotations

import re

from hydrahive.tools import _context7_client as client
from hydrahive.tools.base import Tool, ToolContext, ToolResult

_QUERY_MAX = 500
_NAME_MAX = 100
_LIBRARY_ID_RE = re.compile(r"^/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+){1,2}$")

_SEARCH_MAX_RESULTS = 10
_DOCS_DEFAULT_CHARS = 12_000
_DOCS_MAX_CHARS = 40_000

_SEARCH_DESCRIPTION = (
    "Sucht in Context7 (externer Dienst, context7.com) nach einer Bibliothek und liefert "
    "ihre library_id für context7_docs. Keine Geheimnisse oder internen Daten in query "
    "schreiben — die Anfrage geht ans Internet. Mit Credential 'context7_api' authentifiziert, "
    "sonst anonym (strengeres Rate-Limit, wird im Ergebnis vermerkt)."
)
_SEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "library_name": {"type": "string", "description": f"Name der Bibliothek, z. B. 'three.js' (max. {_NAME_MAX} Zeichen)."},
        "query": {"type": "string", "description": f"Worum es geht, z. B. eine Funktion oder Frage (max. {_QUERY_MAX} Zeichen)."},
    },
    "required": ["library_name", "query"],
}

_DOCS_DESCRIPTION = (
    "Holt aktuelle Doku-Abschnitte zu einer Bibliothek von Context7 (externer Dienst, "
    "context7.com) — library_id kommt von context7_search (Format /org/repo oder "
    "/org/repo/version). Keine Geheimnisse oder internen Daten in query schreiben. "
    "Mit Credential 'context7_api' authentifiziert, sonst anonym (strengeres Rate-Limit)."
)
_DOCS_SCHEMA = {
    "type": "object",
    "properties": {
        "library_id": {"type": "string", "description": "z. B. '/mrdoob/three.js' oder '/mrdoob/three.js/r169'."},
        "query": {"type": "string", "description": f"Worum es geht (max. {_QUERY_MAX} Zeichen)."},
        "max_chars": {"type": "integer", "description": f"Höchstzahl Zeichen (Standard {_DOCS_DEFAULT_CHARS}, höchstens {_DOCS_MAX_CHARS})."},
    },
    "required": ["library_id", "query"],
}


def _clip(text: str, max_len: int) -> str:
    return (text or "").strip()[:max_len]


async def _search_execute(args: dict, ctx: ToolContext) -> ToolResult:
    library_name = _clip(args.get("library_name") or "", _NAME_MAX)
    query = _clip(args.get("query") or "", _QUERY_MAX)
    if not library_name:
        return ToolResult.fail("library_name fehlt")
    if not query:
        return ToolResult.fail("query fehlt")

    headers, anonymous = client.auth_header(ctx.user_id)
    try:
        data = await client.get_json(
            "/libs/search", {"libraryName": library_name, "query": query}, headers)
    except client.Context7Error as e:
        return ToolResult.fail(str(e))

    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        return ToolResult.fail("Context7-Antwort ohne results")

    out = [{
        "id": r.get("id"),
        "title": r.get("title"),
        "versions": r.get("versions"),
        "trustScore": r.get("trustScore"),
        "benchmarkScore": r.get("benchmarkScore"),
        "lastUpdateDate": r.get("lastUpdateDate"),
    } for r in results[:_SEARCH_MAX_RESULTS] if isinstance(r, dict)]

    meta: dict = {"anonymous": anonymous}
    if anonymous:
        meta["hinweis"] = "ohne Schlüssel (anonym, strengeres Limit)"
    return ToolResult.ok({"results": out}, **meta)


async def _docs_execute(args: dict, ctx: ToolContext) -> ToolResult:
    library_id = (args.get("library_id") or "").strip()
    query = _clip(args.get("query") or "", _QUERY_MAX)
    if not _LIBRARY_ID_RE.match(library_id):
        return ToolResult.fail(
            "library_id ungültig — Format /org/repo oder /org/repo/version erwartet "
            "(von context7_search übernehmen)")
    if not query:
        return ToolResult.fail("query fehlt")
    try:
        max_chars = int(args.get("max_chars") or _DOCS_DEFAULT_CHARS)
    except (TypeError, ValueError):
        max_chars = _DOCS_DEFAULT_CHARS
    max_chars = max(1, min(max_chars, _DOCS_MAX_CHARS))

    headers, anonymous = client.auth_header(ctx.user_id)
    try:
        text = await client.get_text(
            "/context", {"libraryId": library_id, "query": query, "type": "txt"}, headers)
    except client.Context7Error as e:
        return ToolResult.fail(str(e))

    truncated = len(text) > max_chars
    body = text[:max_chars]
    if truncated:
        body += f"\n\n[… abgeschnitten bei {max_chars} Zeichen — max_chars erhöhen oder query präzisieren …]"

    meta: dict = {"truncated": truncated, "anonymous": anonymous}
    if anonymous:
        meta["hinweis"] = "ohne Schlüssel (anonym, strengeres Limit)"
    return ToolResult.ok(body, **meta)


TOOL_SEARCH = Tool(
    name="context7_search",
    description=_SEARCH_DESCRIPTION,
    schema=_SEARCH_SCHEMA,
    execute=_search_execute,
    category="web",
)

TOOL_DOCS = Tool(
    name="context7_docs",
    description=_DOCS_DESCRIPTION,
    schema=_DOCS_SCHEMA,
    execute=_docs_execute,
    category="web",
)
