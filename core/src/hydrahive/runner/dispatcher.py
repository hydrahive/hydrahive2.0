from __future__ import annotations

import logging
import time
from dataclasses import asdict

from hydrahive.access.tool_filter import tool_denied
from hydrahive.credentials import redaction
from hydrahive.db import tools as tools_db
from hydrahive.mcp import tool_bridge as mcp_bridge
from hydrahive.plugins import tool_bridge as plugin_bridge
from hydrahive.runner._crash_log import record_crash
from hydrahive.runner._media import extract_media
from hydrahive.runner._module_view import module_view_media
from hydrahive.tools import REGISTRY, ToolContext, ToolResult
from hydrahive.vault import agent_gate as vault_gate

logger = logging.getLogger(__name__)


_ERROR_TYPE_PREFIXES = ("Tool-Crash: ", "MCP-Crash: ", "Plugin-Crash: ")


def _extract_error_type(error: str | None) -> str | None:
    """Heuristik: 'Tool-Crash: ValueError: ...' → 'ValueError'."""
    if not error:
        return None
    for prefix in _ERROR_TYPE_PREFIXES:
        if error.startswith(prefix):
            rest = error[len(prefix):]
            etype, _, _ = rest.partition(":")
            return etype.strip() or None
    return None


async def execute_tool(
    tool_use: dict,
    allowed_tools: list[str],
    ctx: ToolContext,
    parent_message_id: str,
    *,
    iteration: int | None = None,
) -> tuple[ToolResult, str, int]:
    """Execute a single tool_use block. Returns (result, db_call_id, duration_ms).

    Persists a `tool_calls` record. Catches all exceptions and turns them
    into ToolResult.fail — the LLM gets feedback instead of the runner crashing.
    """
    tool_name = tool_use.get("name", "")
    args = tool_use.get("input", {}) or {}
    tool_use_id = tool_use.get("id") or None

    # Always persist the call attempt — even if it fails validation.
    # Herkunft: gesetzt, wenn der Runner einen run_tool-Aufruf ausgepackt hat (Katalog, Spec S1)
    via = tool_use.get("via")
    record = tools_db.create(
        parent_message_id, tool_name, args,
        metadata={"via": via} if via else None,
        session_id=ctx.session_id, agent_id=ctx.agent_id, user_id=ctx.user_id,
        tool_use_id=tool_use_id, iteration=iteration,
    )
    start = time.monotonic()

    denied_cap = tool_denied(ctx.user_id, tool_name) if tool_name in allowed_tools else None
    if tool_name not in allowed_tools:
        result = ToolResult.fail(
            f"Tool '{tool_name}' für diesen Agent nicht erlaubt."
        )
    elif denied_cap:
        result = ToolResult.fail(
            f"Keine Freigabe für '{tool_name}' ({denied_cap}). "
            "Ein Admin kann sie unter Admin → Freigaben erteilen."
        )
    elif (vault_block := vault_gate.blocked(tool_name, ctx.user_id, channel=ctx.channel)) is not None:
        # Vault-Werkzeug bei gesperrtem Vault: Werkzeug läuft gar nicht (Ziel vault-agenten §1.2)
        result = vault_block
    elif tool_name.startswith(mcp_bridge.PREFIX):
        # MCP-Tool: an Bridge dispatchen, Result in unser Format wandeln
        try:
            mcp_res = await mcp_bridge.call(tool_name, args)
        except Exception as e:
            logger.exception("MCP-Tool '%s' crashte", tool_name)
            record_crash("mcp.crash", tool_name, e, ctx, tool_call_id=record.id)
            result = ToolResult.fail(f"MCP-Crash: {type(e).__name__}: {e}")
        else:
            if mcp_res is None:
                result = ToolResult.fail(f"MCP-Routing fehlgeschlagen für '{tool_name}'")
            else:
                output_text = mcp_res.content[0].get("text", "") if mcp_res.content else ""
                result = ToolResult(
                    success=mcp_res.success,
                    output=output_text or None,
                    error=mcp_res.error,
                )
    elif tool_name.startswith(plugin_bridge.PREFIX):
        plugin_res = await plugin_bridge.call(tool_name, args, ctx)
        result = plugin_res or ToolResult.fail(
            f"Plugin-Routing fehlgeschlagen für '{tool_name}'"
        )
    elif tool_name not in REGISTRY:
        result = ToolResult.fail(f"Tool '{tool_name}' weder lokal noch MCP gefunden")
    else:
        tool = REGISTRY[tool_name]
        try:
            result = await tool.execute(args, ctx)
        except Exception as e:
            logger.exception("Tool '%s' crashte", tool_name)
            record_crash("tool.crash", tool_name, e, ctx, tool_call_id=record.id)
            result = ToolResult.fail(f"Tool-Crash: {type(e).__name__}: {e}")

    # Engstelle: bekannte Secret-Werte aus dem Output schwärzen, BEVOR er in die
    # tool_calls-DB (asdict unten) und ins Transcript/Stream (Rückgabewert) geht.
    # Egal wie der Key in den Output kam — env-Dump, `echo $KEY`, `cat config`.
    # Plus per-Agent-Secrets (Postfach-Passwort aus tool_config), die secret_values()
    # nicht kennt — sonst leakt ein Buddy beim Lesen der eigenen config.json.
    # Plus die Credential-Werte des Session-Nutzers (echo eines eingesetzten Tokens).
    secrets = (redaction.secret_values() | redaction.agent_secret_values(ctx.agent_id)
               | redaction.user_secret_values(ctx.user_id))
    result = redaction.scrub_result(result, secrets)

    duration_ms = int((time.monotonic() - start) * 1000)
    tools_db.finish(
        record.id,
        result=asdict(result),
        status="success" if result.success else "error",
        duration_ms=duration_ms,
        error_type=None if result.success else _extract_error_type(result.error),
        error_message=None if result.success else result.error,
    )
    return result, record.id, duration_ms


#: Anteil am Anfang bei der Kürzung; der Rest vom Ende – dort stehen Fehlermeldung, stderr, Zusammenfassung.
HEAD_SHARE = 0.3


def _head_tail(content: str, max_chars: int) -> str:
    """Auf max_chars kürzen: 30 % Anfang + 70 % Ende, dazwischen ein Hinweis (Ziel review-dez-2026.md, Auftrag 3)."""
    head = int(max_chars * HEAD_SHARE)
    tail = max_chars - head
    cut = len(content) - max_chars
    return (content[:head] + f"\n\n[... {cut} Zeichen in der Mitte abgeschnitten — tool_result_max_chars={max_chars}]\n\n"
            + content[-tail:])


def to_tool_result_block(
    tool_use_id: str, result: ToolResult, ctx: ToolContext | None = None,
    tool_name: str | None = None, max_chars: int = 0,
    *, record_id: str | None = None,
) -> dict:
    """Build the Anthropic `tool_result` content block from a ToolResult.

    Hängt zusätzlich `media: [{kind, path}]` an wenn der Tool-Output
    Bild/Audio/Video-Pfade enthält, und `tool_name` damit das Frontend
    spezialisierte Cards (ShellExec, WebSearch, …) rendern kann.
    Beide Felder werden beim API-Call automatisch von `_ANTHROPIC_ALLOWED`
    weggefiltert (in context.py).

    `record_id` (Token-Audit #129): wenn gesetzt und der Output wurde
    abgeschnitten, wird der zugehörige tool_calls-Record markiert.
    """
    content = result.to_llm()
    if max_chars and len(content) > max_chars:
        # shell_exec kürzt je Strom (Marke `--- stderr ---` bleibt); was dann noch zu lang ist, wie bisher
        content = result.to_llm(max_chars)
        if len(content) > max_chars:
            content = _head_tail(content, max_chars)
        if record_id:
            try:
                tools_db.mark_truncated(record_id, max_chars)
            except Exception:
                logger.exception("mark_truncated fehlgeschlagen — Telemetrie verloren")
    block: dict = {
        "type": "tool_result",
        "tool_use_id": tool_use_id,
        "content": content,
        "is_error": not result.success,
    }
    if tool_name:
        block["tool_name"] = tool_name
    # URL-basierte Media-Results (image_url / audio_url / video_url) —
    # keine lokale Datei, URL direkt weiterreichen
    url_kind = {"image_url": "image", "audio_url": "audio", "video_url": "video"}.get(result.result_type)
    if result.result_type == "module_view":
        view = module_view_media(result)  # Modul-Ansicht im Chat (Spec module-view-sandbox §2.2)
        if view:
            block["media"] = view
    elif url_kind and result.output:
        block["media"] = [{"kind": url_kind, "url": str(result.output)}]
    else:
        workspace = ctx.workspace if ctx else None
        media = extract_media(result, workspace)
        if media:
            block["media"] = media
    return block
