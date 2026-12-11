"""Argumente von `incus|lxc exec` zerlegen: Containername und Befehl im Container (Ziel testbetrieb E1, Ticket #5).

Eigene Datei, damit `_shell_guard.py` unter der Größengrenze bleibt. Optionen wie incus `exec --help` (11.12.2026):
`--cwd --env --group --user --mode` mit Wert, `-t -T -n` und die Langformen als Schalter. `--project`/`--target`
und alles Unbekannte → None (fail-closed).
"""
from __future__ import annotations

from hydrahive.tools._container_assign import CT_NAME

EXEC_VALUE_OPTS = frozenset({"--cwd", "--env", "--group", "--user", "--mode"})   # wie _container_exec, ohne --project
EXEC_FLAGS = frozenset({"-t", "-T", "-n", "--force-interactive", "--force-noninteractive", "--disable-stdin"})


def exec_split(rest: list[str]) -> tuple[str, list[str]] | None:
    """(Containername, Befehl im Container) bei `exec [Optionen] <name> [Optionen] -- cmd…`; None bei unbekannter
    Option, fehlendem `--`, fehlendem oder nicht festem Namen (`$c`, Glob, Backtick, `remote:name`).

    incus nimmt die exec-Optionen vor UND nach dem Namen (`incus exec ct --env X=1 -- …`, am echten incus geprüft,
    VPS-Ticket #5 11.12.2026: Agent schrieb `incus exec luckydevs-dev --env DEBIAN_FRONTEND=noninteractive -- apt-get …`
    und wurde fälschlich abgelehnt). Beide Seiten nur mit den bekannten Optionen (ohne --project/--target); `--` bleibt
    Pflicht, damit incus dahinter keine weiteren Optionen liest."""
    if not rest or rest[0] != "exec":
        return None

    def skip_opts(i: int) -> int | None:
        while i < len(rest) and rest[i].startswith("-") and rest[i] != "--":
            opt = rest[i].split("=", 1)[0]
            if opt in EXEC_VALUE_OPTS:
                i += 1 if "=" in rest[i] else 2
            elif rest[i] in EXEC_FLAGS:
                i += 1
            else:
                return None
        return i

    i = skip_opts(1)
    if i is None or i >= len(rest) or not CT_NAME.fullmatch(rest[i]):
        return None
    name = rest[i]
    j = skip_opts(i + 1)
    if j is None or j >= len(rest) or rest[j] != "--":
        return None
    return name, rest[j + 1:]
