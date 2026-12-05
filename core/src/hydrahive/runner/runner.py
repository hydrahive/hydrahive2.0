from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import replace as dc_replace
from typing import AsyncIterator

from hydrahive.agents import config as agent_config
from hydrahive.agents._defaults import DEFAULT_MAX_ITERATIONS
from hydrahive.agentlink.runtime_profiles import handoff_channel, session_budget
from hydrahive.runner._run_settings import chain_with_override, run_settings
from hydrahive.runner._run_workspace import (
    effective_tool_config, project_layout_hint, resolve_run_context, skill_project_id,
)
from hydrahive.compaction import compact_session, should_compact
from hydrahive.compaction.tokens import context_window_for
from hydrahive.db import errors_log
from hydrahive.db import llm_calls as llm_calls_db
from hydrahive.db import messages as messages_db
from hydrahive.db import sessions as sessions_db
from hydrahive.llm._pricing import cost_micros, provider_from_model
from hydrahive.mcp import tool_bridge as mcp_bridge
from hydrahive.plugins import tool_bridge as plugin_bridge
from hydrahive.runner._buddy_mode import with_buddy_mode
from hydrahive.runner._autonomy_rule import with_autonomy_rule
from hydrahive.runner._language_rule import language_for, with_language_rule
from hydrahive.runner._emote_hint import with_emote_hint
from hydrahive.runner._project_tool_scope import scope_tools
from hydrahive.agents.effective_tools import effective_tool_names
from hydrahive.runner._message_time import with_time_meta
from hydrahive.runner._run_origin import OTHER, RunOrigin
from hydrahive.runner._runner_cancel import persist_on_cancel
from hydrahive.runner._runner_helpers import close_open_tool_uses, refusal_error
from hydrahive.runner._runner_lessons import recall_lessons, start_lessons
from hydrahive.runner import _catalog_mode as catalog_mode
from hydrahive.runner import _turn_context
from hydrahive.catalog.auto_pin import auto_pinned
from hydrahive.runner._assigned_tools import assigned_for_run, assigned_skills_for_run
from hydrahive.runner._runner_iter import (
    IterationResult,
    prepare_history,
    stream_llm_call,
)
from hydrahive.runner.system_prompt import compose as compose_system_prompts
from hydrahive.runner._run_tool_unwrap import loop_signature_input, loop_signature_name
from hydrahive.runner._runner_tools import process_tool_uses
from hydrahive.runner._time_hint import apply_to_blocks as apply_time_hint
from hydrahive.runner.context import (
    extract_tool_uses,
    has_visible_content,
    heal_orphan_tool_uses,
    to_anthropic_messages,
)
from hydrahive.runner.events import Done, Error, Event, IterationStart
from hydrahive.runner.integrity import IntegrityState
from hydrahive.runner.integrity_continuity import load_continuation_evidence
from hydrahive.skills.loader import list_for_agent as load_agent_skills
from hydrahive.tools import ToolContext, schemas_for
from hydrahive.tools._compress import compress_session
from hydrahive.tools._sessions import session_end, session_start

logger = logging.getLogger(__name__)

# Modul-Default für Backwards-Compat. Per-Agent-Override (siehe `run()`)
# gewinnt — Agent-Configs können `max_iterations` setzen.
MAX_ITERATIONS = DEFAULT_MAX_ITERATIONS
LOOP_DETECTION_WINDOW = 3


def _user_text(ui: "str | list") -> str:
    """Text aus user_input ziehen (str oder Content-Block-Liste) — für Recall-C-Cue."""
    if isinstance(ui, str):
        return ui
    if isinstance(ui, list):
        out = []
        for b in ui:
            if isinstance(b, str):
                out.append(b)
            elif isinstance(b, dict) and b.get("type") == "text":
                out.append(b.get("text", ""))
        return " ".join(out)
    return ""


def _runtime_limits(agent: dict, metadata: dict | None) -> tuple[int, int]:
    """Return per-session AgentLink limits or the ordinary caps (Template oder Agent-Config)."""
    rs = run_settings(agent, session_budget=session_budget(agent, metadata))
    return rs.max_iterations, rs.max_tokens


def _run_channel(session_channel: str | None, session_user: str, trigger_user: str | None,
                 run_channel: str | None = None) -> str | None:
    """Kanal dieses Laufs: echter Kanal der Sitzung hat Vorrang; sonst die mitgegebene Markierung des Auftrags
    (Zustell-Lauf, `run_channel`); sonst fremder Auslöser → Markierung (nur für den Lauf)."""
    channel = (session_channel or None) or (run_channel or None)
    if trigger_user is None:
        return channel
    return handoff_channel(channel, trigger_user, session_user)


async def run(
    session_id: str,
    user_input: str | list,
    *,
    tool_config: dict | None = None,
    extra_system: str | None = None,
    origin: RunOrigin = OTHER,
    user_metadata: dict | None = None,
    trigger_user: str | None = None,
    run_channel: str | None = None,
) -> AsyncIterator[Event]:
    """`trigger_user`: Benutzername dessen, der DIESEN Lauf auslöst (aus der Anmeldung der Route, nie aus dem Body).
    Weicht er vom Besitzer der Sitzung ab (Admin schreibt in fremde Sitzung), gilt der Lauf als fremder Auftrag
    (Ziel vault-agenten Regel 4b): `ToolContext.channel` bekommt für diesen Lauf die Markierung. Die Sitzung selbst
    bleibt unverändert. Ohne Angabe (interne Läufe, Besitzer selbst) ändert sich nichts.
    `run_channel`: Kanal/Markierung, die ein Zustell-Lauf von den ausgewerteten Hintergrund-Aufträgen erbt (agent_delegations)."""
    session = sessions_db.get(session_id)
    if not session:
        yield Error(f"Session '{session_id}' nicht gefunden"); return

    agent = agent_config.get(session.agent_id)
    if not agent:
        yield Error(f"Agent '{session.agent_id}' nicht gefunden (Session ist verwaist)"); return
    if agent.get("status") != "active":
        yield Error(f"Agent '{agent['name']}' ist deaktiviert"); return

    workspace, active_project_id = resolve_run_context(session, agent, tool_config)
    ctx = ToolContext(session_id=session_id, agent_id=agent["id"], user_id=session.user_id,
                     workspace=workspace, config=effective_tool_config(agent, tool_config),
                     project_id=active_project_id,
                     current_user_input=_user_text(user_input) if origin.trusted_user_input else None,
                     origin=origin.kind, origin_depth=origin.depth,
                     channel=_run_channel(session.channel, session.user_id, trigger_user, run_channel))

    # Session-Lifecycle: start
    _first_prompt = user_input if isinstance(user_input, str) else None
    session_start(
        agent["id"], session_id,
        project=active_project_id,
        model=agent.get("llm_model"),
        first_prompt=_first_prompt,
    )
    from hydrahive.runner import activity
    from hydrahive.runner._activity_link import activity_start_kwargs, template_group_for_agent
    activity.start(session_id, agent, owner=session.user_id, project_id=active_project_id,
                   template_group=template_group_for_agent(agent),
                   **activity_start_kwargs(session, agent))

    base_system_prompt = agent_config.get_system_prompt(agent["id"])
    base_system_prompt = with_emote_hint(base_system_prompt, is_buddy=bool(agent.get("is_buddy")))
    base_system_prompt = with_buddy_mode(base_system_prompt, is_buddy=bool(agent.get("is_buddy")),
                                         mode=(session.metadata or {}).get("buddy_mode"))
    base_system_prompt = with_language_rule(base_system_prompt, language_for(session.user_id))
    base_system_prompt = with_autonomy_rule(base_system_prompt, origin.kind)   # Till 28.11.: unbeaufsichtigt durcharbeiten
    _proj = None
    if active_project_id:
        from hydrahive.projects import config as project_config
        _proj = project_config.get(active_project_id)
        if _proj:
            base_system_prompt = (f"{base_system_prompt}\n\n"
                                  f"{project_layout_hint(workspace, _proj, agent=agent, username=session.user_id)}")

    # Wirksame Tools über die zentrale Stelle (Katalog Etappe 1, Spec S6); MCP bleibt wie bisher daneben.
    # Zuweisung aus einem ask_agent-Auftrag (Katalog Etappe 5): nur in diesem Handoff-Lauf, einmal beim Laufstart gelesen und
    # gegen den Pool geprüft; kommt zu den eigenen Tools dazu (Spec D2/E4).
    # Projekt-Deckel auch ohne Sitzungsprojekt: das Projekt des Agenten (Spezialist) – wie beim Auftraggeber (Review #786).
    _assign_proj = _proj
    if _assign_proj is None and agent.get("project_id"):
        from hydrahive.projects import config as _project_config
        _assign_proj = _project_config.get(agent["project_id"])
    _assigned = assigned_for_run(session, agent, _assign_proj, origin)
    local_tools = effective_tool_names(agent, username=session.user_id, project=_proj, pool=_assigned or None)
    _, mcp_servers = scope_tools(_proj, [], list(agent.get("mcp_servers", [])))
    mcp_schemas = await mcp_bridge.schemas_for_servers(mcp_servers)
    plugin_schemas = plugin_bridge.schemas_for(local_tools)
    if catalog_mode.is_catalog(agent):
        # Katalog-Modus (Spec V2/E4): ans Modell nur Kern ∩ Freigabe, angeheftete und vorgemerkte Tools; erlaubt bleibt die
        # volle Freigabe plus die Katalog-Werkzeuge (run_tool erreicht alles Freigegebene). Beides wird EINMAL beim Laufstart
        # berechnet; das Vormerken während des Laufs wirkt erst beim nächsten (Liste und Prompt bleiben byte-gleich).
        # Zugewiesene Tools aus dem Auftrag gehören direkt in die gezeigte Liste – dafür hat der Auftraggeber sie gewählt
        # (Buddy-Review #786); einmal je Lauf, also byte-gleich im Lauf (E4).
        # Automatisch angeheftet (Bereiche AB6): meistbenutzte run_tool-Tools der letzten 30 Tage, ebenfalls einmal je Lauf.
        _shown = catalog_mode.catalog_schema_names(
            local_tools, list(agent.get("pinned_tools") or []) + auto_pinned(agent["id"], local_tools)
            + list(_assigned or []), catalog_mode.remembered_for(session))
        tool_schemas = schemas_for(_shown) + mcp_schemas + plugin_bridge.schemas_for(_shown)
        allowed_tools = catalog_mode.allowed_with_catalog(local_tools) + [s["name"] for s in mcp_schemas]
        hint_tools: list[str] | None = [s["name"] for s in tool_schemas]
    else:
        tool_schemas = schemas_for(local_tools) + mcp_schemas + plugin_schemas
        allowed_tools = local_tools + [s["name"] for s in mcp_schemas]
        hint_tools = None

    from hydrahive.handover import prompt_for_new_session
    handover_system = prompt_for_new_session(session_id)
    integrity_goal = _user_text(user_input)
    continued_evidence = load_continuation_evidence(session_id, integrity_goal)
    user_message = messages_db.append(
        session_id, "user", user_input,
        metadata=with_time_meta(user_metadata if user_metadata is not None else (
            origin.as_metadata() if origin.kind != "other" else None)),
    )
    if origin.trusted_user_input:
        ctx.current_user_turn_id = user_message.id

    last_assistant_id: str | None = None
    recent_tool_calls: list[str] = []
    integrity_state = IntegrityState(
        goal=integrity_goal, initial_evidence=continued_evidence,
    )
    total_input_tokens = total_output_tokens = total_cache_creation = total_cache_read = 0

    # Kette, Budget, Kompaktierung, Cache: aus dem Template oder (Altbestand) aus der Agent-Config.
    rs = run_settings(agent, session_budget=session_budget(agent, session.metadata))
    compact_model = rs.compact_model
    compact_tool_limit = agent.get("compact_tool_result_limit")
    compact_reserve = agent.get("compact_reserve_tokens")
    compact_threshold_pct = rs.compact_threshold_pct
    compact_max_turns: int | None = agent.get("compact_max_turns")
    tool_result_max_chars = int(agent.get("tool_result_max_chars") or 0)
    cache_ttl: str = rs.cache_ttl
    max_iterations, run_max_tokens = rs.max_iterations, rs.max_tokens
    # Katalog-Modus: Kategorien-Zeilen statt der vollen Skill-Tabelle, einmal je Lauf (E4).
    catalog_block: str | None = None
    agent_skills = load_agent_skills(agent["id"], agent["owner"], disabled=agent.get("disabled_skills") or [],
                                    project_id=skill_project_id(active_project_id, agent))
    if catalog_mode.is_catalog(agent):
        catalog_block = catalog_mode.prompt_block(
            local_tools, agent_skills,
            list(agent.get("pinned_skills") or []) + assigned_skills_for_run(session, origin))

    # Lehren mit Beleg (L2): einmal je Eingabe, eigene Lehren im aktiven Projekt. Läuft parallel zum Erinnerungs-Abruf
    # und zum Verlauf; gewartet wird erst vor dem ersten Modell-Aufruf (Rückfrage dauert ~2 s).
    lessons_task = asyncio.create_task(recall_lessons(agent["id"], _user_text(user_input).strip(), active_project_id))
    recalled_lessons: list | None = None

    # Proaktiver Recall A: Top-N Cards einmal pro Session laden (recency × salience)
    # → in den gecachten Stable-Prompt gewebt. Ändert sich nur bei nächtlicher
    # Konsolidierung, also cache-stabil innerhalb der Session. Best-effort.
    recall_cards: list = []
    recall_search: list = []
    if agent.get("longterm_memory"):
        try:
            from hydrahive.db._mirror_cards import search_cards, top_cards_for
            from hydrahive.db._mirror_scope import scope_for
            recall_cards = await top_cards_for(agent["id"], limit=8, username=session.user_id)
            # Recall C: nur bei substanzieller Eingabe (≥3 Wörter) cue-getriggert
            # suchen — kein Token-Brand bei „test"/Einzelwörtern.
            _ut = _user_text(user_input).strip()
            if len(_ut.split()) >= 3:
                recall_scope = scope_for(agent, username=session.user_id, project_id=active_project_id)
                recall_search = await search_cards(_ut, limit=3, username=session.user_id,
                                                   agent_id=agent["id"], scope=recall_scope)
        except Exception as e:
            logger.warning("Recall fehlgeschlagen (best-effort): %s", e, exc_info=True)

    pending_activity_summary: str | None = None
    for iteration in range(max_iterations):
        yield IterationStart(iteration=iteration + 1)

        # Session-Modell vor der Compaction auflösen, damit Fenster und LLM-Call
        # garantiert dasselbe Modell verwenden.
        _fresh_session = sessions_db.get(session_id)
        model_override = (_fresh_session.metadata or {}).get("model_override") if _fresh_session else None
        primary_model, fallback_models = chain_with_override(rs, model_override)
        session_effort = (_fresh_session.metadata or {}).get("reasoning_effort") if _fresh_session else None
        reasoning_effort = session_effort or rs.reasoning_effort

        history = []
        async for _item in prepare_history(
            session_id, model=primary_model, compact_model=compact_model,
            compact_fallback_models=fallback_models,
            compact_tool_limit=compact_tool_limit, compact_reserve=compact_reserve,
            compact_threshold_pct=compact_threshold_pct,
            compact_max_turns=compact_max_turns,
        ):
            if isinstance(_item, list):
                history = _item
            else:
                yield _item

        if recalled_lessons is None:
            recalled_lessons = await lessons_task
            # Lehren/Treffer an die Nutzer-Nachricht dieser Eingabe, nicht in den System-Prompt (Cache, _turn_context).
            turn_text = _turn_context.render(recall_search, recalled_lessons)
            if turn_text:
                user_message.metadata = {**(user_message.metadata or {}), _turn_context.META_KEY: turn_text}
                messages_db.update_metadata(user_message.id, user_message.metadata)
                history = [dc_replace(m, metadata=user_message.metadata) if m.id == user_message.id else m
                           for m in history]
        stable_system, volatile_system, summary_system = compose_system_prompts(
            base_system_prompt,
            extra_system=extra_system,
            workspace=workspace,
            summary=messages_db.get_latest_summary(session_id) or handover_system,
            skills=None if catalog_block else agent_skills,
            catalog_block=catalog_block,
            hint_tools=hint_tools,
            longterm_memory=bool(agent.get("longterm_memory")),
            tool_schemas=tool_schemas,
            allowed_tools=allowed_tools,
            recall_cards=recall_cards,
            agent=agent,
        )

        result: IterationResult | None = None
        t0 = time.monotonic()
        try:
            async for item in stream_llm_call(
                primary_model=primary_model,
                fallback_models=fallback_models,
                stable_system=stable_system, volatile_system=volatile_system,
                summary_system=summary_system, cache_ttl=cache_ttl,
                anth_messages=to_anthropic_messages(heal_orphan_tool_uses(history)),
                tool_schemas=tool_schemas,
                temperature=agent.get("temperature", 0.7),
                max_tokens=run_max_tokens,
                reasoning_effort=reasoning_effort,
                cooldown_seconds=rs.cooldown_seconds,
            ):
                if isinstance(item, IterationResult):
                    result = item
                else:
                    yield item
        except Exception as e:
            logger.exception("LLM-Call fehlgeschlagen")
            errors_log.record(
                source="runner.llm_call", exc=e,
                session_id=session_id, agent_id=agent["id"], user_id=ctx.user_id,
                context={"model": primary_model, "iteration": iteration + 1,
                         "reasoning_effort": reasoning_effort},
            )
            session_end(agent["id"], session_id, status="abandoned")
            yield Error(f"LLM-Call fehlgeschlagen: {e}"); return

        assert result is not None
        total_ms = int((time.monotonic() - t0) * 1000)
        total_input_tokens += result.input_tokens
        total_output_tokens += result.output_tokens
        total_cache_creation += result.cache_creation_tokens
        total_cache_read += result.cache_read_tokens

        # Token-Audit (#129): pro LLM-Call eine Zeile in llm_calls
        try:
            _provider = provider_from_model(result.used_model)
            llm_calls_db.insert(llm_calls_db.LlmCall(
                session_id=session_id,
                agent_id=agent["id"],
                user_id=ctx.user_id,
                provider=_provider,
                model=result.used_model,
                temperature=agent.get("temperature", 0.7),
                max_tokens=run_max_tokens,
                reasoning_effort=reasoning_effort,
                prompt_tokens=result.input_tokens,
                completion_tokens=result.output_tokens,
                cache_read_tokens=result.cache_read_tokens,
                cache_creation_tokens=result.cache_creation_tokens,
                stop_reason=result.stop_reason,
                ttft_ms=result.ttft_ms,
                total_ms=total_ms,
                cost_micros=cost_micros(
                    _provider, result.used_model,
                    prompt_tokens=result.input_tokens,
                    completion_tokens=result.output_tokens,
                    cache_read_tokens=result.cache_read_tokens,
                    cache_creation_tokens=result.cache_creation_tokens,
                ),
                turn_in_session=iteration + 1,
            ))
        except Exception:
            logger.exception("llm_calls-Insert fehlgeschlagen — Telemetrie verloren, Lauf läuft weiter")

        integrity_state.record_assistant_blocks(result.blocks)
        assistant_msg = messages_db.append(
            session_id, "assistant", result.blocks,
            token_count=result.output_tokens or None,
            metadata={"input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
                      "cache_creation_tokens": result.cache_creation_tokens,
                      "cache_read_tokens": result.cache_read_tokens,
                      "model": result.used_model, "stop_reason": result.stop_reason,
                      **({"model_switches": result.switches} if result.switches else {}),
                      "iteration": iteration + 1,
                      "integrity": integrity_state.audit_metadata()},
        )
        last_assistant_id = assistant_msg.id
        history.append(assistant_msg)

        tool_uses = extract_tool_uses(result.blocks)

        if result.stop_reason == "max_tokens":
            if tool_uses:
                close_open_tool_uses(session_id, tool_uses, "Abgebrochen: max_tokens-Limit überschritten")
            session_end(agent["id"], session_id, status="abandoned")
            yield Error(
                f"max_tokens ({run_max_tokens}) erreicht — Antwort abgeschnitten. "
                "Tool-Argumente sind unvollständig. Erhöhe max_tokens oder formuliere die Aufgabe kürzer.",
                metadata={"stop_reason": result.stop_reason, "message_id": assistant_msg.id},
            ); return

        # refusal: Das Modell hat die Antwort verweigert/abgebrochen. Auch wenn
        # schon Text oder tool_use kam, ist die Antwort nicht vollständig.
        # Früher: ohne Text nur „leere Antwort“, mit Text lief der Lauf weiter
        # (Task 891f1d3a, belegt 27.09.2026).
        if result.stop_reason == "refusal":
            yield refusal_error(session_id, agent, ctx, result, tool_uses,
                                assistant_msg.id, iteration)
            return

        # Leerer Turn: LLM lieferte weder Text noch Tool-Use (z.B. nur reasoning-
        # Blöcke oder eine komplett leere Antwort). Früher endete das still als
        # "completed" → der Chat wirkte, als hänge er, ohne jede Fehlermeldung.
        # Jetzt sichtbar als Fehler melden statt stumm zu beenden.
        if not tool_uses and not has_visible_content(result.blocks):
            logger.warning(
                "Leere LLM-Antwort (model=%s, stop=%s, blocks=%d) — Turn ohne sichtbaren Inhalt",
                result.used_model, result.stop_reason, len(result.blocks),
            )
            session_end(agent["id"], session_id, status="abandoned")
            yield Error(
                "Das Modell hat eine leere Antwort geliefert (kein Text, kein Tool-Aufruf). "
                "Bitte erneut senden — ggf. anderes Modell oder Reasoning-Tiefe wählen.",
                metadata={"stop_reason": result.stop_reason, "model": result.used_model,
                          "message_id": assistant_msg.id},
            ); return

        if not tool_uses:
            session_end(agent["id"], session_id, status="completed")
            # Compress-Pipeline: fire-and-forget — Done nicht blockieren.
            # Wrap mit errors_log.capture damit Crashes nicht still verschwinden.
            async def _safe_compress(_aid: str, _sid: str, _model: str) -> None:
                with errors_log.capture(
                    source="runner.compress_bg",
                    session_id=_sid, agent_id=_aid,
                    context={"model": _model},
                    reraise=False,
                ):
                    await compress_session(_aid, _sid, model=_model)
            from hydrahive._tasks import spawn
            spawn(
                _safe_compress(agent["id"], session_id, result.used_model)
            )
            start_lessons(agent["id"], session_id)
            yield Done(message_id=assistant_msg.id, iterations=iteration + 1,
                       input_tokens=total_input_tokens, output_tokens=total_output_tokens,
                       cache_creation_tokens=total_cache_creation, cache_read_tokens=total_cache_read)
            return

        # Am ausgepackten Namen (run_tool → inneres Tool), sonst umgeht ein Wechsel run_tool(x)/x die Bremse (Review #782).
        signature = "|".join(f"{loop_signature_name(tu)}:{json.dumps(loop_signature_input(tu), sort_keys=True)}"
                             for tu in tool_uses)
        recent_tool_calls.append(signature)
        recent_tool_calls = recent_tool_calls[-LOOP_DETECTION_WINDOW:]
        if len(recent_tool_calls) == LOOP_DETECTION_WINDOW and len(set(recent_tool_calls)) == 1:
            close_open_tool_uses(session_id, tool_uses, "Abgebrochen: Loop erkannt, Agent wiederholt sich")
            session_end(agent["id"], session_id, status="abandoned")
            yield Error(f"Loop erkannt — Agent ruft seit {LOOP_DETECTION_WINDOW} Iterationen die exakt gleichen Tools auf.",
                        metadata={"signature": signature[:200], "message_id": assistant_msg.id})
            return

        # Tool-Use-Loop: in Sub-Modul. Letzter yield ist result_blocks.
        activity.set_tool(session_id, loop_signature_name(tool_uses[-1]) if tool_uses else None,
                         result_summary=pending_activity_summary)
        pending_activity_summary = None
        result_blocks: list[dict] = []
        try:
            async for item in process_tool_uses(
                tool_uses, ctx=ctx, allowed_tools=allowed_tools,
                parent_message_id=assistant_msg.id,
                require_confirm=bool(agent.get("require_tool_confirm", False)),
                tool_result_max_chars=tool_result_max_chars,
                iteration=iteration + 1,
                integrity_state=integrity_state,
                sink=result_blocks,
            ):
                if isinstance(item, list):
                    result_blocks = item
                else:
                    yield item
        except asyncio.CancelledError:
            persist_on_cancel(session_id, tool_uses, result_blocks, assistant_msg.id)
            session_end(agent["id"], session_id, status="abandoned")
            raise

        apply_time_hint(session_id, result_blocks)  # 80-%-Frist-Hinweis, einmalig, wird mitgespeichert
        tool_msg = messages_db.append(
            session_id, "user", result_blocks,
            metadata={"integrity": integrity_state.audit_metadata()},
        )
        history.append(tool_msg)
        from hydrahive.runner._activity_summary import summarize_result_blocks
        pending_activity_summary = summarize_result_blocks(result_blocks)

    # Pre-Resume-Compaction (#143): Wenn die History bei max_iterations noch
    # groß ist, einmal compactes bevor wir pausieren. Damit der "Weitermachen"-
    # Resume nicht direkt wieder nach 16 Iter knallt. Reserve = window/2
    # ⇒ Trigger bei History > 50% Window.
    if compact_threshold_pct < 100:
        try:
            _history = messages_db.list_for_llm(session_id)
            _window = context_window_for(rs.primary_model)
            # compact_max_turns mitgeben, damit der Pre-Resume-Trigger dasselbe
            # Turn-Netz nutzt wie der Haupt-Pfad (None → window-skalierter Default).
            if should_compact(
                _history, rs.primary_model,
                reserve_tokens=_window // 2, max_turns=compact_max_turns,
            ):
                _kwargs = {} if compact_tool_limit is None else {"tool_result_limit": compact_tool_limit}
                await compact_session(
                    session_id, model=compact_model, fallback_models=rs.fallback_models,
                    triggered_by="max_iterations_resume",
                    trigger_threshold_pct=50,
                    **_kwargs,
                )
        except Exception:
            logger.exception("Pre-resume Compaction fehlgeschlagen — Resume startet mit voller History")

    session_end(agent["id"], session_id, status="paused")
    yield Error(f"Max-Iterationen ({max_iterations}) erreicht ohne Abschluss",
                metadata={"kind": "max_iterations",
                          "last_assistant_message": last_assistant_id})
