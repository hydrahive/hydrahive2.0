"""Service-Konfig als Mixins: Server, JWT, AgentLink, Datamining, Communication."""
from __future__ import annotations

import os
import re
import socket
from functools import cached_property
from pathlib import Path

from hydrahive.settings.overrides import env_or_override

#: Zulässiges Muster für instance_name (docs/specs/instance-identity.md): kurz, lesbar in URLs/E-Mails/Prompts.
INSTANCE_NAME_PATTERN = r"[a-z0-9-]{1,32}"
_INSTANCE_NAME_RE = re.compile(rf"^{INSTANCE_NAME_PATTERN}$")
_INSTANCE_NAME_FALLBACK = "hydrahive"


def normalize_instance_name(raw: str) -> str:
    """Beliebigen Text (z.B. `socket.gethostname()`) auf `[a-z0-9-]{1,32}` bringen.

    Kleinschreibung, alles außer a-z0-9- wird zu `-`, mehrfache/führende/
    nachgestellte `-` zusammengefasst, auf 32 Zeichen gekürzt. Leeres Ergebnis
    (z.B. Hostname nur aus Sonderzeichen) fällt auf `hydrahive` zurück — nie
    einen leeren instance_name liefern.
    """
    lowered = (raw or "").strip().lower()
    collapsed = re.sub(r"[^a-z0-9-]+", "-", lowered).strip("-")
    collapsed = re.sub(r"-{2,}", "-", collapsed)[:32].strip("-")
    return collapsed or _INSTANCE_NAME_FALLBACK


def _limit_seconds(env: str, default: float) -> float | None:
    """Sekunden aus der ENV; 0 oder negativ = ohne Limit (None). Ungültig → Standard
    (ein Tippfehler soll Hintergrund-Läufe nicht endlos warten lassen)."""
    try:
        v = float(os.environ.get(env, default))
    except ValueError:
        v = default
    return v if v > 0 else None


class _ServerMixin:
    @cached_property
    def host(self) -> str:
        return os.environ.get("HH_HOST", "127.0.0.1")

    @cached_property
    def port(self) -> int:
        return int(os.environ.get("HH_PORT", "8765"))

    @cached_property
    def hostname(self) -> str:
        """Echter Hostname der Maschine (nicht normalisiert) — für den Systemprompt-Satz."""
        try:
            return socket.gethostname()
        except OSError:
            return ""

    @property
    def instance_name(self) -> str:
        """Name dieses HydraHive-Servers (docs/specs/instance-identity.md). GUI-editierbar (Admin → System),
        Standard = normalisierter Hostname. Kein cached_property: ein GUI-Override muss sofort greifen, ohne
        Neustart — und `env_or_override` liest sowieso jedes Mal frisch aus overrides.json."""
        raw = env_or_override("instance_name", "HH_INSTANCE_NAME", "").strip()
        if raw and _INSTANCE_NAME_RE.fullmatch(raw):
            return raw
        return normalize_instance_name(raw or self.hostname)

    @cached_property
    def secret_key(self) -> str:
        key = os.environ.get("HH_SECRET_KEY", "")
        if not key:
            raise RuntimeError("HH_SECRET_KEY is not set")
        return key

    @cached_property
    def jwt_algorithm(self) -> str:
        return "HS256"

    @cached_property
    def jwt_expire_minutes(self) -> int:
        return int(os.environ.get("HH_JWT_EXPIRE_MINUTES", "1440"))

    @cached_property
    def update_check_enabled(self) -> bool:
        """Background-Update-Check via `git ls-remote` an das Origin-Repo.

        Default ON. Auf ``false`` setzen für strikt offline-only Betrieb —
        dann wird auch der Health-Endpoint kein ``update_behind`` mehr liefern.
        Sendet sonst keine Daten außer dem Standard-Git-Protocol-Request.
        """
        val = env_or_override("update_check_enabled", "HH_UPDATE_CHECK_ENABLED", "true").strip().lower()
        return val not in {"0", "false", "no", "off"}


class _AgentLinkMixin:
    #: Lokaler AgentLink, wie ihn installer/modules/75-agentlink.sh aufsetzt.
    #: AgentLink ist Pflichtbestandteil — deshalb ist der Default gesetzt und
    #: nicht leer: ask_agent bleibt registriert, und ein Ausfall meldet sich als
    #: Fehler, statt das Werkzeug stillschweigend verschwinden zu lassen.
    DEFAULT_AGENTLINK_URL = "http://127.0.0.1:9000"

    @cached_property
    def agentlink_url(self) -> str:
        """AgentLink-REST-URL. Default zeigt auf die lokale Installation.

        Bewusst nicht leer: AgentLink gehört zur Grundinstallation. Wer ihn
        wirklich abschalten will, setzt HH_AGENTLINK_URL="" explizit — dann
        entfällt ask_agent wie bisher."""
        return env_or_override("agentlink_url", "HH_AGENTLINK_URL", self.DEFAULT_AGENTLINK_URL).strip()

    @cached_property
    def agentlink_ws_url(self) -> str:
        """AgentLink-WebSocket-URL. Wenn leer aber agentlink_url gesetzt:
        wird automatisch aus REST-URL abgeleitet (http→ws, https→wss + /ws)."""
        explicit = os.environ.get("HH_AGENTLINK_WS_URL", "").strip()
        if explicit:
            return explicit
        rest = self.agentlink_url
        if not rest:
            return ""
        ws = rest.replace("http://", "ws://").replace("https://", "wss://")
        return ws.rstrip("/") + "/ws"

    @cached_property
    def agentlink_agent_id(self) -> str:
        """Eindeutige Agent-ID dieser HydraHive-Instanz im AgentLink-Netz.
        Default: 'hydrahive'. Bei mehreren Instanzen pro User unterscheidbar setzen."""
        return os.environ.get("HH_AGENTLINK_AGENT_ID", "hydrahive").strip()

    @cached_property
    def agentlink_token(self) -> str:
        """Shared-Secret für die AgentLink-Anbindung (Issue #177). Leer ⇒ kein
        Header. Wenn gesetzt: als ``Authorization: Bearer`` auf allen REST-Calls
        und beim WS-Subscribe mitgeschickt, damit nur autorisierte Clients mit
        dem AgentLink-Service sprechen. Die harte Inbound-Garantie (kein Master-
        Fallback) liegt in handoff_receiver — der Token ist Transport-Hygiene."""
        return env_or_override("agentlink_token", "HH_AGENTLINK_TOKEN", "").strip()

    @cached_property
    def agentlink_handoff_timeout(self) -> int:
        """Wie lange ein ask_agent-Aufruf max. auf eine Antwort wartet (Sekunden)."""
        return int(os.environ.get("HH_AGENTLINK_HANDOFF_TIMEOUT", "600"))

    @cached_property
    def agentlink_run_timeout(self) -> int:
        """Max. Laufzeit eines eingehenden Handoff-Runs (Sekunden), bevor der
        handoff_receiver mit einer Fehler-Antwort abbricht statt still zu hängen.
        Bewusst < agentlink_handoff_timeout, damit der Auftraggeber eine klare
        Fehler-Antwort bekommt, bevor sein eigenes Caller-Timeout zuschlägt."""
        return int(os.environ.get("HH_AGENTLINK_RUN_TIMEOUT", "540"))

    @property
    def tool_confirm_timeout(self) -> float | None:
        """Sekunden, die ein Lauf OHNE Chat-Fenster (Zeitplan, Messenger, ask_agent)
        auf eine Tool-Bestätigung wartet, danach „keine Antwort“. 0 = ohne Limit.
        Kein cached_property: pro Aufruf gelesen (wie die Schutzregeln selbst)."""
        return _limit_seconds("HH_TOOL_CONFIRM_TIMEOUT", 300)

    @property
    def tool_confirm_timeout_chat(self) -> float | None:
        """Wie tool_confirm_timeout, aber für Läufe im Chat-Fenster (Buddy, Projekt-Chat,
        Spezialisten-Auswertung). Standard 0 = warten, bis jemand entscheidet."""
        return _limit_seconds("HH_TOOL_CONFIRM_TIMEOUT_CHAT", 0)

    @cached_property
    def agentlink_dashboard_url(self) -> str:
        """URL des AgentLink-Frontends (separates statisches SPA, default 9001)."""
        return os.environ.get("HH_AGENTLINK_DASHBOARD_URL", "").strip()


class _CommunicationMixin:
    @cached_property
    def pg_mirror_dsn(self) -> str:
        return os.environ.get("HH_PG_MIRROR_DSN", "").strip()

    @cached_property
    def backend_internal_url(self) -> str:
        return os.environ.get("HH_INTERNAL_URL", f"http://127.0.0.1:{self.port}")

    @cached_property
    def discord_enabled(self) -> bool:
        return env_or_override("discord_enabled", "HH_DISCORD_ENABLED", "1").lower() in ("1", "true", "yes")

    @cached_property
    def discord_config_dir(self) -> Path:
        return self.config_dir / "discord"

    @cached_property
    def whatsapp_enabled(self) -> bool:
        return os.environ.get("HH_WA_ENABLED", "1").lower() in ("1", "true", "yes")

    @cached_property
    def whatsapp_data_dir(self) -> Path:
        return self.data_dir / "whatsapp"

    @cached_property
    def whatsapp_bridge_port(self) -> int:
        return int(os.environ.get("HH_WA_BRIDGE_PORT", "8767"))

    @cached_property
    def whatsapp_bridge_url(self) -> str:
        return f"http://127.0.0.1:{self.whatsapp_bridge_port}"

    @cached_property
    def whatsapp_bridge_secret_file(self) -> Path:
        return self.config_dir / "whatsapp_bridge.secret"

    @cached_property
    def health_api_key(self) -> str:
        """API-Key für Health Auto Export Ingest. Leer ⇒ Endpoint antwortet mit 403."""
        return env_or_override("health_api_key", "HH_HEALTH_API_KEY", "").strip()

    @cached_property
    def health_ingest_user(self) -> str:
        """User-ID unter der eingehende Health-Daten abgelegt werden.
        Der Health-Key bindet an genau diesen einen User (Single-Device-Ingest).
        Kein Standard-Nutzer (früher fest 'till'): leer ⇒ Ingest lehnt ab, bis ein Admin den Nutzer setzt
        (Befund 23.11.2026 – auf fremden Installationen gibt es keinen Nutzer 'till')."""
        return env_or_override("health_ingest_user", "HH_HEALTH_INGEST_USER", "").strip()
