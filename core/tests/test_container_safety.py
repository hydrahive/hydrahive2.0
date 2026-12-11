"""Live-Sicherheitsprüfung eines incus-Containers (ziele/testbetrieb-projektagenten.md E1).

`incus config show --expanded` wird gemockt – keine echte incus-Abhängigkeit.
"""
from __future__ import annotations

import subprocess

import pytest

from hydrahive.tools import _container_safety as cs


def _fake(monkeypatch, stdout: str = "", rc: int = 0, seen: list | None = None):
    monkeypatch.setattr(cs.shutil, "which", lambda _n: "/usr/bin/incus")

    def run(args, **_kw):
        if seen is not None:
            seen.append(args)
        return subprocess.CompletedProcess(args, rc, stdout=stdout, stderr="")

    monkeypatch.setattr(cs.subprocess, "run", run)


SAUBER = """
config:
  image.os: Ubuntu
devices:
  root:
    path: /
    pool: default
    type: disk
  eth0:
    type: nic
    network: incusbr0
"""


def test_sauberer_container_ist_sicher_und_nutzt_expanded(monkeypatch):
    seen: list = []
    _fake(monkeypatch, SAUBER, seen=seen)
    assert cs.is_unsafe("ct") is False
    assert "--expanded" in seen[0] and seen[0][-1] == "ct"


def test_privilegiert_ist_unsicher(monkeypatch):
    _fake(monkeypatch, "config:\n  security.privileged: \"true\"\ndevices: {}\n")
    assert cs.is_unsafe("ct") is True


def test_host_pfad_durchgereicht_ist_unsicher(monkeypatch):
    _fake(monkeypatch, SAUBER + "  h:\n    type: disk\n    source: /\n    path: /h\n")
    assert cs.is_unsafe("ct") is True


def test_storage_volume_mit_pool_ist_sicher(monkeypatch):
    _fake(monkeypatch, SAUBER + "  daten:\n    type: disk\n    pool: default\n    source: daten-vol\n    path: /data\n")
    assert cs.is_unsafe("ct") is False


@pytest.mark.parametrize("stdout,rc", [("", 1), ("config: [kaputt", 0), ("- liste", 0)])
def test_fehler_gelten_als_unsicher(monkeypatch, stdout, rc):
    _fake(monkeypatch, stdout, rc=rc)
    assert cs.is_unsafe("ct") is True


def test_ohne_incus_unsicher(monkeypatch):
    monkeypatch.setattr(cs.shutil, "which", lambda _n: None)
    assert cs.is_unsafe("ct") is True


@pytest.mark.parametrize("extra", [
    "  b:\n    type: unix-block\n    source: /dev/sda\n",
    "  p:\n    type: proxy\n    listen: tcp:0.0.0.0:1\n    connect: unix:/run/x.sock\n",
    "  g:\n    type: gpu\n",
    "  u:\n    type: usb\n",
])
def test_host_geraete_sind_unsicher(monkeypatch, extra):
    """Security-Review #903 B3: nur nic und disk-mit-pool sind erlaubt."""
    _fake(monkeypatch, SAUBER + extra)
    assert cs.is_unsafe("ct") is True


@pytest.mark.parametrize("key", ["raw.lxc", "raw.idmap", "raw.apparmor"])
def test_raw_einstellungen_sind_unsicher(monkeypatch, key):
    _fake(monkeypatch, SAUBER.replace("  image.os: Ubuntu", f"  image.os: Ubuntu\n  {key}: x"))
    assert cs.is_unsafe("ct") is True


def test_nesting_unprivilegiert_ist_sicher(monkeypatch):
    """containers/incus_client.py setzt security.nesting=true für jeden Container – das bleibt erlaubt."""
    _fake(monkeypatch, SAUBER.replace("  image.os: Ubuntu", "  image.os: Ubuntu\n  security.nesting: \"true\""))
    assert cs.is_unsafe("ct") is False
