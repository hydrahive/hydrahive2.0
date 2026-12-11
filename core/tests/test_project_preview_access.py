"""Zugang zur Testseite: privat/öffentlich + Durchreiche-Port (ziele/testbetrieb-projektagenten.md E2)."""
from __future__ import annotations

import pytest

from hydrahive.projects import preview_access


@pytest.fixture(autouse=True)
def _clean_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("HH_CONFIG_DIR", str(tmp_path))


def test_standard_ist_privat():
    assert preview_access.preview_access() == preview_access.ACCESS_PRIVATE


def test_standard_port_8445():
    assert preview_access.preview_proxy_port() == 8445


def test_override_setzt_oeffentlich(monkeypatch, tmp_path):
    from hydrahive.settings import overrides
    overrides.set_override("preview_public", "1")
    assert preview_access.preview_access() == preview_access.ACCESS_PUBLIC


def test_ungueltiger_wert_faellt_auf_privat_zurueck():
    from hydrahive.settings import overrides
    overrides.set_override("preview_public", "irgendwas")
    assert preview_access.preview_access() == preview_access.ACCESS_PRIVATE


def test_aus_ist_privat():
    from hydrahive.settings import overrides
    overrides.set_override("preview_public", "0")
    assert preview_access.preview_access() == preview_access.ACCESS_PRIVATE


def test_port_aus_umgebung(monkeypatch):
    monkeypatch.setenv("HH_PREVIEW_PROXY_PORT", "8443")
    assert preview_access.preview_proxy_port() == 8443
    for kaputt in ("abc", "70000", "80"):
        monkeypatch.setenv("HH_PREVIEW_PROXY_PORT", kaputt)
        assert preview_access.preview_proxy_port() == 8445


@pytest.mark.parametrize("addr", ["127.0.0.1", "10.1.2.3", "192.168.1.5", "100.64.0.1", "::1", "fd7a:115c:a1e0::1"])
def test_heimnetz_adressen_erkannt(addr):
    assert preview_access.is_home_address(addr) is True


@pytest.mark.parametrize("addr", ["8.8.8.8", "203.0.113.5", "2001:db8::1", "nicht-eine-ip", ""])
def test_fremde_adressen_abgelehnt(addr):
    assert preview_access.is_home_address(addr) is False


def test_browser_reachable_privat_nur_heimnetz():
    assert preview_access.browser_reachable("127.0.0.1") is True
    assert preview_access.browser_reachable("8.8.8.8") is False


def test_browser_reachable_oeffentlich_immer_wahr(monkeypatch, tmp_path):
    from hydrahive.settings import overrides
    overrides.set_override("preview_public", "1")
    assert preview_access.browser_reachable("8.8.8.8") is True
    assert preview_access.browser_reachable("127.0.0.1") is True


def test_heimnetz_liste_gleich_im_nginx_skript():
    """nginx (geo) und Backend (Status browser_reachable) nutzen dieselben Bereiche."""
    import re
    from pathlib import Path
    lib = (Path(__file__).resolve().parents[2] / "installer/lib/nginx-project-preview.sh").read_text()
    nets = re.search(r'^HH_PREVIEW_HOME_NETS="([^"]+)"', lib, re.M).group(1).split()
    assert tuple(nets) == preview_access.HOME_NETS


@pytest.mark.parametrize("home, peer, erwartet", [
    ("1", "127.0.0.1", True), ("1", "192.168.1.10", True),      # nginx auf diesem Rechner / im LAN
    ("0", "127.0.0.1", False), (None, "127.0.0.1", False),       # fremdes Netz bzw. Kopfzeile fehlt
    ("1", "203.0.113.5", False), ("1", "testclient", False),     # direkter Absender aus dem Internet (Review #904 B1)
])
def test_gate_privat(home, peer, erwartet):
    assert preview_access.gate_allows(home, peer) is erwartet


def test_gate_oeffentlich_immer():
    from hydrahive.settings import overrides
    overrides.set_override("preview_public", "1")
    assert preview_access.gate_allows(None, "203.0.113.5") is True


def test_drosselung_ipv6_je_56():
    from hydrahive.api.routes.projects_preview import _rate_key
    assert _rate_key("2001:db8:0:1::5") == _rate_key("2001:db8:0:ff::9")
    assert _rate_key("2001:db8:1:0::5") != _rate_key("2001:db8:0:0::5")
    assert _rate_key("203.0.113.5") == "project-preview:203.0.113.5"
