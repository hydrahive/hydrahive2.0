"""Empfänger für eingehende AgentLink-Handoffs.

Wenn ein anderer Agent einen Task via AgentLink an uns schickt, muss HH2:
  1. Den eingehenden State laden
  2. Den adressierten Agenten bestimmen (state.handoff.to_agent → lokal suchen)
  3. Eine neue Session erstellen
  4. Den Runner als Background-Task starten
  5. Output akkumulieren und als Antwort-State zurückposten

Dieser Flow ist die Gegenseite von tools/ask_agent.py.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from hydrahive.agentlink import signing
from hydrahive.agentlink.checkpoints import checkpoint_finding
from hydrahive.agentlink.client import get_state
from hydrahive.agentlink.protocol import State, WSEvent
from hydrahive.db import agent_handoffs as db_agent_handoffs
from hydrahive.db import errors_log
from hydrahive.runner._delegation_record import record_delegation_result
from hydrahive.runner._handoff_pause import post_pause as _post_pause
from hydrahive.runner._handoff_reply import (
    post_error_reply as _post_error_reply,
    post_reply as _post_reply,
)
from hydrahive.runner._handoff_setup import (
    HandoffSetupError,
    prepare_handoff,
    rollback_prepared,
)
from hydrahive.runner import _handoff_acceptance
from hydrahive.runner import handoff_chain, handoff_session
from hydrahive.runner._run_origin import RunOrigin, handoff as handoff_origin
from hydrahive.settings import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RunFailure:
    message: str
    kind: str | None = None


async def handle(event: WSEvent) -> None:
    """Entry-Point: wird von lifespan._on_event für neue eingehende Handoffs aufgerufen."""
    if not event.state_id:
        return
    try:
        state = await get_state(event.state_id)
    except Exception as e:
        logger.warning("handoff_receiver: get_state(%s) fehlgeschlagen: %s", event.state_id, e)
        return
    if not state or not state.task:
        return
    if not signing.is_valid(state):
        # Nicht von dieser Instanz signiert: aus dem LAN gepostet oder verändert
        # (nginx gibt AgentLink für das Dashboard frei). Keine Session, keine
        # Antwort an den Absender.
        logger.warning(
            "handoff_receiver: State %s von %r ohne gültige Signatur verworfen",
            state.id, state.agent_id,
        )
        # Sichtbar machen: Ein eigener Auftrag mit kaputter Signatur endete
        # sonst still im Timeout (Befund 01.10.2026). Keine Antwort an Fälscher.
        errors_log.record(
            "agentlink.signature", severity="warning", error_type="signature_invalid",
            message=f"Auftrag {state.id} von {state.agent_id!r} ohne gültige Signatur verworfen",
        )
        return
    if db_agent_handoffs.seen(state.id or ""):
        logger.warning("handoff_receiver: State %s wurde schon verarbeitet, Wiederholung verworfen", state.id)
        return

    # Interne Handoffs kodieren die echte Ziel-Agent-ID im reason-Präfix:
    # "hh-target:<uuid>|hh-task: ..." — extra{} wird von post_state nicht gesendet.
    reason = (state.handoff.reason or "") if state.handoff else ""
    to_agent_id: str | None = None
    if reason.startswith("hh-target:"):
        to_agent_id = reason.split("|", 1)[0].removeprefix("hh-target:")
    elif state.handoff:
        to_agent_id = state.handoff.to_agent
    target = _find_target_agent(to_agent_id)
    if not target:
        logger.warning(
            "handoff_receiver: to_agent=%r nicht adressiert/unbekannt/inaktiv — Handoff abgelehnt "
            "(kein Master-Fallback, Issue #177)",
            to_agent_id,
        )
        await _post_error_reply(state, "Kein gültiger Ziel-Agent adressiert")
        return

    _warn_if_unconfirmed(target)
    prepared = None
    try:
        prepared = prepare_handoff(state, target, reason)
        # Kettentiefe des Aufrufers (0, falls Chat-Ursprung oder älterer
        # Reason ohne hh-depth-Segment): unser eigener Lauf bekommt depth + 1,
        # damit ask_agent in UNSEREM Lauf selbst wieder im Hintergrund
        # delegieren darf statt synchron zu warten (sonst summieren sich die
        # Timeouts verschachtelter ask_agent-Ketten, Befund 2026-11-19).
        from hydrahive.agentlink.runtime_profiles import depth_from_reason
        caller_depth = depth_from_reason(reason)
        handoff_session.mark_started(prepared.session_id)
        asyncio.create_task(
            _run_and_reply(
                state, prepared.session_id, prepared.handoff_id,
                run_timeout=prepared.timeout_seconds, resumed=prepared.resumed,
                origin=handoff_origin(caller_depth + 1),
            ),
            name=f"handoff-{state.id}",
        )
    except HandoffSetupError as exc:
        logger.warning("handoff_receiver: Handoff-Setup abgelehnt: %s", exc)
        await _post_error_reply(state, str(exc))
        return
    except Exception:
        if prepared is not None:
            rollback_prepared(prepared)
        logger.exception("handoff_receiver: Handoff konnte nicht geplant werden")
        await _post_error_reply(state, "Handoff konnte nicht sicher gestartet werden")
        return
    logger.info(
        "handoff_receiver: eingehender Task von '%s' → Agent '%s' (Session %s)",
        state.agent_id, target["id"], prepared.session_id,
    )


def _find_target_agent(to_agent_id: str | None) -> dict | None:
    """Gibt den explizit adressierten, aktiven Agenten zurück — sonst None.

    KEIN Fallback auf den Admin-Master (Issue #177): ein eingehender Handoff
    von außen darf niemals auf den unrestricted Master eskalieren. Unadressierte,
    unbekannte oder inaktive Handoffs werden abgelehnt."""
    from hydrahive.agents import config as agent_config
    if not to_agent_id:
        return None
    agent = agent_config.get(to_agent_id)
    if agent and agent.get("status") == "active":
        logger.debug("handoff_receiver: Ziel-Agent '%s' lokal gefunden", to_agent_id)
        return agent
    return None


def _warn_if_unconfirmed(target: dict) -> None:
    """Macht sichtbar, wenn ein AgentLink-Handoff einen Agenten trifft, der
    Tools ohne Bestätigung ausführt (auto-exec). Architektur-Empfehlung:
    AgentLink-erreichbare Agenten mit require_tool_confirm=True konfigurieren."""
    if not target.get("require_tool_confirm", False):
        logger.warning(
            "handoff_receiver: Ziel-Agent '%s' läuft mit require_tool_confirm=False — "
            "AgentLink-Handoff führt Tools ohne Bestätigung aus",
            target.get("id"),
        )


def _build_user_input(state: State) -> str:
    parts = [f"# Aufgabe: {state.task.description}"]
    parts.append(f"Typ: {state.task.type} | Priorität: {state.task.priority}")
    if state.context and state.context.files:
        paths = ", ".join(f.get("path", "") for f in state.context.files if f.get("path"))
        if paths:
            parts.append(f"\nDateien: {paths}")
    if state.context and state.context.errors:
        parts.append("\nFehler:\n" + "\n".join(state.context.error_lines()))
    if state.context and state.context.git:
        parts.append(f"\nGit: {state.context.git}")
    if state.agent_id:
        parts.append(f"\n(Auftraggeber: {state.agent_id})")
    # Antwortformat (Spec agent-templates.md 9.4): Kurzfassung oben, Details darunter. Lange Antworten gehen als
    # Datei an den Auftraggeber, im Kontext landet nur der Abschnitt „Ergebnis“.
    parts.append("\nAntworte so: zuerst `## Ergebnis` (2–6 Sätze: was erledigt ist, was nicht), dann `## Belege` "
                 "(Dateien, Befehle, Testergebnisse), dann `## Offene Punkte`.")
    return "\n".join(parts)


async def _consume_run(
    session_id: str, user_input: str, output_parts: list[str],
    *, origin: RunOrigin | None = None,
) -> RunFailure | None:
    """Run the agent and preserve structured runner failure metadata."""
    from hydrahive.runner import runner
    from hydrahive.runner._run_origin import OTHER
    from hydrahive.runner.concurrency import register_task, session_run_guard, unregister_task
    from hydrahive.runner.events import Error

    async with session_run_guard(session_id):
        # Registriert: Abbrechen eines Hintergrund-Auftrags stoppt diesen Lauf
        # gezielt (concurrency.cancel), und die Spezialisten-Session zeigt „läuft“.
        current = asyncio.current_task()
        if current is not None:
            register_task(session_id, current)
        try:
            async for ev in runner.run(session_id, user_input, origin=origin or OTHER):
                if hasattr(ev, "text"):
                    output_parts.append(ev.text)
                elif isinstance(ev, Error):
                    metadata = ev.metadata if isinstance(ev.metadata, dict) else {}
                    return RunFailure(ev.message, metadata.get("kind"))
        finally:
            unregister_task(session_id)
    return None


def _shorten(output: str, session_id: str, handoff_db_id: str, caller: str | None = None) -> str:
    """Kurzfassung + Langfassung als Datei (Spec agent-templates.md 9.4). Grenze aus dem Template des Spezialisten."""
    from hydrahive.agents import config as agent_config
    from hydrahive.db import sessions as sessions_db
    from hydrahive.runner._handoff_report import reports_dir_for_caller, split_reply, summary_limit_for
    try:
        try:
            session = sessions_db.get(session_id)
            agent = agent_config.get(session.agent_id) if session else None
        except Exception:  # Sitzung nicht lesbar: Grenze ohne Template
            agent = None
        return split_reply(output, key=handoff_db_id, limit=summary_limit_for(agent),
                           directory=reports_dir_for_caller(caller))
    except Exception:  # Antwortweg darf nie an der Kürzung scheitern
        logger.exception("handoff_receiver: Kurzfassung fehlgeschlagen — volle Antwort")
        return output


async def _run_and_reply(
    state: State,
    session_id: str,
    handoff_db_id: str,
    *,
    run_timeout: int | None = None,
    resumed: bool = False,
    origin: RunOrigin | None = None,
    user_input: str | None = None,
) -> None:
    """Ein Lauf des beauftragten Agenten. Hat er danach noch Kind-Aufträge offen
    (origin handoff, ask_agent im Hintergrund), wird die Antwort zurückgehalten;
    jedes Kind-Ergebnis startet über continue_chain einen Folgelauf
    (runner/handoff_session.py, Befund 19.11.2026)."""
    from hydrahive.runner.concurrency import SessionAlreadyRunning

    if user_input is None:
        user_input = "weiter" if resumed else _build_user_input(state)
    output_parts: list[str] = []
    failure: RunFailure | None = None

    effective_timeout = run_timeout or settings.agentlink_run_timeout
    try:
        async with asyncio.timeout(effective_timeout):
            failure = await _consume_run(session_id, user_input, output_parts, origin=origin)
    except TimeoutError:
        # Run lief länger als der Worker tolerieren soll → Checkpoint statt
        # Totalverlust (gleicher Mechanismus wie beim Shutdown-Zweig, nur
        # reason="timeout"): der bisherige Zwischenstand bleibt über das
        # Resume-Token nutzbar statt mit einer rein textuellen Fehler-Antwort
        # verworfen zu werden (Task f17deedd).
        logger.warning(
            "handoff_receiver: Run-Timeout für Session %s nach %ss — poste Checkpoint",
            session_id, effective_timeout,
        )
        chain = handoff_session.close_chain(session_id)
        if chain is not None:
            handoff_session.cancel_children(session_id)
        partial_raw = "".join(output_parts) or (chain.last_output if chain else "")
        partial_output = _shorten(partial_raw, session_id, handoff_db_id, state.agent_id)
        await _post_pause(
            state, session_id, handoff_db_id,
            label=f"Zeitüberschreitung nach {effective_timeout}s",
            remaining_work="Begonnenen Auftrag fortsetzen und Ergebnis verifizieren.",
            reason="timeout", partial_output=partial_output, post_reply=_post_reply,
            checkpoint_finding=checkpoint_finding, record_delegation_result=record_delegation_result,
        )
        return
    except SessionAlreadyRunning:
        failure = RunFailure("Session läuft bereits — handoff ignoriert")
        logger.warning("handoff_receiver: Session %s läuft bereits — skip", session_id)
    except asyncio.CancelledError:
        # Worker-Shutdown/Reload: Checkpoint statt Totalverlust (Spec
        # delegation-reliability.md 3.2). Bisher terminale Fehler-Antwort — die
        # bereits geleistete Arbeit des Spezialisten war komplett weg, und ohne
        # Resume-Token musste der Auftraggeber den Auftrag neu formulieren.
        # Gleicher Mechanismus wie bei max_iterations, nur reason="shutdown".
        logger.warning(
            "handoff_receiver: Run für Session %s abgebrochen (Stopp/Shutdown) — poste Checkpoint",
            session_id,
        )
        chain = handoff_session.close_chain(session_id)
        if chain is not None:
            handoff_session.cancel_children(session_id)
        # Kinder werden abgebrochen; ein späteres Fortsetzen (resume_token) läuft
        # ohne sie weiter und schreibt den Bericht aus dem bisherigen Stand.
        partial_raw = "".join(output_parts) or (chain.last_output if chain else "")
        partial_output = _shorten(partial_raw, session_id, handoff_db_id, state.agent_id)
        label, remaining, reason = handoff_chain.cancel_cause(chain)
        await _post_pause(
            state, session_id, handoff_db_id,
            label=label, remaining_work=remaining, reason=reason, partial_output=partial_output,
            post_reply=_post_reply,
            checkpoint_finding=checkpoint_finding, record_delegation_result=record_delegation_result,
        )
        raise
    except Exception as e:
        failure = RunFailure(str(e))
        logger.exception("handoff_receiver: Runner-Fehler für Session %s", session_id)

    raw = "".join(output_parts)
    failure_kind = None if failure is None else (failure.kind or "error")
    if handoff_chain.hold_reply(state, session_id, handoff_db_id, run_timeout, origin, raw, failure_kind):
        return
    chain = handoff_session.close_chain(session_id)  # räumt auch die Startzeit ab
    if chain and not raw.strip() and chain.last_output:
        raw = chain.last_output  # Folgelauf ohne Text: letzten Bericht nicht verlieren
    await _finish(state, session_id, handoff_db_id, raw, failure)


async def _finish(state: State, session_id: str, handoff_db_id: str, raw: str,
                  failure: RunFailure | None) -> None:
    """Antwort an den Auftraggeber (einmal pro Handoff)."""
    output = _shorten(raw, session_id, handoff_db_id, state.agent_id)
    is_checkpoint = bool(failure and failure.kind == "max_iterations")
    if failure:
        label = "Pausiert" if is_checkpoint else "Terminaler Fehler"
        output = f"{output}\n\n{label}: {failure.message}" if output else failure.message
    elif not output:
        output = "Kein Output"
    status = "paused" if is_checkpoint else "error" if failure else "done"
    status, output = _handoff_acceptance.apply(handoff_db_id, status, raw, output)
    checkpoint = None
    if is_checkpoint:
        checkpoint = checkpoint_finding(
            resume_token=handoff_db_id,
            session_id=session_id,
            remaining_work="Begonnenen Auftrag abschließen und Ergebnis verifizieren.",
        )

    # Activate a checkpoint before publishing its capability token, otherwise an
    # immediate resume can race against a still-"running" DB row.
    db_agent_handoffs.update_status(handoff_db_id, status)
    record_delegation_result(state, status, output, checkpoint)
    delivered = await _post_reply(state, output, status, checkpoint=checkpoint)
    if status == "paused" and delivered is False:
        # No caller received the capability, so do not retain an unreachable token.
        db_agent_handoffs.update_status(handoff_db_id, "error")


def reconcile_orphaned_handoffs() -> int:
    """Beim Start: alle noch auf 'running' stehenden Handoffs auf 'error' setzen.

    Solche Einträge sind durch einen früheren Worker-Tod (Crash, --reload, SIGKILL)
    verwaist — der zugehörige Run wurde nie beendet und nie beantwortet. Ohne
    Reconciliation blieben sie ewig als in_progress-Zombie hängen."""
    orphans = db_agent_handoffs.list_active()
    for h in orphans:
        db_agent_handoffs.update_status(h["id"], "error")
    if orphans:
        logger.warning(
            "handoff_receiver: %d verwaiste Handoff(s) beim Start auf 'error' gesetzt",
            len(orphans),
        )
    return len(orphans)
