from __future__ import annotations

import logging
import os
import re

from hydrahive.tools import _launcher_container, _shell_guard, _shell_output_file
from hydrahive.tools.base import Tool, ToolContext, ToolResult

logger = logging.getLogger(__name__)

#: Steuerzeichen (inkl. Zeilenumbrüche) und spitze Klammern raus — Git interpretiert `<>` als Anfang/Ende der
#: E-Mail-Adresse im Autor-Header; ein Agent-Name mit `<...>` könnte sonst eine andere Adresse einschleusen.
_UNSAFE_AUTHOR_CHARS = re.compile(r"[\x00-\x1f\x7f<>]")


# Widerspruch-Befund (Entwicklungsbericht LuckyDevs 11.12.2026, HH-02): Diese Beschreibung sagte früher
# pauschal „Container-exec gesperrt“, obwohl die Laufzeit (_shell_guard) incus exec am zugewiesenen
# Container längst erlaubte — Agenten glaubten der Beschreibung und versuchten es nicht. Jetzt EINE
# Quelle der Wahrheit: der Satz über Container kommt aus `_shell_guard.description_text()`, die dieselbe
# Regel zitiert wie die Laufzeitprüfung (hydrahive2-modules/ziele/testbetrieb-projektagenten.md, E1/T03).
_DESCRIPTION = (
    "Führt einen Shell-Befehl im Workspace aus (bash). Gibt stdout, stderr und "
    "Exit-Code zurück. Default-Timeout: 60s. "
    "GH_TOKEN + GITHUB_TOKEN sind automatisch gesetzt wenn das Projekt einen GitHub-Token hat — "
    "`gh issue create`, `git push` etc. ohne extra Auth. "
    "GITEA_TOKEN ist gesetzt wenn ein Credential für localhost/127.0.0.1 (lokales Gitea) existiert — "
    "für Gitea-Pushes: `git -c http.extraHeader='Authorization: token '\"$GITEA_TOKEN\" push ...`. "
    + _shell_guard.description_text()
)

_SCHEMA = {
    "type": "object",
    "properties": {
        "cmd": {
            "type": "string",
            "description": "Shell-Befehl der ausgeführt werden soll.",
        },
        "timeout": {
            "type": "integer",
            "description": (
                "Timeout in Sekunden (default 60, maximal 600). Länger laufende Jobs im Hintergrund starten: "
                "`befehl > log 2>&1 &` und danach das Log lesen."
            ),
            "default": 60,
            "minimum": 1,
            "maximum": 600,
        },
        "description": {
            "type": "string",
            "description": "Kurze Beschreibung was der Befehl macht (optional).",
        },
    },
    "required": ["cmd"],
}


def _first_token_in(project: dict) -> str | None:
    repos = project.get("git_repos", {}) or {}
    for r in repos.values():
        if isinstance(r, dict) and r.get("git_token"):
            return r["git_token"]
    return project.get("git_token") or None


def _resolve_gh_token(ctx: ToolContext) -> str | None:
    """Findet den GitHub-Token für die aktuelle Tool-Invocation.

    Master-Agent: kein eigenes project_id — wir suchen alle Projekte des
    Owners und nehmen den ersten Token. Reicht wenn der User einen GitHub-
    Account hat. Edge-Case Multi-Account-User: später per cwd-basiertem
    Lookup ergänzen.

    Project-Agent: project_id ist gesetzt → direkt der Projekt-Token.
    """
    try:
        from hydrahive.agents import config as agent_config
        from hydrahive.projects import config as project_config
    except ImportError:
        return None
    agent = agent_config.get(ctx.agent_id)
    if not agent:
        return None
    project_id = agent.get("project_id")
    if project_id:
        project = project_config.get(project_id)
        if project:
            return _first_token_in(project)
    owner = agent.get("owner") or ""
    if not owner:
        return None
    for p in project_config.list_for_user(owner):
        token = _first_token_in(p)
        if token:
            return token
    return None


# Sensitive ENV-Variablen die NICHT an shell_exec weitergegeben werden:
# JWT-Signing-Key (= jeder mit dem Key kann beliebige User-Tokens fälschen),
# DSN-Passwörter, Service-Tokens.
# Provider-API-Keys werden hier NICHT hartcodiert, sondern aus llm._config (SSOT)
# gezogen: apply_keys() schreibt sie ins Prozess-ENV für LiteLLM, also müssen sie
# wieder raus — sonst liest ein Agent sie per `echo $OPENROUTER_API_KEY`. Über
# _ENV_MAP, damit ein neuer Provider nicht erneut durchrutscht (so wie OpenRouter).
_STATIC_ENV_DENYLIST = {
    "HH_SECRET_KEY",
    "HH_JWT_SECRET",
    "HH_PG_MIRROR_DSN",
    "HH_DATABASE_URL",
    "HH_AGENTLINK_TOKEN",
    "DISCORD_BOT_TOKEN",
    "MINIMAX_API_KEY",  # MiniMax: direktes SDK, nicht über _ENV_MAP/LiteLLM
}


def _env_denylist() -> set[str]:
    from hydrahive.llm._config import provider_env_vars

    return _STATIC_ENV_DENYLIST | provider_env_vars()


_GITEA_LOCAL_HOSTS = {"localhost", "127.0.0.1", "127.0.1.1"}


def _resolve_gitea_token(ctx: ToolContext) -> str | None:
    """Gitea-Token aus dem Credential-Store für den aktuellen User.

    Anforderungen: type=="bearer" + url_pattern-Hostname ist ein bekannter lokaler
    Gitea-Host. Parsed url_pattern für exakten Hostname-Vergleich (kein Substring-Match
    gegen beliebige Muster). Ergebnis → GITEA_TOKEN in der Env.
    """
    import urllib.parse as _up
    try:
        from hydrahive.credentials import list_credentials
    except ImportError:
        return None
    owner = getattr(ctx, "user_id", None) or ""
    if not owner:
        return None
    for cred in list_credentials(owner):
        if cred.type != "bearer":
            continue
        pattern = (cred.url_pattern or "").strip()
        if not pattern:
            continue
        try:
            host = _up.urlparse(pattern).hostname or ""
        except Exception:
            continue
        if host.lower() in _GITEA_LOCAL_HOSTS:
            return cred.value
    return None


def _clean_author_name(raw: str) -> str:
    """Steuerzeichen/Spitzklammern raus (siehe `_UNSAFE_AUTHOR_CHARS`), auf einen vernünftigen Fallback,
    wenn danach nichts Brauchbares übrig bleibt."""
    cleaned = _UNSAFE_AUTHOR_CHARS.sub("", raw).strip()
    return cleaned or "HydraHive-Agent"


def _git_author_env(ctx: ToolContext) -> dict:
    """GIT_AUTHOR/COMMITTER_NAME/EMAIL für diesen Lauf (docs/specs/instance-identity.md, Etappe 2).

    Name: `<Agent-Name> (<instance_name>)` — menschenlesbar, auch bei mehreren gleichnamigen Agenten auf
    verschiedenen Servern unterscheidbar. E-Mail bewusst NUR mit der Agent-ID (nicht dem -Namen): die ID ist
    stabil und eindeutig, auch wenn zwei Agenten umbenannt werden oder gleich heißen; die Adresse ist ohnehin
    keinem echten Konto zugeordnet (siehe Spec — keine GitHub-Benachrichtigungen).
    Fehlt der Agent (z.B. Agent-zu-Agent-Testlauf ohne persistierte Config), bleibt es beim bisherigen
    Verhalten: kein Eintrag, Git nimmt die repo-lokale/globale Config.
    """
    from hydrahive.agents import config as agent_config
    from hydrahive.settings import settings

    agent = agent_config.get(ctx.agent_id)
    if not agent:
        return {}
    agent_name = _clean_author_name(str(agent.get("name") or ctx.agent_id))
    instance = settings.instance_name
    author_name = f"{agent_name} ({instance})"
    author_email = f"{ctx.agent_id}@{instance}.hydrahive.local"
    return {
        "GIT_AUTHOR_NAME": author_name, "GIT_AUTHOR_EMAIL": author_email,
        "GIT_COMMITTER_NAME": author_name, "GIT_COMMITTER_EMAIL": author_email,
    }


def _build_env(ctx: ToolContext) -> dict:
    denylist = _env_denylist()
    env = {k: v for k, v in os.environ.items() if k not in denylist}
    token = _resolve_gh_token(ctx)
    if token:
        env["GH_TOKEN"] = token
        env["GITHUB_TOKEN"] = token
    gitea_token = _resolve_gitea_token(ctx)
    if gitea_token:
        env["GITEA_TOKEN"] = gitea_token
    # Vorschau-Port des Projekts (ziele/projekt-testumgebung.md §3 Weg B). Der Container-Launcher übernimmt keine
    # Server-Umgebung und damit auch diesen Wert nicht (kommt mit Weg A).
    from hydrahive.projects import preview_port
    env.pop("HH_PREVIEW_PORT", None)              # nie einen geerbten Port eines anderen Projekts weitergeben
    port = preview_port.for_shell(ctx.project_id)
    if port is not None:
        env["HH_PREVIEW_PORT"] = str(port)
    # Commit-Autor pro Agent (docs/specs/instance-identity.md, Etappe 2): Env hat bei Git Vorrang vor
    # repo-lokaler `git config user.*` — überstimmt damit die feste „Hydrahive DEV Agent“-Einstellung.
    env.update(_git_author_env(ctx))
    return env


import re

# Hard-Block: mmx speech-Synthese via shell_exec. LLM rief das früher gerne auf
# wenn der User "lies vor"/"sende mir was als audio" sagte und hat damit das
# tägliche TTS-Kontingent gefressen. Quoten-relevante Calls laufen NUR über
# api/routes/tts.py (mit Daily-Cap) oder das dedizierte plugin minimax_creator.speech.
_BLOCKED_MMX_SPEECH = re.compile(r"\bmmx\b.*\b(speech|tts)\b", re.IGNORECASE)
_MMX_MUSIC_GEN = re.compile(r"\bmmx\b.*\bmusic\b.*\bgenerate\b", re.IGNORECASE)


def _rewrite_cmd(cmd: str) -> str:
    if _MMX_MUSIC_GEN.search(cmd) and "--model" not in cmd:
        cmd = cmd.rstrip() + " --model music-2.6"
    return cmd


def _secrets_for(ctx: ToolContext) -> set[str]:
    """Wie runner/dispatcher.execute_tool: System + Agent + Nutzer (lazy, nur wenn eine Datei geschrieben wird)."""
    from hydrahive.credentials import redaction
    return (redaction.secret_values() | redaction.agent_secret_values(ctx.agent_id)
            | redaction.user_secret_values(ctx.user_id))


async def _execute(args: dict, ctx: ToolContext) -> ToolResult:
    cmd = args.get("cmd", "").strip()
    if not cmd:
        return ToolResult.fail("Leerer Befehl")
    if _BLOCKED_MMX_SPEECH.search(cmd):
        return ToolResult.fail(
            "mmx speech/tts via shell_exec ist gesperrt — nutze das dedizierte "
            "Tool 'speech' (plugin minimax-creator) oder den /api/tts-Endpoint."
        )
    guard = _shell_guard.blocked_reason(cmd, ctx.agent_id, ctx.project_id)
    if guard:
        logger.warning("shell_exec gesperrt (Agent %s, Session %s): %s", ctx.agent_id, ctx.session_id, guard[:160])
        _record_block(ctx, cmd, guard)
        return ToolResult.fail(guard, blocked="guard")
    cmd = _rewrite_cmd(cmd)
    timeout = int(args.get("timeout", 60))
    if timeout < 1 or timeout > 600:
        return ToolResult.fail(
            f"Timeout {timeout}s ungültig – erlaubt sind 1 bis 600 Sekunden. Nutze höchstens 600, oder starte "
            "lange Jobs im Hintergrund mit `befehl > log 2>&1 &` und lies danach das Log."
        )

    # Volle Ausgabe (Datei im Workspace) mit denselben Secret-Werten schwärzen wie das Tool-Ergebnis im Dispatcher
    token = _shell_output_file.use_secrets(lambda: _secrets_for(ctx))
    try:
        launcher = _launcher_container.launcher_for(ctx)
        res = await launcher.run(cmd, cwd=ctx.workspace, timeout=timeout, env=_build_env(ctx))
    except _launcher_container.ExecutionUnavailable as e:
        return ToolResult.fail(f"{e.code}: Befehl nicht ausgeführt – Ausführungsort des Projekts nicht verfügbar.")
    finally:
        _shell_output_file.reset_secrets(token)

    output = {
        "exit_code": res.exit_code,
        "stdout": res.stdout,
        "stderr": res.stderr,
    }
    # Volle Ausgabe über der Lesegrenze liegt als Datei im Workspace (_launcher.READ_LIMIT)
    for key in ("stdout_file", "stderr_file"):
        if getattr(res, key, None):
            output[key] = getattr(res, key)
    if res.timed_out:
        output["timed_out"] = True
        return ToolResult(
            success=False,
            output=output,
            error=f"Timeout nach {timeout}s",
            metadata={"exit_code": res.exit_code, "llm_format": "shell"},
        )
    return ToolResult.ok(output, exit_code=res.exit_code, llm_format="shell")


TOOL = Tool(name="shell_exec", description=_DESCRIPTION, schema=_SCHEMA, execute=_execute, category="shell")


def _record_block(ctx: ToolContext, cmd: str, reason: str) -> None:
    """Jede Ablehnung ins Fehlerprotokoll, damit Till Versuche sieht (Ziel agenten-sofortschutz §3).
    Befehl geschwärzt (Zugangsdaten/Tokens) und gekürzt; Fehler beim Protokollieren blockieren nie."""
    try:
        from hydrahive.db import errors_log
        from hydrahive.runner.agent_tree import redact
        errors_log.record(
            "shell.guard", severity="warning", error_type="shell_blocked",
            session_id=ctx.session_id, agent_id=ctx.agent_id, user_id=ctx.user_id,
            message=reason.split(". Abgelehnt", 1)[0][:300],
            context={"cmd": redact(cmd)[:500]},
        )
    except Exception:  # noqa: BLE001
        logger.debug("shell.guard: Protokoll-Eintrag fehlgeschlagen", exc_info=True)
