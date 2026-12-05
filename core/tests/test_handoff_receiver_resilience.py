"""Resilienz-Tests für den AgentLink-Handoff-Empfänger.

Kern-Bug (Subagent-Zombies): ein delegierter Task, der länger läuft als der
Worker lebt (Crash/Reload/Kill) oder der hängt, hinterließ einen permanenten
`in_progress`-State ohne jede Antwort. handoff_receiver muss IMMER einen
terminalen State erzeugen:
  - Run-Timeout      → Checkpoint statt Totalverlust (reason="timeout",
                       Task f17deedd), kein in_progress-Zombie
  - Cancel/Shutdown  → best-effort Checkpoint-Antwort, dann re-raise
  - Start            → verwaiste 'running'-Handoffs auf 'error' reconcilen
"""
from __future__ import annotations

import asyncio

import pytest

from hydrahive.agentlink.protocol import ContextBlock, State, TaskBlock
from hydrahive.runner import _handoff_reply as hrep
from hydrahive.runner import handoff_receiver as hr


@pytest.fixture(autouse=True)
def _db_schema():
    """Tabellen (u. a. agent_handoffs) selbst anlegen, statt sich auf einen
    früheren Test im Gesamtlauf zu verlassen – sonst ist die Datei allein rot.
    init_db() ist idempotent."""
    from hydrahive.db import init_db
    init_db()


def _state() -> State:
    return State(
        agent_id="auftraggeber",
        task=TaskBlock(type="feature", description="grosse analyse", status="in_progress"),
        context=ContextBlock(files=[], git=None, errors=[]),
    )


def _capture_reply(monkeypatch) -> dict:
    captured: dict = {}

    async def _fake_post_reply(incoming, output, status, **kwargs):
        captured["db_status_at_reply"] = captured.get("db_status")
        captured["output"] = output
        captured["status"] = status
        captured.update(kwargs)

    monkeypatch.setattr(hr, "_post_reply", _fake_post_reply)
    monkeypatch.setattr(hr.db_agent_handoffs, "update_status", lambda hid, status: captured.setdefault("db_status", status))
    return captured


# --- Reconciliation beim Start ---------------------------------------------

def test_reconcile_marks_running_handoffs_as_error(monkeypatch):
    running = [{"id": "h1"}, {"id": "h2"}]
    updated: list[tuple[str, str]] = []
    monkeypatch.setattr(hr.db_agent_handoffs, "list_active", lambda: running)
    monkeypatch.setattr(hr.db_agent_handoffs, "update_status", lambda hid, status: updated.append((hid, status)))

    n = hr.reconcile_orphaned_handoffs()

    assert n == 2
    assert updated == [("h1", "error"), ("h2", "error")]


def test_reconcile_noop_when_none_running(monkeypatch):
    monkeypatch.setattr(hr.db_agent_handoffs, "list_active", lambda: [])
    monkeypatch.setattr(hr.db_agent_handoffs, "update_status", lambda hid, status: pytest.fail("darf nicht aufgerufen werden"))
    assert hr.reconcile_orphaned_handoffs() == 0


# --- Run-Timeout: Checkpoint statt stillem Zombie (Task f17deedd) ----------
# Bisher: rein textuelle Fehler-Antwort, bereits geleistete Arbeit des
# Spezialisten war komplett weg. Jetzt derselbe Checkpoint-Mechanismus wie
# beim Shutdown-Zweig, nur reason="timeout" — Zwischenstand bleibt über das
# Resume-Token nutzbar.

def test_run_timeout_posts_paused_checkpoint_with_partial_output(monkeypatch):
    captured = _capture_reply(monkeypatch)
    monkeypatch.setattr(hr.settings, "agentlink_run_timeout", 0.05, raising=False)

    async def _hang(session_id, user_input, output_parts, **_kw):
        output_parts.append("Teilweise erledigt.")
        await asyncio.sleep(5)
        return None

    monkeypatch.setattr(hr, "_consume_run", _hang)

    asyncio.run(hr._run_and_reply(_state(), "sess-1", "hdb-1-abcdefgh"))

    assert captured["status"] == "paused"
    assert captured["db_status"] == "paused"
    assert captured["checkpoint"].startswith("HH_CHECKPOINT_V1:")
    assert '"reason":"timeout"' in captured["checkpoint"]
    assert "Zeitüberschreitung nach 0.05s" in captured["output"]
    assert "Teilweise erledigt" in captured["output"]


def test_timeout_ruft_cancel_children_auf_auch_ohne_offene_kette(monkeypatch):
    """Befund B1: close_chain() liefert beim Timeout im ERSTEN Lauf None (die
    Kette entsteht erst in hold_reply, NACH diesem Lauf). cancel_children muss
    trotzdem laufen, sonst laufen per ask_agent vergebene Kind-Aufträge im
    Hintergrund verwaist weiter — main brach sie über hold_reply immer ab."""
    _capture_reply(monkeypatch)
    monkeypatch.setattr(hr.settings, "agentlink_run_timeout", 0.05, raising=False)
    cancelled: list[str] = []
    monkeypatch.setattr(hr.handoff_session, "cancel_children", lambda sid: cancelled.append(sid))

    async def _hang(session_id, user_input, output_parts, **_kw):
        await asyncio.sleep(5)
        return None

    monkeypatch.setattr(hr, "_consume_run", _hang)

    asyncio.run(hr._run_and_reply(_state(), "sess-timeout-children", "hdb-timeout-children"))

    assert cancelled == ["sess-timeout-children"]


def test_run_timeout_checkpoint_delivery_failure_falls_back_to_error(monkeypatch):
    """Wie beim Shutdown-/max_iterations-Checkpoint: kommt der Checkpoint beim
    Auftraggeber nicht an, bleibt kein unerreichbares Resume-Token übrig."""
    updates: list[str] = []

    async def _hang(session_id, user_input, output_parts, **_kw):
        await asyncio.sleep(5)
        return None

    async def _fail_post(_state, *_a, **_kw):
        raise RuntimeError("agentlink offline")

    monkeypatch.setattr(hr, "_consume_run", _hang)
    monkeypatch.setattr(hr, "_post_reply", _fail_post)
    monkeypatch.setattr(
        hr.db_agent_handoffs, "update_status",
        lambda _handoff_id, status: updates.append(status),
    )
    monkeypatch.setattr(hr.settings, "agentlink_run_timeout", 0.05, raising=False)

    asyncio.run(hr._run_and_reply(_state(), "sess-1b", "hdb-1b-abcdefgh"))

    assert updates == ["paused", "error"]


# --- Cancel/Shutdown: Checkpoint statt Totalverlust ------------------------
# Spec delegation-reliability.md 3.2: ein geplanter Server-Stopp während eines
# laufenden Handoffs pausiert den Auftrag (resume_token) statt ihn mit einer
# terminalen Fehler-Antwort zu verwerfen — die begonnene Arbeit bleibt nutzbar.

def test_cancelled_run_posts_paused_checkpoint_reply_and_reraises(monkeypatch):
    captured = _capture_reply(monkeypatch)
    monkeypatch.setattr(hr.settings, "agentlink_run_timeout", 30, raising=False)

    async def _cancel(session_id, user_input, output_parts, **_kw):
        output_parts.append("Teilweise erledigt.")
        raise asyncio.CancelledError()

    monkeypatch.setattr(hr, "_consume_run", _cancel)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(hr._run_and_reply(_state(), "sess-2", "hdb-2-abcdefgh"))

    assert captured["status"] == "paused"
    assert captured["db_status"] == "paused"
    assert captured["checkpoint"].startswith("HH_CHECKPOINT_V1:")
    assert '"reason":"shutdown"' in captured["checkpoint"]
    assert "Teilweise erledigt" in captured["output"]


def test_cancel_ruft_cancel_children_auf_auch_ohne_offene_kette(monkeypatch):
    """Analog B1 für den CancelledError-Zweig: auch hier muss cancel_children
    laufen, auch wenn (ohne Kette) close_chain() None liefert."""
    _capture_reply(monkeypatch)
    monkeypatch.setattr(hr.settings, "agentlink_run_timeout", 30, raising=False)
    cancelled: list[str] = []
    monkeypatch.setattr(hr.handoff_session, "cancel_children", lambda sid: cancelled.append(sid))

    async def _cancel(session_id, user_input, output_parts, **_kw):
        raise asyncio.CancelledError()

    monkeypatch.setattr(hr, "_consume_run", _cancel)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(hr._run_and_reply(_state(), "sess-cancel-children", "hdb-cancel-children"))

    assert cancelled == ["sess-cancel-children"]


def test_cancelled_run_checkpoint_delivery_failure_falls_back_to_error(monkeypatch):
    """Wie beim max_iterations-Checkpoint: kommt der Checkpoint beim Auftraggeber
    nicht an, bleibt kein unerreichbares Resume-Token übrig — fällt auf 'error'."""
    updates: list[str] = []

    async def _cancel(session_id, user_input, output_parts, **_kw):
        raise asyncio.CancelledError()

    async def _fail_post(_state, *_a, **_kw):
        raise RuntimeError("agentlink offline")

    monkeypatch.setattr(hr, "_consume_run", _cancel)
    monkeypatch.setattr(hr, "_post_reply", _fail_post)
    monkeypatch.setattr(
        hr.db_agent_handoffs, "update_status",
        lambda _handoff_id, status: updates.append(status),
    )
    monkeypatch.setattr(hr.settings, "agentlink_run_timeout", 30, raising=False)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(hr._run_and_reply(_state(), "sess-2b", "hdb-2b-abcdefgh"))

    assert updates == ["paused", "error"]


# --- Erfolg: done-Antwort ---------------------------------------------------

def test_error_reply_uses_agentlink_compatible_blocked_status(monkeypatch):
    captured: dict = {}

    async def _capture(state):
        captured["state"] = state

    monkeypatch.setattr(hrep, "post_state", _capture)

    asyncio.run(hr._post_reply(_state(), "terminaler Fehler", "error"))

    reply = captured["state"]
    assert reply.task.status == "blocked"
    assert reply.task.description.startswith("Fehler:")
    assert reply.working_memory.findings == ["terminaler Fehler"]


def test_error_reply_combines_partial_output_and_terminal_reason(monkeypatch):
    captured = _capture_reply(monkeypatch)
    monkeypatch.setattr(hr.settings, "agentlink_run_timeout", 30, raising=False)

    async def _partial_error(session_id, user_input, output_parts, **_kw):
        output_parts.append("Bisher geprüft: drei Dateien.")
        return hr.RunFailure(
            "Max-Iterationen (16) erreicht ohne Abschluss", kind="max_iterations",
        )

    monkeypatch.setattr(hr, "_consume_run", _partial_error)

    asyncio.run(hr._run_and_reply(_state(), "sess-partial", "hdb-partial"))

    assert "Bisher geprüft" in captured["output"]
    assert "Max-Iterationen" in captured["output"]
    assert captured["status"] == "paused"
    assert captured["db_status"] == "paused"
    assert captured["db_status_at_reply"] == "paused"
    assert captured["checkpoint"].startswith("HH_CHECKPOINT_V1:")


def test_failed_checkpoint_delivery_revokes_unreachable_resume_token(monkeypatch):
    updates: list[str] = []

    async def _paused(session_id, user_input, output_parts, **_kw):
        return hr.RunFailure("Iterationslimit", kind="max_iterations")

    async def _fail_post(_state):
        raise RuntimeError("agentlink offline")

    monkeypatch.setattr(hr, "_consume_run", _paused)
    monkeypatch.setattr(hrep, "post_state", _fail_post)
    monkeypatch.setattr(
        hr.db_agent_handoffs, "update_status",
        lambda _handoff_id, status: updates.append(status),
    )

    asyncio.run(hr._run_and_reply(
        _state(), "sess-undelivered", "hdb-undelivered", run_timeout=30,
    ))

    assert updates == ["paused", "error"]


def test_paused_reply_carries_checkpoint_as_separate_finding(monkeypatch):
    captured: dict = {}

    async def _capture(state):
        captured["state"] = state

    marker = hr.checkpoint_finding(
        resume_token="handoff_12345678",
        session_id="sess-1",
        remaining_work="fertigstellen",
    )
    monkeypatch.setattr(hrep, "post_state", _capture)

    asyncio.run(hr._post_reply(_state(), "Teilergebnis", "paused", checkpoint=marker))

    reply = captured["state"]
    assert reply.task.status == "blocked"
    assert reply.task.description.startswith("Pausiert:")
    assert reply.working_memory.findings == ["Teilergebnis", marker]


def test_error_reply_bounds_findings_at_live_tool_result_limit(monkeypatch):
    captured: dict = {}

    async def _capture(state):
        captured["state"] = state

    monkeypatch.setattr(hrep, "post_state", _capture)

    asyncio.run(hr._post_reply(_state(), "x" * 20_000, "error"))

    assert len(captured["state"].working_memory.findings[0]) == 12_000


def test_resumed_run_uses_direct_continuation_turn(monkeypatch):
    captured = _capture_reply(monkeypatch)

    async def _ok(session_id, user_input, output_parts, **_kw):
        captured["user_input"] = user_input
        output_parts.append("Fertig")
        return None

    monkeypatch.setattr(hr, "_consume_run", _ok)

    asyncio.run(hr._run_and_reply(
        _state(), "sess-resume", "hdb-resume", run_timeout=30, resumed=True,
    ))

    assert captured["user_input"] == "weiter"
    assert captured["status"] == "done"


def test_successful_run_posts_done_reply(monkeypatch):
    captured = _capture_reply(monkeypatch)
    monkeypatch.setattr(hr.settings, "agentlink_run_timeout", 30, raising=False)

    async def _ok(session_id, user_input, output_parts, **_kw):
        output_parts.append("OK")
        return None

    monkeypatch.setattr(hr, "_consume_run", _ok)

    asyncio.run(hr._run_and_reply(_state(), "sess-3", "hdb-3"))

    assert captured["status"] == "done"
    assert captured["output"] == "OK"
    assert captured["db_status"] == "done"


# --- Kurzfassung + Langfassung (agent-templates E4) ----------------------------------------------------------------

def test_lange_antwort_wird_kurzfassung_mit_datei(monkeypatch, tmp_path):
    from pathlib import Path

    from hydrahive.runner import _handoff_report as rep
    captured = _capture_reply(monkeypatch)
    monkeypatch.setattr(rep, "_reports_dir", lambda: tmp_path)
    monkeypatch.setattr(rep, "summary_limit_for", lambda agent: 500)
    monkeypatch.setattr(hr, "record_delegation_result", lambda *a, **k: None)
    long_text = "## Ergebnis\nAlles gut.\n\n## Belege\n" + "x" * 5000 + " ENDE"

    async def _ok(session_id, user_input, output_parts, **_kw):
        output_parts.append(long_text)
        return None
    monkeypatch.setattr(hr, "_consume_run", _ok)
    asyncio.run(hr._run_and_reply(_state(), "sess-k", "hdb-k"))
    assert captured["status"] == "done"
    assert captured["output"].startswith("## Ergebnis\nAlles gut.")
    path = Path(captured["output"].split("Langfassung: ", 1)[1].split()[0])
    assert path.read_text() == long_text
