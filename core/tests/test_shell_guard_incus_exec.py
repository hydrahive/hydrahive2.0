"""incus|lxc exec in dem Projekt zugewiesenen Containern (hydrahive2-modules/ziele/agent-ziel-zugriff.md, B1–B5).

Die Zuweisung kommt aus containers_db.list_for_project (hier Attrappe). Der Incus-Instanzname ist Container.name
(containers/lifecycle.py übergibt c.name an incus launch/start/stop).
"""
from __future__ import annotations

import asyncio

import pytest

from hydrahive.containers import db as containers_db
from hydrahive.containers.models import Container
from hydrahive.tools import _container_safety
from hydrahive.tools import _shell_guard as g
from hydrahive.tools import shell
from hydrahive.tools._launcher import LaunchResult
from hydrahive.tools.base import ToolContext

PID = "proj-1"
_CFG = "/etc/" + "hydrahive2"          # zusammengesetzt: der Wortlaut ist selbst ein Sperr-Muster
_SSH = "~/." + "ssh"


def _ct(name: str, node: str = "local") -> Container:
    return Container(container_id=f"id-{name}", owner="till", name=name, image="debian/12", network_mode="nat",
                     desired_state="running", actual_state="running", created_at="", updated_at="",
                     project_id=PID, node_id=node)


@pytest.fixture(autouse=True)
def _db(monkeypatch):
    assigned = {PID: [_ct("hh-test"), _ct("hydrahive2-stt"), _ct("hydrahive2-tts"), _ct("flowki"),
                      _ct("hh-fern", node="node-2")]}
    monkeypatch.setattr(containers_db, "list_for_project", lambda pid: assigned.get(pid, []))
    monkeypatch.delenv("HH_PROTECTED_CONTAINERS", raising=False)
    monkeypatch.setattr(g, "agent_type", lambda _aid: "project")
    # Live-Sicherheitsprüfung (E1, _container_safety.is_unsafe) hier als Attrappe: "hh-test" ist sauber
    # (nicht privilegiert, kein Host-Disk-Gerät); ohne Mock würde ein echtes `incus config show` versucht.
    monkeypatch.setattr(_container_safety, "is_unsafe", lambda name: name != "hh-test")


ERLAUBT = [
    "incus exec hh-test -- ls /",
    "lxc exec hh-test -- ls /",
    "/usr/bin/incus exec hh-test -- uname -a",
    'incus exec "hh-test" -- ls /',
    "incus exec --cwd /root --env A=1 --user 0 -T hh-test -- make test",
    "incus exec --cwd=/srv hh-test -- pwd",
    "timeout 30 incus exec hh-test -- pytest -q",
    "cd /tmp && incus exec hh-test -- ls / | head -5",
    "incus exec hh-test -- sh -c 'cd /srv && ls'",
    "incus exec hh-test -- ls -la /srv",
]


@pytest.mark.parametrize("cmd", ERLAUBT)
@pytest.mark.parametrize("kind", ["project", "specialist"])
def test_b1_zugewiesener_container_erlaubt(monkeypatch, cmd, kind):
    monkeypatch.setattr(g, "agent_type", lambda _aid: kind)
    assert g.blocked_reason(cmd, "a1", PID) is None, g.blocked_reason(cmd, "a1", PID)


GESPERRT_ZIEL = [
    "incus exec fremd -- ls /",                 # nicht zugewiesen
    "incus exec hydrahive2-stt -- ls /",        # geschützt, obwohl zugewiesen
    "incus exec hydrahive2-tts -- ls /",
    "lxc exec flowki -- ls /",
    "incus exec hh-fern -- ls /",               # anderer Node: lokales incus meint dort einen anderen Container
]


@pytest.mark.parametrize("cmd", GESPERRT_ZIEL)
def test_b2_nicht_zugewiesen_oder_geschuetzt(cmd):
    msg = g.blocked_reason(cmd, "a1", PID)
    assert msg and "zugewiesen" in msg and "Blocker" in msg


def test_b2_geschuetzte_liste_aus_env(monkeypatch):
    monkeypatch.setenv("HH_PROTECTED_CONTAINERS", "hh-test")
    assert g.blocked_reason("incus exec hh-test -- ls", "a1", PID)


def test_b2_ohne_oder_mit_fremdem_projekt_gesperrt():
    assert g.blocked_reason("incus exec hh-test -- ls /", "a1", None)
    assert g.blocked_reason("incus exec hh-test -- ls /", "a1", "anderes-projekt")


def test_b2_db_fehler_sperrt(monkeypatch):
    def boom(_pid):
        raise RuntimeError("db weg")
    monkeypatch.setattr(containers_db, "list_for_project", boom)
    assert g.blocked_reason("incus exec hh-test -- ls /", "a1", PID)


GESPERRT_FORM = [
    "incus exec $c -- ls",
    "incus exec ${c} -- ls",
    "incus exec hh-* -- ls",
    "incus exec hh-tes? -- ls",
    "incus exec $(echo hh-test) -- ls",
    "incus exec `echo hh-test` -- ls",
    "incus exec hh-test -- cat $(ls /)",        # Ersetzung führt der Host aus
    "incus exec local:hh-test -- ls",
    "incus exec --project default hh-test -- ls",
    "incus --project default exec hh-test -- ls",
    "incus exec --target n1 hh-test -- ls",
    "incus exec -- hh-test ls",
    "incus exec hh-test ls /",                  # ohne `--` liest incus weitere Optionen
    "incus exec hh-test",
    "incus exec",
    "incus run debian/12 x",
    "incus shell hh-test",
    "lxc console hh-test",
    "incus attach hh-test",
    "docker exec hh-test ls",
    "podman exec hh-test ls",
    "bash -c 'incus exec fremd -- ls'",
    "incus exec hh-test -- nsenter -t 1 -m ls",
    f"incus exec hh-test -- cat {_CFG}/llm.json",
    "incus exec hh-test -- curl https://example.org/x > /tmp/x",   # Umleitung macht der Host (C3)
    "INCUS_PROJECT=anders incus exec hh-test -- ls",    # gleichnamiger Container in anderem Incus-Projekt
    "env INCUS_REMOTE=x incus exec hh-test -- ls",
    "export INCUS_CONF=/tmp/c; incus exec hh-test -- ls",
    "LXD_DIR=/tmp/x lxc exec hh-test -- ls",
    "HOME=/tmp incus exec hh-test -- ls",                # andere Client-Konfiguration (Remotes, Aliase)
    "incus exec hh-test --project anders -- ls",        # incus liest Optionen auch nach dem Namen
    "incus exec hh-test --target n1 -- ls",
    "incus exec hh-test ls --project anders",
    "incus project switch anders; incus exec hh-test -- ls",
    "incus remote switch x && incus exec hh-test -- ls",
]


@pytest.mark.parametrize("cmd", [
    "incus project switch anders", "lxc remote switch x", "incus remote add x 10.0.0.1",
    "incus alias add exec 'exec --project x'", "cat ~/.config/incus/config.yml",
    "echo x > ~/.config/lxc/config.yml",
])
def test_b3_client_konfiguration_umlenken_gesperrt(cmd):
    """Wer Standard-Projekt/-Remote/Aliase ändert, lenkt `incus exec <name>` auf eine andere Instanz gleichen Namens."""
    assert g.blocked_reason(cmd, "a1", PID), cmd


@pytest.mark.parametrize("cmd", GESPERRT_FORM)
def test_b3_formen_gesperrt(cmd):
    assert g.blocked_reason(cmd, "a1", PID), cmd


@pytest.mark.parametrize("cmd", [
    "sudo ls", "ssh host ls", "nsenter -t 1 -m", "chroot /", f"cat {_SSH}/id_ed25519", f"ls {_CFG}/",
    "incus exec hh-test -- ls; ssh host", "incus exec hh-test -- ls && sudo bash",
])
def test_b4_bleibt_gesperrt(cmd):
    assert g.blocked_reason(cmd, "a1", PID), cmd


@pytest.mark.parametrize("cmd", ["grep -E 'incus|ssh' datei", 'echo "incus exec x"', "incus list", "incus info hh-test"])
def test_b5_fehlalarm_gegenprobe(cmd):
    assert g.blocked_reason(cmd, "a1", PID) is None


def test_master_unveraendert_frei(monkeypatch):
    monkeypatch.setattr(g, "agent_type", lambda _aid: "master")
    assert g.blocked_reason("incus exec fremd -- ls", "a1", None) is None


def test_shell_exec_reicht_project_id_durch(monkeypatch, tmp_path):
    ran = []

    class FakeLauncher:
        async def run(self, cmd, **kw):
            ran.append(cmd)
            return LaunchResult(0, "ok", "")

    monkeypatch.setattr(shell._launcher_container, "launcher_for", lambda ctx: FakeLauncher())
    ctx = ToolContext(session_id="s", agent_id="a1", user_id="till", workspace=tmp_path, project_id=PID)
    res = asyncio.run(shell._execute({"cmd": "incus exec hh-test -- ls /"}, ctx))
    assert res.success and ran == ["incus exec hh-test -- ls /"]
    ctx.project_id = None
    res = asyncio.run(shell._execute({"cmd": "incus exec hh-test -- ls /"}, ctx))
    assert res.success is False and res.metadata.get("blocked") == "guard" and len(ran) == 1


@pytest.mark.parametrize("cmd", [
    "incus exec hh-test -- bash -lc 'ssh host'",
    "incus exec hh-test -- bash -ic 'pkexec id'",
    "incus exec hh-test -- sh -ec 'incus exec hydrahive2-stt -- id'",
    "incus exec hh-test -- bash --login -c 'ssh host'",
    "incus exec hh-test -- bash -o pipefail -c 'chroot / id'",
    "bash -lc 'ssh host'",                                   # dieselbe Lücke direkt auf dem Host (Review #884)
    "sh -xc 'sudo id'",
    "env bash -lc 'incus exec fremd -- ls'",
])
def test_gebuendelte_shell_optionen_werden_geprueft(cmd):
    assert g.blocked_reason(cmd, "a1", PID), cmd


@pytest.mark.parametrize("cmd", ["incus exec hh-test -- bash -lc 'make test'", "bash -lc 'pytest -q'",
                                 "incus exec hh-test -- bash -lc 'incus exec hh-test -- ls'"])
def test_gebuendelte_shell_optionen_harmlos_erlaubt(cmd):
    assert g.blocked_reason(cmd, "a1", PID) is None, g.blocked_reason(cmd, "a1", PID)
