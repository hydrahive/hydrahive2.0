"""Browser-Erweiterung E1, Aufgabe 1: Kopplungs-Codes (einmalig, befristet, nur als Digest gespeichert)."""
from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

import pytest

from hydrahive.browser import pairing
from hydrahive.db.connection import db
from tests._own_rows import only_own_rows


@pytest.fixture
def codes(client):
    with only_own_rows("browser_pairing_codes"):
        yield


def test_code_einmal_einloesbar(codes):
    created = pairing.create_code(user_id="u-1")
    redeemed = pairing.redeem_code(created.code, device_name="Chrome auf Linux")
    assert redeemed.user_id == "u-1" and redeemed.device_name == "Chrome auf Linux"
    with pytest.raises(pairing.PairingError) as err:
        pairing.redeem_code(created.code, device_name="Chrome auf Linux")
    assert err.value.code == "pairing_code_invalid"


def test_gegenprobe_ohne_verbrauch_waere_zweites_einloesen_moeglich(codes, monkeypatch):
    """Ohne `consumed_at` zu setzen würde der Code zweimal gelten – der Test oben ist also aussagekräftig."""
    monkeypatch.setattr(pairing, "_mark_consumed", lambda conn, code_id, now: None)
    created = pairing.create_code(user_id="u-1")
    pairing.redeem_code(created.code, device_name="A")
    assert pairing.redeem_code(created.code, device_name="B").user_id == "u-1"


def test_abgelaufen_abgelehnt(codes, monkeypatch):
    created = pairing.create_code(user_id="u-1", ttl_seconds=30)
    later = datetime.now(UTC) + timedelta(seconds=31)
    monkeypatch.setattr(pairing, "_utcnow", lambda: later)
    with pytest.raises(pairing.PairingError):
        pairing.redeem_code(created.code, device_name="A")


def test_gegenprobe_vor_ablauf_geht_es(codes, monkeypatch):
    created = pairing.create_code(user_id="u-1", ttl_seconds=30)
    soon = datetime.now(UTC) + timedelta(seconds=20)
    monkeypatch.setattr(pairing, "_utcnow", lambda: soon)
    assert pairing.redeem_code(created.code, device_name="A").user_id == "u-1"


@pytest.mark.parametrize("ttl", [29, 3601, 0, -5])
def test_ttl_grenzen(codes, ttl):
    with pytest.raises(ValueError):
        pairing.create_code(user_id="u-1", ttl_seconds=ttl)


@pytest.mark.parametrize("ttl", [30, 600, 3600])
def test_ttl_grenzen_gueltig(codes, ttl):
    assert pairing.create_code(user_id="u-1", ttl_seconds=ttl).expires_at


def test_code_nicht_im_klartext(codes):
    created = pairing.create_code(user_id="u-1")
    with db() as conn:
        row = conn.execute("SELECT * FROM browser_pairing_codes WHERE code_id = ?", (created.code_id,)).fetchone()
    assert created.code not in "|".join(str(v) for v in tuple(row))
    assert len(row["code_hmac"]) == 64 and row["user_id"] == "u-1" and row["consumed_at"] is None


def test_leerzeichen_und_zeilenumbruch_getrimmt(codes):
    created = pairing.create_code(user_id="u-1")
    assert pairing.redeem_code(f"  {created.code}\r\n", device_name="A").user_id == "u-1"


@pytest.mark.parametrize("bad", ["", "kurz", "x" * 200, "ä" * 40, "A" * 31, "   ", "a b c" * 10])
def test_ungueltige_codes_gleicher_fehler(codes, bad):
    with pytest.raises(pairing.PairingError) as err:
        pairing.redeem_code(bad, device_name="A")
    assert err.value.code == "pairing_code_invalid"


def test_nicht_string_gleicher_fehler(codes):
    with pytest.raises(pairing.PairingError):
        pairing.redeem_code(None, device_name="A")  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["", "   ", "x" * 65, "a\x00b", "zeile\numbruch"])
def test_geraetename_ungueltig(codes, name):
    created = pairing.create_code(user_id="u-1")
    with pytest.raises(ValueError):
        pairing.redeem_code(created.code, device_name=name)
    # Fehler beim Gerätenamen verbraucht den Code nicht
    assert pairing.redeem_code(created.code, device_name="ok").user_id == "u-1"


def test_zwei_gleichzeitig_nur_einer(codes):
    created = pairing.create_code(user_id="u-1")
    barrier = threading.Barrier(2)
    results: list[object] = []

    def worker(name: str) -> None:
        barrier.wait()
        try:
            results.append(pairing.redeem_code(created.code, device_name=name))
        except pairing.PairingError as e:
            results.append(e)

    threads = [threading.Thread(target=worker, args=(f"Gerät {i}",)) for i in range(2)]
    [t.start() for t in threads]
    [t.join(10) for t in threads]
    assert len(results) == 2
    assert sum(isinstance(r, pairing.RedeemedCode) for r in results) == 1
    assert sum(isinstance(r, pairing.PairingError) for r in results) == 1


def test_viele_gleichzeitig_genau_einer(codes):
    created = pairing.create_code(user_id="u-1")
    barrier = threading.Barrier(6)
    ok: list[int] = []

    def worker(i: int) -> None:
        barrier.wait()
        try:
            pairing.redeem_code(created.code, device_name=f"G{i}")
            ok.append(i)
        except pairing.PairingError:
            pass

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    [t.start() for t in threads]
    [t.join(15) for t in threads]
    assert len(ok) == 1


def test_alte_codes_werden_nach_7_tagen_beim_anlegen_geloescht(codes):
    old = pairing.create_code(user_id="u-1")
    recent = pairing.create_code(user_id="u-1")
    long_ago = (datetime.now(UTC) - timedelta(days=8)).isoformat().replace("+00:00", "Z")
    two_days = (datetime.now(UTC) - timedelta(days=2)).isoformat().replace("+00:00", "Z")
    with db() as conn:
        conn.execute("UPDATE browser_pairing_codes SET expires_at = ? WHERE code_id = ?", (long_ago, old.code_id))
        conn.execute("UPDATE browser_pairing_codes SET expires_at = ? WHERE code_id = ?", (two_days, recent.code_id))
    pairing.create_code(user_id="u-1")
    with db() as conn:
        ids = {r[0] for r in conn.execute("SELECT code_id FROM browser_pairing_codes")}
    assert old.code_id not in ids and recent.code_id in ids


def test_codes_sind_verschieden_und_lang_genug(codes):
    a, b = pairing.create_code(user_id="u-1"), pairing.create_code(user_id="u-1")
    assert a.code != b.code and len(a.code) >= 32 and a.code.isascii()


def _row(code_id_of_code: str) -> dict:
    with db() as conn:
        r = conn.execute("SELECT code_id, consumed_at FROM browser_pairing_codes WHERE code_hmac = ?", (pairing.code_digest(code_id_of_code),)).fetchone()
    return dict(r)


def _now() -> str:
    return pairing._stamp(pairing._utcnow())


def test_mark_consumed_zweite_schicht_lehnt_verbrauchten_code_allein_ab(codes):
    """Schicht 2 (UPDATE-Bedingung) schützt auch ohne die Prüfung im SELECT von redeem_code."""
    created = pairing.create_code(user_id="u-1")
    pairing.redeem_code(created.code, device_name="A")
    with db(immediate=True) as conn, pytest.raises(pairing.PairingError):
        pairing._mark_consumed(conn, _row(created.code)["code_id"], _now())


def test_mark_consumed_zweite_schicht_lehnt_abgelaufenen_code_allein_ab(codes):
    created = pairing.create_code(user_id="u-1", ttl_seconds=30)
    later = pairing._stamp(datetime.now(UTC) + timedelta(seconds=31))
    with db(immediate=True) as conn, pytest.raises(pairing.PairingError):
        pairing._mark_consumed(conn, _row(created.code)["code_id"], later)


def test_select_schicht_lehnt_verbrauchten_code_allein_ab(codes, monkeypatch):
    """Schicht 1 (Prüfung in redeem_code) schützt auch, wenn Schicht 2 nichts mehr tut."""
    monkeypatch.setattr(pairing, "_mark_consumed", lambda conn, code_id, now: None)
    created = pairing.create_code(user_id="u-1")
    with db() as conn:
        conn.execute("UPDATE browser_pairing_codes SET consumed_at = ? WHERE code_hmac = ?", (_now(), pairing.code_digest(created.code)))
    with pytest.raises(pairing.PairingError):
        pairing.redeem_code(created.code, device_name="A")


def test_select_schicht_lehnt_abgelaufenen_code_allein_ab(codes, monkeypatch):
    monkeypatch.setattr(pairing, "_mark_consumed", lambda conn, code_id, now: None)
    created = pairing.create_code(user_id="u-1", ttl_seconds=30)
    later = datetime.now(UTC) + timedelta(seconds=31)
    monkeypatch.setattr(pairing, "_utcnow", lambda: later)
    with pytest.raises(pairing.PairingError):
        pairing.redeem_code(created.code, device_name="A")
