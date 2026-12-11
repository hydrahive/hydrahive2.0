"""Allowlist für `incus`/`lxc`-Unterbefehle AUSSER `exec` (das behandelt `_shell_guard._exec_reason`).

Sicherheitsloch (Entwicklungsbericht LuckyDevs 11.12.2026, Task 46f46345): Vor dieser Datei prüfte
`_shell_guard` nur `exec|run|shell|attach|console` gegen eine Denylist – `incus launch -c
security.privileged=true`, `incus config set <fremd> security.privileged true`, `incus config device
add <fremd> r disk source=/ path=/h` und `incus file push … <fremder-container>` liefen für
Projekt-Agenten alle durch (Dienst-Benutzer ist in `incus-admin` = root auf dem Server).

Jetzt Allowlist statt Denylist: erlaubt nur `file push|pull`, `info`, `list`, `start|stop|restart`,
`config show` – NUR am zugewiesenen, nicht privilegierten Container ohne Host-Disk-Gerät
(`_container_assign.assigned(..., safe=True)`, live geprüft, kein Cache). `list` bleibt ohne
Zielcontainer frei (listet nur Namen/Status). Alles andere – `launch`, `init`, `copy`, `delete`,
`config set/device/edit/unset`, `profile`, `storage`, `network`, `move`, `rename`, `snapshot`,
`publish`, `export`, `remote`, `alias` – ist gesperrt, auch am eigenen Container: Anlegen und Löschen
laufen über die Oberfläche (hydrahive2-modules/ziele/testbetrieb-projektagenten.md, E1). Bewusste
Abweichung von `ziele/projekt-testumgebung.md` §1 (das `launch/start/delete` erlaubte): ein frisch
angelegter Container ist ohnehin nicht im Inventar, `launch -c security.privileged=true` genau das
Loch von oben – deshalb `launch`/`delete` jetzt gesperrt, `start`/`stop`/`restart` bleiben erlaubt.
"""
from __future__ import annotations

from hydrahive.tools._container_assign import CT_NAME, assigned

_READ_ONLY = frozenset({"list"})                                 # kein Zielcontainer, keine Zuweisungsprüfung
_SIMPLE_TARGET = frozenset({"info", "start", "stop", "restart"})  # genau ein Positional-Argument = <name>
_FILE_VALUE_OPTS = frozenset({"--gid", "--mode", "--uid"})
_FILE_FLAGS = frozenset({"-p", "--create-dirs", "-r", "--recursive"})
_SIMPLE_VALUE_OPTS = frozenset({"--timeout", "--target"})
_SIMPLE_FLAGS = frozenset({"--all", "--force", "-f", "--stateless", "--show-log", "--show-access", "--console"})

_DENIED = ("`{cmd} {sub}` ist für Projekt-Agenten und Spezialisten gesperrt (erlaubt nur `exec`, "
           "`file push|pull`, `info`, `list`, `start|stop|restart`, `config show` am zugewiesenen Container; "
           "Anlegen/Löschen/Konfigurieren läuft über die Oberfläche)")
_NOT_ASSIGNED = ("`{cmd} {sub}` ist für Projekt-Agenten und Spezialisten nur am zugewiesenen Container erlaubt, "
                 "der nicht privilegiert ist und kein Host-Disk-Gerät hat (fester Name ohne `remote:`, `$`, Glob)")


def _name_from_token(token: str) -> str | None:
    """`<name>/<pfad>` oder `<name>` → Name, oder None wenn unsicher (`remote:`, Variable, Glob, leer)."""
    if not token or any(c in token for c in "$`*?"):
        return None
    head = token.split("/", 1)[0]
    if not head or ":" in head or not CT_NAME.fullmatch(head):
        return None
    return head


def _parse(rest: list[str], value_opts: frozenset[str], flags: frozenset[str]) -> list[str] | None:
    """Positional-Argumente (Optionen entfernt), oder None bei unbekannter Option (fail-closed)."""
    positional: list[str] = []
    i = 0
    while i < len(rest):
        a = rest[i]
        if a != "-" and a.startswith("-"):
            opt = a.split("=", 1)[0]
            if opt in value_opts:
                i += 1 if "=" in a else 2
            elif a in flags:
                i += 1
            else:
                return None
        else:
            positional.append(a)
            i += 1
    return positional


def _simple_reason(cmd: str, sub: str, rest: list[str], project_id: str) -> str | None:
    """Genau EIN Ziel (Security-Review #903 B2: `incus stop hh-test fremd` nahm mehrere Ziele, geprüft wurde nur das
    erste). Mehrere Container nacheinander aufrufen."""
    positional = _parse(rest, _SIMPLE_VALUE_OPTS, _SIMPLE_FLAGS)
    if not positional or len(positional) != 1:
        return _NOT_ASSIGNED.format(cmd=cmd, sub=sub) + " – genau ein Container je Aufruf"
    name = _name_from_token(positional[0])
    if not name or not assigned(name, project_id, safe=True):
        return _NOT_ASSIGNED.format(cmd=cmd, sub=sub)
    return None


def _file_reason(cmd: str, rest: list[str], project_id: str) -> str | None:
    if not rest or rest[0] not in ("push", "pull"):
        return _DENIED.format(cmd=cmd, sub="file " + (rest[0] if rest else ""))
    sub, args = rest[0], rest[1:]
    positional = _parse(args, _FILE_VALUE_OPTS, _FILE_FLAGS)
    if positional is None or len(positional) < 2:
        return _NOT_ASSIGNED.format(cmd=cmd, sub=f"file {sub}")
    targets = [positional[-1]] if sub == "push" else positional[:-1]
    for t in targets:
        name = _name_from_token(t)
        if not name or not assigned(name, project_id, safe=True):
            return _NOT_ASSIGNED.format(cmd=cmd, sub=f"file {sub}")
    return None


def _config_reason(cmd: str, rest: list[str], project_id: str) -> str | None:
    if not rest or rest[0] != "show":
        return _DENIED.format(cmd=cmd, sub="config " + (rest[0] if rest else ""))
    return _simple_reason(cmd, "config show", rest[1:], project_id)


def reason(cmd: str, sub: str, rest: list[str], project_id: str | None) -> str | None:
    """Sperrgrund für `<cmd> <sub> <rest>` (incus/lxc, sub != exec/run/shell/attach/console/cp), sonst None."""
    if sub in _READ_ONLY:
        # Nur nacktes `incus list` (Namen/Status). Mit --format/-c/--all-projects/Filter gäbe es die expanded_config
        # ALLER Container aus, auch geschützter (environment.*, cloud-init.*) – Security-Review #903 B4.
        return None if not rest else _DENIED.format(cmd=cmd, sub=f"{sub} {' '.join(rest)}") + \
            " – erlaubt ist nur `" + cmd + " list` ohne Argumente; Details: `" + cmd + " info <zugewiesener>`"
    if not project_id:
        return _NOT_ASSIGNED.format(cmd=cmd, sub=sub)
    if sub in _SIMPLE_TARGET:
        return _simple_reason(cmd, sub, rest, project_id)
    if sub == "file":
        return _file_reason(cmd, rest, project_id)
    if sub == "config":
        return _config_reason(cmd, rest, project_id)
    return _DENIED.format(cmd=cmd, sub=sub)


RULE_TEXT = (
    "Testcontainer: im zugewiesenen Container (ob du darfst und warum nicht: `projekt_rechte`) geht "
    "`incus exec <ct> [--env K=V] [--cwd DIR] -- <befehl>` – dort darfst du alles wie root: installieren "
    "(`apt-get install -y …`), Dienste starten, Datenbanken anlegen. Dazu `incus file push|pull`, `info`, "
    "`list` (ohne Argumente), `start|stop|restart <ct>`, `config show <ct>` – je ein Container pro Befehl. "
    "Gesperrt: `launch`, `init`, `copy`, `delete`, `config set/device/edit`, `profile/storage/network` "
    "(Anlegen/Konfigurieren über die Oberfläche); `docker exec`/`docker cp` ebenso."
)
