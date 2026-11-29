"""Bounded per-handoff runtime profiles for HydraHive-internal AgentLink tasks."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import quote

RUNTIME_METADATA_KEY = "agentlink_runtime"
RUNTIME_VERSION = 1
DEFAULT_RUNTIME_PROFILE = "standard"

_RESUME_TOKEN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
_THREAD = re.compile(r"^[0-9a-f]{24}$")
_CHANNEL = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
_ASSIGN_ITEM = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
#: Kanal-Segment vorhanden, aber unlesbar → trotzdem extern (fail closed, Ziel vault-agenten §1.4).
UNKNOWN_CHANNEL = "extern"
#: Aufträge von fremden Servern (Federation): Herkunft dort nicht prüfbar → extern.
FEDERATION_CHANNEL = "federation"
#: Auftrag eines ANDEREN Nutzers (Auftraggeber ≠ Besitzer des Ziel-Agenten): reist wie ein Kanal im signierten Reason
#: und in sessions.channel, damit die Kette ihn erbt. Nur der Kern setzt ihn (`handoff_channel`), Freitext kann es nicht.
FOREIGN_ORDER_CHANNEL = "fremder-auftrag"
_PROFILE_CAPS: dict[str, tuple[int, int, int]] = {
    "quick": (8, 8_192, 180),
    "standard": (32, 16_384, 540),
    "deep": (96, 32_768, 1_800),
}
# Agenten-Templates (Spec agent-templates.md Kap. 7): Ziele mit Template bekommen dessen Budget. „overrun“ heißt:
# Template-Budget × (1 + overrun_pct/100), nur mit Begründung (Prüfung in ask_agent), gekappt an den Grenzen.
# Gesamtfrist eines Handoff-Auftrags an einen Agenten, der selbst Spezialisten
# beauftragen kann (Kette Buddy → Projekt-Agent → Spezialist), inkl. aller
# Kind-Aufträge und Auswertungsläufe. Till 19.11.2026: 60 min.
CHAIN_TOTAL_SECONDS = 3600
TEMPLATE_PROFILE = "template"
OVERRUN_PROFILE = "overrun"
_LIMITS = (250, 200_000, 3_600)


def _agent_defaults() -> tuple[int, int, int]:
    # Lazy import avoids the agents → validation → tools → ask_agent cycle.
    from hydrahive.agents._defaults import (
        DEFAULT_HANDOFF_TIMEOUT_SECONDS,
        DEFAULT_MAX_ITERATIONS,
        DEFAULT_MAX_TOKENS,
    )
    return DEFAULT_MAX_ITERATIONS, DEFAULT_MAX_TOKENS, DEFAULT_HANDOFF_TIMEOUT_SECONDS


@dataclass(frozen=True, slots=True)
class RuntimeBudget:
    version: int
    profile: str
    max_iterations: int
    max_tokens: int
    timeout_seconds: int

    def as_metadata(self) -> dict[str, int | str]:
        return asdict(self)


def normalize_profile(profile: object) -> str:
    value = profile.strip().lower() if isinstance(profile, str) else ""
    if value in (OVERRUN_PROFILE, TEMPLATE_PROFILE):
        return value
    return value if value in _PROFILE_CAPS else DEFAULT_RUNTIME_PROFILE


def _template_budget(agent: dict, profile: str) -> RuntimeBudget | None:
    if not agent.get("template"):
        return None
    from hydrahive.agents.templates import resolve
    t = resolve(agent)
    if t is None:
        return None
    values = (t.max_iterations, t.max_tokens, t.timeout_seconds)
    name = TEMPLATE_PROFILE
    if profile == OVERRUN_PROFILE and t.overrun_pct > 0:
        factor = 1 + t.overrun_pct / 100
        values = tuple(min(limit, int(v * factor)) for v, limit in zip(values, _LIMITS))
        name = OVERRUN_PROFILE
    return RuntimeBudget(version=RUNTIME_VERSION, profile=name, max_iterations=values[0],
                         max_tokens=values[1], timeout_seconds=values[2])


def _validated_cap(value: Any, *, fallback: int, minimum: int, maximum: int) -> int:
    """Read persisted caps defensively without turning malformed values into grants."""
    if isinstance(value, bool):
        return fallback
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        return fallback
    return parsed if minimum <= parsed <= maximum else fallback


def effective_budget(agent: dict, profile: object = DEFAULT_RUNTIME_PROFILE) -> RuntimeBudget:
    """Resolve a profile locally and intersect it with the target agent's caps.

    Ziel mit Template: Budget des Templates (ggf. mit Überschreitung), Profil spielt keine Rolle."""
    selected = normalize_profile(profile)
    from_template = _template_budget(agent, selected)
    if from_template is not None:
        return from_template
    if selected not in _PROFILE_CAPS:
        selected = DEFAULT_RUNTIME_PROFILE
    profile_iterations, profile_tokens, profile_timeout = _PROFILE_CAPS[selected]
    default_iterations, default_tokens, default_timeout = _agent_defaults()
    agent_iterations = _validated_cap(
        agent.get("max_iterations"), fallback=default_iterations,
        minimum=1, maximum=250,
    )
    agent_tokens = _validated_cap(
        agent.get("max_tokens"), fallback=default_tokens,
        minimum=1, maximum=200_000,
    )
    agent_timeout = _validated_cap(
        agent.get("handoff_timeout_seconds"),
        fallback=default_timeout,
        minimum=30, maximum=3_600,
    )
    return RuntimeBudget(
        version=RUNTIME_VERSION,
        profile=selected,
        max_iterations=min(profile_iterations, agent_iterations),
        max_tokens=min(profile_tokens, agent_tokens),
        timeout_seconds=min(profile_timeout, agent_timeout),
    )


def handoff_channel(own_channel: str | None, caller_user: str | None, target_owner: str | None) -> str | None:
    """Kanal-Wert für den Reason eines internen Auftrags (Ziel vault-agenten Regel 4 und 4a).

    Ein echter Kanal des eigenen Laufs hat Vorrang und bleibt erhalten. Sonst gilt der Auftrag als fremd, wenn der
    Auftraggeber (Besitzer des aufrufenden Laufs) nicht der Besitzer des Ziel-Agenten ist; unbekannt = fremd (fail closed).
    Die Markierung steckt dann schon im Kanal des aufrufenden Laufs und wird so die ganze Kette entlang vererbt.
    Der Besitzer-Vergleich ist derselbe wie in `_handoff_setup._new_session` (Besitzer fehlt = \"admin\")."""
    if own_channel and own_channel.strip():
        return own_channel
    caller = (caller_user or "").strip()
    owner = (target_owner or "admin").strip()
    return None if caller and caller == owner else FOREIGN_ORDER_CHANNEL


def reason_with_profile(
    target_agent_id: str,
    profile: object,
    task_summary: str,
    *,
    resume_token: str | None = None,
    thread: str | None = None,
    caller_depth: int | None = None,
    channel: str | None = None,
    pool: list[str] | None = None,
    skills: list[str] | None = None,
) -> str:
    """Build the backward-compatible, versioned internal reason envelope.

    `caller_depth` ist `ctx.origin_depth` des AUFRUFENDEN Laufs (0, falls kein
    AgentLink-Handoff). Der Empfänger (handoff_receiver) liest die Tiefe wieder
    aus und startet seinen eigenen Lauf mit `origin=handoff(depth)` — nur so
    weiß der Ziel-Agent, dass sein Aufrufer selbst schon in einer Kette steckt,
    und `ask_agent` im Hintergrund dort ebenfalls erlaubt ist (sonst müsste der
    Ziel-Agent für eigene Sub-Aufträge synchron warten, während sein eigener
    Aufrufer ebenfalls synchron wartet — die Timeouts summieren sich dann über
    die Kette, Befund 2026-11-19)."""
    selected = normalize_profile(profile)
    segments = [
        f"hh-target:{target_agent_id}",
        f"hh-runtime:v{RUNTIME_VERSION}:{selected}",
    ]
    if resume_token is not None:
        if not _RESUME_TOKEN.fullmatch(resume_token):
            raise ValueError("Ungültiges Resume-Token")
        segments.append(f"hh-resume:v{RUNTIME_VERSION}:{resume_token}")
    if thread is not None:
        if not _THREAD.fullmatch(thread):
            raise ValueError("Ungültiger Vorgangs-Schlüssel")
        segments.append(f"hh-thread:v{RUNTIME_VERSION}:{thread}")
    if caller_depth:
        segments.append(f"hh-depth:v{RUNTIME_VERSION}:{int(caller_depth)}")
    if channel:
        # Kommunikationskanal des Auftraggebers (Ziel vault-agenten §1.4). Der reason ist signiert
        # (agentlink/signing.py) – der Empfänger übernimmt den Kanal in die Sitzung des Auftragnehmers.
        value = channel.strip().lower()
        segments.append(f"hh-channel:v{RUNTIME_VERSION}:{value if _CHANNEL.fullmatch(value) else UNKNOWN_CHANNEL}")
    for key, items in (("pool", pool), ("skills", skills)):
        if items:
            # Zuweisung dieses Auftrags (Katalog, Spec E1): vom Auftraggeber gegen den Pool geprüft; signiert wie der Rest.
            if not all(isinstance(i, str) and _ASSIGN_ITEM.fullmatch(i) for i in items):
                raise ValueError("Ungültiger Name in der Zuweisung")
            segments.append(f"hh-{key}:v{RUNTIME_VERSION}:{','.join(items)}")
    # Keep the human-readable reason while preventing task text from injecting
    # additional pipe-delimited control segments.
    encoded_summary = quote(" ".join(task_summary.split()), safe=" -_.")
    segments.append(f"hh-task: {encoded_summary}")
    return "|".join(segments)


def profile_from_reason(reason: str | None) -> str:
    """Extract a supported profile; old/unknown envelopes safely become standard."""
    for segment in (reason or "").split("|"):
        if segment.startswith("hh-task:"):
            break
        if not segment.startswith("hh-runtime:"):
            continue
        parts = segment.split(":", 2)
        if len(parts) != 3 or parts[1] != f"v{RUNTIME_VERSION}":
            return DEFAULT_RUNTIME_PROFILE
        return normalize_profile(parts[2])
    return DEFAULT_RUNTIME_PROFILE


def resume_token_from_reason(reason: str | None) -> str | None:
    """Return a valid v1 resume token without accepting reason-envelope injection."""
    for segment in (reason or "").split("|"):
        if segment.startswith("hh-task:"):
            break
        if not segment.startswith("hh-resume:"):
            continue
        parts = segment.split(":", 2)
        if len(parts) != 3 or parts[1] != f"v{RUNTIME_VERSION}":
            return None
        return parts[2] if _RESUME_TOKEN.fullmatch(parts[2]) else None
    return None


def session_budget(agent: dict, metadata: dict | None) -> RuntimeBudget | None:
    """Resolve trusted local session metadata; ordinary chat sessions return None."""
    raw = (metadata or {}).get(RUNTIME_METADATA_KEY)
    if not isinstance(raw, dict) or raw.get("version") != RUNTIME_VERSION:
        return None
    return effective_budget(agent, raw.get("profile"))


def thread_key(caller_session_id: str) -> str:
    """Vorgangs-Schlüssel aus der Sitzung des Auftraggebers (Plan E6 T4): Hash, damit die ID nicht mitgeht."""
    import hashlib
    return hashlib.sha256(f"hh-thread:{caller_session_id}".encode()).hexdigest()[:24]


def thread_from_reason(reason: str | None) -> str | None:
    """Vorgangs-Schlüssel aus dem Reason; nach `hh-task:` zählt nichts (kein Einschleusen über den Auftragstext)."""
    for segment in (reason or "").split("|"):
        if segment.startswith("hh-task:"):
            break
        if not segment.startswith("hh-thread:"):
            continue
        parts = segment.split(":", 2)
        if len(parts) != 3 or parts[1] != f"v{RUNTIME_VERSION}":
            return None
        return parts[2] if _THREAD.fullmatch(parts[2]) else None
    return None


def channel_from_reason(reason: str | None) -> str | None:
    """Kanal des Auftraggebers aus dem Reason oder None (Web/intern).

    Nach ``hh-task:`` zählt nichts (Freitext kann keinen Kanal setzen). Ein vorhandenes, aber unlesbares
    Segment gilt als extern (fail closed)."""
    for segment in (reason or "").split("|"):
        if segment.startswith("hh-task:"):
            break
        if not segment.startswith("hh-channel:"):
            continue
        parts = segment.split(":", 2)
        if len(parts) == 3 and parts[1] == f"v{RUNTIME_VERSION}" and _CHANNEL.fullmatch(parts[2]):
            return parts[2]
        return UNKNOWN_CHANNEL
    return None


def _assignment_from_reason(reason: str | None, key: str) -> list[str] | None:
    """Zuweisung aus dem Reason: None = Segment fehlt; [] = vorhanden, aber unlesbar/andere Version (fail closed);
    sonst die gültigen Namen. Nach ``hh-task:`` zählt nichts (kein Einschleusen über den Auftragstext)."""
    for segment in (reason or "").split("|"):
        if segment.startswith("hh-task:"):
            break
        if not segment.startswith(f"hh-{key}:"):
            continue
        parts = segment.split(":", 2)
        if len(parts) != 3 or parts[1] != f"v{RUNTIME_VERSION}":
            return []
        return [i for i in parts[2].split(",") if _ASSIGN_ITEM.fullmatch(i)]
    return None


def pool_from_reason(reason: str | None) -> list[str] | None:
    return _assignment_from_reason(reason, "pool")


def skills_from_reason(reason: str | None) -> list[str] | None:
    return _assignment_from_reason(reason, "skills")


def depth_from_reason(reason: str | None) -> int:
    """Kettentiefe des AUFRUFENDEN Laufs aus dem Reason, 0 wenn keiner/ungültig
    (Chat-Ursprung oder alter Reason ohne hh-depth-Segment — Rückwärtskompatibilität:
    kein Fehler, nur konservativ 0)."""
    for segment in (reason or "").split("|"):
        if segment.startswith("hh-task:"):
            break
        if not segment.startswith("hh-depth:"):
            continue
        parts = segment.split(":", 2)
        if len(parts) != 3 or parts[1] != f"v{RUNTIME_VERSION}":
            return 0
        try:
            value = int(parts[2])
        except ValueError:
            return 0
        return value if 0 <= value <= 250 else 0
    return 0


def can_delegate(agent: dict | None) -> bool:
    """Kann der Agent selbst per ask_agent beauftragen? Dann wartet sein
    Auftraggeber bis zur Ketten-Gesamtfrist, nicht nur sein Lauf-Budget."""
    if not agent:
        return False
    # Eine Quelle (Katalog Etappe 5, KP5): Config-Tools ∪ Pool. ask_agent steht nie im Pool (S3), kommt also nur aus der
    # Config; so zählt der Aufruf wie alle anderen Prüfer über possible_tool_names (inkl. Kategorien).
    from hydrahive.agents.effective_tools import possible_tool_names
    return "ask_agent" in possible_tool_names(agent)
