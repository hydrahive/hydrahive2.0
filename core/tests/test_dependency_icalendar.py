"""icalendar ist Kern-Abhängigkeit (Till 29.11.2026, Modul „familie“, Zieldokument hydrahive2-modules/ziele/familie-kalender.md).

Das Modul liest und schreibt .ics-Dateien (Import, Export, Abholen von Google/Apple über deren iCal-Adressen).
Module bringen keine eigenen Python-Pakete mit – deshalb im Kern, damit jedes Update es pflegt.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_icalendar_steht_mit_deckel_in_den_abhaengigkeiten() -> None:
    text = PYPROJECT.read_text()
    assert re.search(r'^\s*"icalendar>=7\.3,<8",', text, re.M), "icalendar fehlt oder ohne Versionsdeckel"


def test_icalendar_rundlauf_mit_zeitzone_und_wiederholung() -> None:
    """Wie im Modul: Termin mit Berliner Zeit über die Sommerzeit-Grenze und RRULE schreiben und wieder lesen."""
    from icalendar import Calendar, Event

    cal = Calendar()
    cal.add("prodid", "-//HydraHive//Familie//DE")
    cal.add("version", "2.0")
    ev = Event()
    ev.add("uid", "test-1@hydrahive")
    ev.add("summary", "Augenarzt Oma")
    ev.add("dtstart", datetime(2026, 3, 28, 23, 0, tzinfo=ZoneInfo("Europe/Berlin")))
    ev.add("rrule", {"freq": "weekly", "count": 3})
    cal.add_component(ev)

    back = Calendar.from_ical(cal.to_ical())
    (e,) = back.walk("VEVENT")
    assert str(e["summary"]) == "Augenarzt Oma"
    start = e.decoded("dtstart")
    assert start.tzinfo is not None and start.hour == 23 and start.day == 28
    assert e["rrule"]["FREQ"] == ["WEEKLY"] and e["rrule"]["COUNT"] == [3]
