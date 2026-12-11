"""E1 (hydrahive2-modules/ziele/testbetrieb-projektagenten.md): incus-Allowlist statt Denylist.

T01 Sicherheitsloch zu: `incus launch -c security.privileged=true`, `incus config set/device add`
(auch fremd), `incus file push` in fremde Container, `docker cp` – vor dem Fix lieferte `check_text`
ERLAUBT (siehe Entwicklungsbericht LuckyDevs 11.12.2026, main d386de62).
T02 Zugewiesener, unprivilegierter Container: `exec` (inkl. Installieren), `file push|pull`,
`start|stop|info` erlaubt; privilegiert/geschützt/fremd gesperrt (beide Richtungen).
T03 siehe test_shell_description_aus_derselben_regel.py.
"""
from __future__ import annotations

import pytest

from hydrahive.containers import db as containers_db
from hydrahive.containers.models import Container
from hydrahive.tools import _container_safety
from hydrahive.tools import _shell_guard as g

PID = "proj-1"


def _ct(name: str, node: str = "local") -> Container:
    return Container(container_id=f"id-{name}", owner="till", name=name, image="debian/12", network_mode="nat",
                     desired_state="running", actual_state="running", created_at="", updated_at="", project_id=PID,
                     node_id=node)


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    assigned = {PID: [_ct("hh-test"), _ct("hh-priv")]}
    monkeypatch.setattr(containers_db, "list_for_project", lambda pid: assigned.get(pid, []))
    monkeypatch.delenv("HH_PROTECTED_CONTAINERS", raising=False)
    monkeypatch.setattr(g, "agent_type", lambda _aid: "project")
    # hh-test: sauber (kein privileged, keine Host-Disk). hh-priv: unsicher (zugewiesen, aber gesperrt).
    monkeypatch.setattr(_container_safety, "is_unsafe", lambda name: name == "hh-priv")


# --- T01: Sicherheitsloch -----------------------------------------------------------------------

SICHERHEITSLOCH = [
    "incus launch images:ubuntu/24.04 t -c security.privileged=true",
    "incus launch images:ubuntu/24.04 hh-test -c security.privileged=true",
    "incus config set fremd security.privileged true",
    "incus config set hh-test security.privileged true",        # auch am EIGENEN Container gesperrt
    "incus config device add fremd r disk source=/ path=/h",
    "incus config device add hh-test r disk source=/ path=/h",  # auch am eigenen Container gesperrt
    "incus file push x luckydevs-dev/srv/",                     # fremder Container, keine Zuweisungsprüfung vorher
    "docker cp a web:/x",
    "docker cp web:/x a",
    "incus delete hh-test",
    "incus copy hh-test x",
    "incus init debian/12 x",
    "lxc config edit hh-test",
    "incus profile set default x",
    "incus storage create pool1 dir",
    "incus network create br1",
    "incus config device remove hh-test eth0",
    "incus config unset hh-test security.privileged",
]


@pytest.mark.parametrize("cmd", SICHERHEITSLOCH)
def test_t01_sicherheitsloch_geschlossen(cmd):
    assert g.blocked_reason(cmd, "a1", PID), cmd


# --- T02: Allowlist am zugewiesenen, unprivilegierten Container --------------------------------

ERLAUBT_AM_EIGENEN_CONTAINER = [
    "incus exec hh-test -- apt-get install -y nginx",
    "incus file push lokal.txt hh-test/srv/x",
    "incus file pull hh-test/srv/x .",
    "incus start hh-test",
    "incus stop hh-test",
    "incus restart hh-test",
    "incus info hh-test",
    "incus list",
    "incus config show hh-test",
]


@pytest.mark.parametrize("cmd", ERLAUBT_AM_EIGENEN_CONTAINER)
def test_t02_eigener_unprivilegierter_container_erlaubt(cmd):
    assert g.blocked_reason(cmd, "a1", PID) is None, g.blocked_reason(cmd, "a1", PID)


GESPERRT_PRIVILEGIERT_GESCHUETZT_FREMD = [
    "incus exec hh-priv -- ls",                 # zugewiesen, aber privilegiert/Host-Disk
    "incus file push x hh-priv/srv/",
    "incus info hh-priv",
    "incus start hh-priv",
    "incus config show hh-priv",
    "incus exec fremd -- ls",                   # nicht zugewiesen
    "incus file push x fremd/srv/",
    "incus info fremd",
    "incus start fremd",
    "incus config show fremd",
]


@pytest.mark.parametrize("cmd", GESPERRT_PRIVILEGIERT_GESCHUETZT_FREMD)
def test_t02_privilegiert_oder_fremd_gesperrt(cmd):
    assert g.blocked_reason(cmd, "a1", PID), cmd


def test_t02_ohne_projekt_gesperrt():
    """Fail-closed: ohne project_id kein Ziel – `list` bleibt frei (listet nur Namen/Status)."""
    assert g.blocked_reason("incus exec hh-test -- ls", "a1", None)
    assert g.blocked_reason("incus info hh-test", "a1", None)
    assert g.blocked_reason("incus list", "a1", None) is None


def test_master_bleibt_frei(monkeypatch):
    monkeypatch.setattr(g, "agent_type", lambda _aid: "master")
    for cmd in [*SICHERHEITSLOCH, "incus exec fremd -- ls"]:
        assert g.blocked_reason(cmd, "a1", None) is None, cmd


@pytest.mark.parametrize("cmd", [
    "incus stop hh-test fremd --force", "incus restart hh-test hh-nas", "incus start hh-test hh-priv",
    "incus config show hh-test fremd", "incus info hh-test fremd",
    "incus list --all-projects --format json", "incus list -c n,config", "incus list flowki",
])
def test_review_903_mehrere_ziele_und_list_mit_argumenten_gesperrt(cmd):
    """Security-Review #903 B2 (nur erstes Ziel geprüft) und B4 (list gibt expanded_config aller Container aus)."""
    assert g.check_text(cmd, PID) is not None
