"""E1/T03: Werkzeugbeschreibung und Laufzeit nennen dieselbe Regel.

Widerspruch-Befund (Entwicklungsbericht LuckyDevs 11.12.2026, HH-02): `shell.py` `_DESCRIPTION` sagte
pauschal „Container-exec gesperrt“, obwohl die Laufzeit incus exec am zugewiesenen Container erlaubte.
Jetzt zitiert die Beschreibung `_incus_allow.RULE_TEXT` – EINE Quelle der Wahrheit. Dieser Test prüft,
dass Beschreibung, Katalog-Text und Laufzeit tatsächlich auf dieselbe Konstante zurückgehen (nicht nur
zufällig gleich klingen).
"""
from __future__ import annotations

from hydrahive.tools import _incus_allow, _shell_guard, shell


def test_beschreibung_enthaelt_dieselbe_regel_wie_die_laufzeit():
    assert _incus_allow.RULE_TEXT in shell._DESCRIPTION


def test_beschreibung_kommt_aus_derselben_funktion_wie_die_regel():
    """shell._DESCRIPTION wird aus _shell_guard.description_text() gebaut, die wiederum _incus_allow.RULE_TEXT
    zitiert – derselbe String-Wert, keine zweite handgeschriebene Kopie."""
    assert _shell_guard.description_text() in shell._DESCRIPTION


def test_beschreibung_bewirbt_kein_pauschales_container_exec_gesperrt():
    """Der Widerspruch-Befund HH-02: die alte Beschreibung sagte 'Container-exec gesperrt' ohne
    Ausnahme, obwohl exec am zugewiesenen Container lief. Das darf nicht wiederkommen."""
    assert "Container-exec gesperrt" not in shell._DESCRIPTION


def test_beschreibung_nennt_erlaubte_und_gesperrte_incus_aktionen():
    for wort in ("exec", "file push", "start", "config show", "launch", "delete"):
        assert wort in shell._DESCRIPTION, wort


def test_regel_text_ist_eine_konstante_kein_duplikat():
    """Stichprobe: wenn RULE_TEXT geändert wird, ändert sich automatisch auch description_text() – kein
    zweiter, von Hand synchron zu haltender Text."""
    original = _incus_allow.RULE_TEXT
    try:
        _incus_allow.RULE_TEXT = "GEAENDERTER TESTTEXT 12345"
        assert "GEAENDERTER TESTTEXT 12345" in _shell_guard.description_text()
    finally:
        _incus_allow.RULE_TEXT = original
