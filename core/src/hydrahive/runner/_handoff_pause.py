"""Gemeinsamer Pause-Mechanismus für abgebrochene/ausgelaufene Handoff-Läufe.

Shutdown, Gesamtfrist-Ablauf und Einzel-Lauf-Timeout brauchen denselben
Antwortweg: Zwischenstand sichern, Checkpoint posten, Status auf 'paused'
setzen (Spec delegation-reliability.md 3.2). Ausgelagert aus
handoff_receiver.py, damit der CancelledError- und der TimeoutError-Zweig
diese Logik nicht duplizieren (Task f17deedd).

`checkpoint_finding` und `record_delegation_result` kommen als Parameter vom
Aufrufer (handoff_receiver's eigene, mockbare Modul-Attribute) statt hier
fest importiert zu werden — bestehende Tests patchen `hr.checkpoint_finding`
und `hr.record_delegation_result`, das muss weiter greifen."""
from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

from hydrahive.agentlink.protocol import State
from hydrahive.db import agent_handoffs as db_agent_handoffs

logger = logging.getLogger(__name__)

PostReply = Callable[..., Awaitable[bool]]
CheckpointFinding = Callable[..., str]
RecordDelegationResult = Callable[[State, str, str, str | None], None]


async def post_pause(
    state: State, session_id: str, handoff_db_id: str,
    *, label: str, remaining_work: str, reason: str, partial_output: str,
    post_reply: PostReply,
    checkpoint_finding: CheckpointFinding,
    record_delegation_result: RecordDelegationResult,
) -> None:
    """Checkpoint posten und Status auf 'paused' setzen.

    `partial_output` ist bereits gekürzt (Spec agent-templates.md 9.4, siehe
    handoff_receiver._shorten). `reason` landet unverändert im Checkpoint
    (agentlink/checkpoints.py validiert nur: nichtleerer String). Schlägt die
    Zustellung fehl, bleibt kein unerreichbares Resume-Token übrig — Status
    fällt dann auf 'error' (gleiche Regel wie beim max_iterations-Checkpoint)."""
    text = f"{partial_output}\n\nPausiert: {label}" if partial_output else f"Pausiert: {label}"
    checkpoint = checkpoint_finding(
        resume_token=handoff_db_id, session_id=session_id, remaining_work=remaining_work, reason=reason,
    )
    try:
        db_agent_handoffs.update_status(handoff_db_id, "paused")
        record_delegation_result(state, "paused", text, checkpoint)
        delivered = await asyncio.shield(
            post_reply(state, text, "paused", checkpoint=checkpoint))
        if delivered is False:
            db_agent_handoffs.update_status(handoff_db_id, "error")
    except Exception:
        logger.exception(
            "handoff_receiver: Checkpoint-Antwort fehlgeschlagen (reason=%s)", reason,
        )
        try:
            db_agent_handoffs.update_status(handoff_db_id, "error")
        except Exception:
            logger.exception("handoff_receiver: Fehler-Status nach fehlgeschlagenem Checkpoint nicht gesetzt")
