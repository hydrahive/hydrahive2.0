"""Harte Sperre für shell_exec von Projekt-Agenten und Spezialisten.

Vorfall 20.11.2026 (Auftrag 5257951b): Ein Spezialist sollte „Live-Daten lesen“,
nahm die global hinterlegten SSH-Zugänge, ging per `ssh` auf Tills Workstation,
nutzte dort passwortloses `sudo` und las HH_SECRET_KEY, HH_COMPUTE_PROXY_SECRET
und das Mirror-Passwort. Till: „der Zugriff auf externe Rechner muss weg für
Projekt und Spezialisten“. docs/specs/agent-guardrails.md

Anders als der Harakiri-Schutz (_protected_paths: Bestätigungs-Popup) ist das
eine ABLEHNUNG ohne Rückfrage: ein Spezialist hat keinen Menschen vor sich, der
ein Popup beantworten könnte.

Gesperrt für Agent-Typ `project` und `specialist` (Master/Buddy bleibt frei):
1. Fremde Rechner: ssh, scp, sftp, sshpass, autossh, slogin, mosh, telnet, rsh;
   nc/ncat/socat mit Ziel; rsync/rclone mit `host:`-Ziel. Git über SSH-URL bleibt
   erlaubt (Transport, kein Shell-Zugang).
2. Rechte-Ausweitung: sudo, doas, su, pkexec, runuser, nsenter, chroot, setpriv; `docker exec|run|shell|
   attach|console|cp` (Docker-Container sind nicht im Inventar, siehe E5 im Zieldokument). Für
   incus/lxc gilt seit Etappe E1 (hydrahive2-modules/ziele/testbetrieb-projektagenten.md) eine
   ALLOWLIST statt einer Denylist – siehe `_incus_allow.py`:
   - `exec` in einen Container, der dem Projekt des Laufs zugewiesen ist (fester Name, lokal, nicht
     geschützt, nicht privilegiert, kein Host-Disk-Gerät, `--` direkt hinter dem Namen); der Befehl im
     Container läuft weiter durch alle Prüfungen außer der Download-/Install-Sperre
     (ziele/agent-incus-exec-installieren.md: die schützt den Host, der Container ist die Sandbox). Was
     die Host-Shell selbst tut, bleibt geprüft: Pipes von/zu dem Container-Befehl (für die Ketten-Prüfung
     zählt sein innerer Befehl), Umleitungen `> datei` und `<( )` außerhalb von Quotes. Ebenso gelten dort
     su/sudo/doas/runuser/setpriv nicht als Rechte-Ausweitung (ziele/agent-incus-exec-su.md: im Container
     ist der Agent ohnehin root); der damit gestartete Befehl wird geprüft. nsenter/chroot/pkexec bleiben.
   - `file push|pull`, `info`, `list`, `start|stop|restart`, `config show` ebenfalls nur am zugewiesenen,
     nicht privilegierten Container ohne Host-Disk-Gerät (`list` ohne Ziel frei).
   - GESPERRT, auch am eigenen Container: `launch`, `init`, `copy`, `delete`, `config set/device/edit/
     unset`, `profile`, `storage`, `network`, `move`, `rename`, `snapshot`, `publish`, `export`. Anlegen
     und Löschen laufen über die Oberfläche (bewusste Abweichung von `ziele/projekt-testumgebung.md` §1,
     die `launch/start/delete` noch erlaubte — ein frisch angelegter Container ist ohnehin nicht im
     Inventar, `launch -c security.privileged=true` war genau das Sicherheitsloch).
   Damit derselbe Name nicht auf eine andere Instanz zeigt, sind gesperrt: Umgebungsvariablen der Incus-
   Client-Konfiguration (INCUS_*, LXD_*, HOME, XDG_CONFIG_HOME) im selben Befehl, `incus|lxc remote|
   alias …` außer `list`, `project switch` und die Client-Konfiguration unter ~/.config/incus|lxc.
3. Geheimnisse: /etc/hydrahive2, .ssh, /var/lib/hydrahive2/{.ssh*,credentials},
   /proc/*/environ, /etc/shadow|sudoers, pg_mirror.dsn, users.json, .netrc/.pgpass,
   *.pem/*.key.

Kein vollständiger Shell-Parser: wer per eval/base64 verschleiert, kommt durch.
Die Sperre trifft den Normalfall (genau den vom 20.11.); die Werkzeugbeschreibung
bewirbt SSH nicht mehr. Die echte Mauer wäre ein eigener Unix-User ohne sudo.
"""
from __future__ import annotations

import os
import re

from hydrahive.tools import _incus_allow
from hydrahive.tools import _shell_guard_downloads as _dl
from hydrahive.tools._container_assign import CT_NAME as _CT_NAME
from hydrahive.tools._container_assign import assigned as _assigned
from hydrahive.tools._container_exec import _host_substitution
from hydrahive.tools._shell_heredoc import strip_heredocs
from hydrahive.tools._shell_lex import mask_quotes, split_top_level, words

GUARDED_TYPES = frozenset({"project", "specialist"})

_REMOTE = frozenset({"ssh", "scp", "sftp", "sshpass", "autossh", "slogin", "mosh", "telnet", "rlogin", "rsh"})
_NET_TOOLS = frozenset({"nc", "ncat", "netcat", "socat"})
_COPY_REMOTE = frozenset({"rsync", "rclone"})
_ESCALATE = frozenset({"sudo", "doas", "su", "pkexec", "runuser", "nsenter", "chroot", "setpriv"})
_SWITCH_USER = frozenset({"sudo", "doas", "su", "runuser", "setpriv"})   # im zugewiesenen Container erlaubt
_SWITCH_MAX_ARGS = 64      # mehr Wörter hinter su/sudo im Container: abgelehnt (Laufzeit der Prüfung, Review #886)
_CONTAINER = frozenset({"docker", "podman", "nerdctl"})          # incus/lxc: eigene Allowlist unten
_CONTAINER_SUBCMDS = frozenset({"exec", "run", "shell", "attach", "console", "cp"})
_WRAPPERS = frozenset({"env", "nice", "nohup", "time", "timeout", "command", "exec", "xargs", "stdbuf", "ionice"})
_SHELLS = frozenset({"bash", "sh", "zsh", "dash"})
_EXEC_CLIS = frozenset({"incus", "lxc"})
_EXEC_VALUE_OPTS = frozenset({"--cwd", "--env", "--group", "--user", "--mode"})   # wie _container_exec, ohne --project
_EXEC_FLAGS = frozenset({"-t", "-T", "-n", "--force-interactive", "--force-noninteractive", "--disable-stdin"})
_CLIENT_ENV = re.compile(r"(?<![\w$])(?:INCUS_\w*|LXD_\w*|LXC_\w*|HOME|XDG_CONFIG_HOME)=|\bunset\s+(?:INCUS|LXD|LXC|HOME|XDG)")

_REMOTE_SPEC = re.compile(r"^(?:[\w.\-]+@)?[\w.\-]+:(?!//)")
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

_SECRET_PATTERNS = tuple(re.compile(p) for p in (
    r"/etc/hydrahive2(?:/|\b)",
    r"(?:^|[\s/~'\"=])\.ssh(?:/|\b)",
    r"/var/lib/hydrahive2/\.ssh",
    r"/var/lib/hydrahive2/credentials",
    r"/proc/(?:\d+|self|\$\S*?)/environ",
    r"/etc/(?:shadow|gshadow|sudoers)",
    r"\bpg_mirror\.dsn\b",
    r"(?:^|[\s/'\"])users\.json\b",
    r"(?:^|[\s/'\"])\.(?:netrc|pgpass)\b",
    r"\S\.(?:pem|key|p12|pfx)\b",
    r"\.config/(?:incus|lxc)(?:/|\b)",
))

BLOCK_MARKER = "Abgelehnt ohne Ausführung (Sicherheitsregel"   # agent_tree erkennt Sperren daran
_MSG_TAIL = (". Abgelehnt ohne Ausführung (Sicherheitsregel nach Vorfällen 20.11./22.11.2026). Brauchst du Daten "
             "von einem anderen Rechner, Rechte, ein Geheimnis oder ein Programm, das nicht da ist: stoppe und "
             "melde das als Blocker an deinen Auftraggeber, statt einen anderen Weg zu suchen.")


def _base(token: str) -> str:
    return os.path.basename(token.strip("'\""))


def _command_words(seg: str) -> list[str]:
    """Wörter ab dem eigentlichen Befehl (VAR=wert und Wrapper wie env/timeout übersprungen)."""
    return _skip_wrappers(words(seg))


def _skip_wrappers(ws: list[str]) -> list[str]:
    i = 0
    while i < len(ws):
        if _ASSIGN.match(ws[i]):
            i += 1
            continue
        if _base(ws[i]) in _WRAPPERS:
            i += 1
            while i < len(ws) and (ws[i].startswith("-") or ws[i][:1].isdigit() or _ASSIGN.match(ws[i])):
                i += 1
            continue
        break
    return ws[i:]


def _exec_split(rest: list[str]) -> tuple[str, list[str]] | None:
    """(Containername, Befehl im Container) bei `exec [Optionen] <name> [--] cmd…`; None bei unbekannter Option,
    fehlendem oder nicht festem Namen (`$c`, Glob, Backtick, `remote:name`)."""
    if not rest or rest[0] != "exec":
        return None
    i = 1
    while i < len(rest) and rest[i].startswith("-"):
        opt = rest[i].split("=", 1)[0]
        if opt in _EXEC_VALUE_OPTS:
            i += 1 if "=" in rest[i] else 2
        elif rest[i] in _EXEC_FLAGS:
            i += 1
        else:
            return None
    # `--` direkt hinter dem Namen: sonst liest incus dahinter weitere Optionen (`--project`, `--target`).
    if i + 1 >= len(rest) or not _CT_NAME.fullmatch(rest[i]) or rest[i + 1] != "--":
        return None
    return rest[i], rest[i + 2:]


def _exec_reason(seg: str, cmd: str, rest: list[str], project_id: str | None) -> str | None:
    """`incus|lxc exec` in einen zugewiesenen, sicheren Container: Sperrgrund des Befehls im Container,
    sonst Ablehnung. `safe=True`: zusätzlich live geprüft (nicht privilegiert, kein Host-Disk-Gerät)."""
    split = _exec_split(rest)
    if split and _assigned(split[0], project_id, safe=True) and not _host_substitution(seg):
        return _words_reason(_skip_wrappers(split[1]), project_id, inside=True) if split[1] else None
    return (f"`{cmd} exec` ist für Projekt-Agenten und Spezialisten nur in Containern erlaubt, die dem Projekt "
            "zugewiesen sind (fester Name ohne `$`, Glob, `remote:` oder `--project`; nicht privilegiert, "
            "kein Host-Disk-Gerät, keine geschützten Container)")


def _segment_reason(seg: str, project_id: str | None = None, inside: bool = False) -> str | None:
    ws = _command_words(seg)
    if ws and _base(ws[0]) in _EXEC_CLIS and ws[1:2]:
        cmd, sub, rest = _base(ws[0]), ws[1], ws[2:]
        if sub == "exec":
            return _exec_reason(seg, cmd, ws[1:], project_id)
        return _incus_allow.reason(cmd, sub, rest, project_id)
    return _words_reason(ws, project_id, inside)


def _pipeline_words(seg: str) -> list[str]:
    """Befehlswörter eines Stücks für die Ketten-Prüfung des Hosts: bei `incus|lxc exec … --` der innere Befehl,
    denn der liefert die Ausgabe (`incus exec ct -- curl x | sh`) bzw. liest die Eingabe (`curl x | incus exec ct
    -- sh`). Die Container-Prüfung selbst ist zu diesem Zeitpunkt schon gelaufen."""
    ws = _command_words(seg)
    if ws and _base(ws[0]) in _EXEC_CLIS and (split := _exec_split(ws[1:])):
        inner = _skip_wrappers(split[1])
        if inner and _base(inner[0]) in _SWITCH_USER:
            # `sudo -u x curl …` / `runuser -u x sh`: ab dem ersten Lader/Interpreter zählt der Befehl; ohne einen
            # (`su postgres` liest Befehle von stdin) gilt das Stück wie `sudo` als Empfänger (Review #886).
            j = next((k for k, w in enumerate(inner) if k and _base(w) in _dl._FETCHERS | _dl._INTERPRETERS), None)
            # Interpreter allein: dessen Argumente sind oft der Benutzername (`su -s /bin/bash postgres`) → stdin-Leser.
            return (inner[j:] if _base(inner[j]) in _dl._FETCHERS else [inner[j]]) if j else ["sudo"]
        return inner
    return ws


def _words_reason(ws: list[str], project_id: str | None = None, inside: bool = False,
                  switch: bool = True) -> str | None:
    """`inside`: Befehl läuft in einem zugewiesenen Container → Download-/Install-Sperre gilt nicht.
    `switch=False`: ein weiteres su/sudo am Anfang nicht erneut aufklappen – die Schleife in
    `_switch_user_reason` prüft die folgenden Startstellen ohnehin (sonst 2^n Aufrufe, Review #886)."""
    if not ws:
        return None
    cmd, rest = _base(ws[0]), ws[1:]
    if cmd in _REMOTE:
        return f"Zugriff auf fremde Rechner (`{cmd}`) ist für Projekt-Agenten und Spezialisten gesperrt"
    if cmd in _NET_TOOLS and any(not a.startswith("-") for a in rest):
        return f"Netzwerk-Verbindung mit `{cmd}` ist für Projekt-Agenten und Spezialisten gesperrt"
    if cmd in _COPY_REMOTE and any(_REMOTE_SPEC.match(a.strip("'\"")) for a in rest if not a.startswith("-")):
        return f"Kopieren von/zu fremden Rechnern (`{cmd} host:…`) ist für Projekt-Agenten und Spezialisten gesperrt"
    if inside and cmd in _SWITCH_USER:
        return _switch_user_reason(rest, project_id) if switch else None
    if cmd in _ESCALATE:
        return f"Rechte-Ausweitung (`{cmd}`) ist für Projekt-Agenten und Spezialisten gesperrt"
    if cmd in _EXEC_CLIS and rest[:1] in (["remote"], ["alias"]) and rest[1:2] != ["list"] \
            or cmd in _EXEC_CLIS and rest[:2] == ["project", "switch"]:
        return f"Ändern der Incus-Gegenstelle/-Projekte/-Aliase (`{cmd} {' '.join(rest[:2])}`) ist für " \
               "Projekt-Agenten und Spezialisten gesperrt"
    if cmd in _CONTAINER:
        sub = next((a for a in rest[:3] if a in _CONTAINER_SUBCMDS), None)
        if sub:
            return f"Befehle in Containern (`{cmd} {sub}`) sind für Projekt-Agenten und Spezialisten gesperrt"
    if cmd in _SHELLS:
        # Auch gebündelte Kurzoptionen (`-lc`, `-ec`, `-xc`) bedeuten „Text ausführen“ (Review #884). Welches der
        # folgenden Argumente der Text ist, hängt von den Optionen ab → jedes folgende prüfen (fail-closed).
        for i, a in enumerate(rest):
            if a.startswith("-") and not a.startswith("--") and "c" in a[1:]:
                return next(filter(None, (check_text(b.strip("'\""), project_id, inside) for b in rest[i + 1:])), None)
    return None if inside else _dl.segment_reason(ws[0], rest)


def _switch_user_reason(rest: list[str], project_id: str | None) -> str | None:
    """Benutzerwechsel im Container: Wo der gestartete Befehl beginnt, hängt von den Optionen ab (`sudo -u x cmd`,
    `su x -c 'cmd'`, `runuser -u x -- cmd`) → jede Startstelle und jedes Argument als Befehl prüfen (fail-closed)."""
    if len(rest) > _SWITCH_MAX_ARGS:
        return f"Mehr als {_SWITCH_MAX_ARGS} Wörter nach su/sudo im Container sind nicht prüfbar"
    for i in range(len(rest)):
        reason = _words_reason(_skip_wrappers(rest[i:]), project_id, inside=True, switch=False) \
            or check_text(rest[i].split("=", 1)[1] if rest[i].startswith("--") and "=" in rest[i] else rest[i],
                          project_id, inside=True)
        if reason:
            return reason
    return None


def check_text(cmd: str, project_id: str | None = None, inside: bool = False) -> str | None:
    """Sperrgrund (ohne Agenten-Prüfung) oder None. `project_id`: Projekt des Laufs (für `incus exec`).
    `inside`: Text läuft in einem zugewiesenen Container (`bash -c` dort) → keine Download-/Install-Sperre."""
    raw = cmd or ""
    text = strip_heredocs(raw)
    # split_top_level trennt schon an ; & | und Zeilenumbruch, aber nur AUSSERHALB von Anführungszeichen.
    # Bis 22.11.2026 wurde jedes Stück zusätzlich stumpf an "|" geteilt: Ein Suchmuster wie
    # grep -E 'x|ssh' wurde dadurch zum Befehl „ssh'“ (Fehlalarm beim Notizbuch-Auftrag).
    segments = split_top_level(text)
    if _CLIENT_ENV.search(mask_quotes(text)) and any(
            (ws := _command_words(s)) and _base(ws[0]) in _EXEC_CLIS for s in segments):
        return "Umgebungsvariablen der Incus-Client-Konfiguration zusammen mit `incus`/`lxc` sind gesperrt"
    for seg in segments:
        reason = _segment_reason(seg, project_id, inside)
        if reason:
            return reason
    if not inside:
        reason = _dl.pipeline_reason([_pipeline_words(s) for s in segments]) or _dl.text_reason(mask_quotes(text))
        if reason:
            return reason
    for a, b in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", text):
        reason = check_text(a or b, project_id, inside)
        if reason:
            return reason
    for pat in _SECRET_PATTERNS:
        m = pat.search(raw)
        if m:
            return f"Zugriff auf Geheimnis-Dateien (`{m.group(0).strip()}`) ist für Projekt-Agenten und Spezialisten gesperrt"
    return None


def description_text() -> str:
    """Satz für die `shell_exec`-Werkzeugbeschreibung (tools/shell.py) — EINE Quelle der Wahrheit mit der
    Laufzeit (hydrahive2-modules/ziele/testbetrieb-projektagenten.md, E1/T03): zitiert `_incus_allow.RULE_TEXT`
    statt den Satz ein zweites Mal von Hand zu schreiben, damit Beschreibung und Prüfung nie auseinanderlaufen."""
    return (
        "Für Projekt-Agenten und Spezialisten gesperrt (Ablehnung ohne Ausführung): fremde Rechner "
        "(ssh/scp/rsync host:), sudo/su außerhalb eines zugewiesenen Containers, `docker exec/cp` und "
        "Geheimnis-Dateien (/etc/hydrahive2, .ssh, /proc/*/environ). " + _incus_allow.RULE_TEXT +
        " Brauchst du etwas anderes: als Blocker melden."
    )


def agent_type(agent_id: str) -> str | None:
    try:
        from hydrahive.agents import config as agent_config
        return (agent_config.get(agent_id) or {}).get("type")
    except Exception:
        return None


def blocked_reason(cmd: str, agent_id: str, project_id: str | None = None) -> str | None:
    """Sperrgrund für diesen Agenten, sonst None. Unbekannter Agent-Typ → gesperrt behandeln (fail-closed)."""
    kind = agent_type(agent_id)
    if kind is not None and kind not in GUARDED_TYPES:
        return None
    reason = check_text(cmd, project_id)
    return f"{reason}{_MSG_TAIL}" if reason else None
