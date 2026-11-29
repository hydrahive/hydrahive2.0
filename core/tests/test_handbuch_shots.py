"""Screenshot-Skript fürs Handbuch (docs/specs/handbuch-screenshots.md §3.2, Etappe S3a: F1–F5).

Alles ohne Browser und ohne Netz: Parser, Fehlerfälle, Datenschutz-Prüfung, Zielpfade, Größenregel, Ablauf mit Fake-Fotograf.
Der Playwright-Teil ist dünn und wird erst beim echten Lauf geladen.
"""
from __future__ import annotations

import base64
import importlib.util
import io
import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
HB = REPO / "scripts" / "handbuch"
URL = "http://10.9.8.7:8001"
ENV = {"HH_HANDBUCH_URL": URL, "HH_HANDBUCH_SHOT_USER": "schneewittchen", "HH_HANDBUCH_SHOT_PW": "nur-im-test-geheim"}


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod                       # @dataclass im geladenen Modul braucht den Eintrag (Python 3.14)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(path.parent))
    return mod


@pytest.fixture
def shots():
    return _load(HB / "shots.py", "hb_shots")


@pytest.fixture
def daten():
    return json.loads((HB / "daten.json").read_text(encoding="utf-8"))


def _artikel(tmp_path, shots, text, name="memory.md", kind="core"):
    if kind == "core":
        d = tmp_path / "frontend/src/i18n/help/de"
    else:
        d = tmp_path / "mods" / kind / "frontend/help/de"
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(text, encoding="utf-8")
    return p


def _parse(shots, tmp_path, text, **kw):
    p = _artikel(tmp_path, shots, text, **kw)
    return shots.parse_article(p, f"core:{p.stem}", p.parent / "bilder")


# --- F1: Parser ---------------------------------------------------------------------------------------------------

def test_f1_einfache_anweisung(shots, tmp_path):
    (a,) = _parse(shots, tmp_path, '# Gedächtnis\n\nText\n<!-- shot: /memory | name=gedaechtnis-start -->\n')
    assert (a.pfad, a.name, a.zeile, a.schritte) == ("/memory", "gedaechtnis-start", 4, ())


def test_f1_schritte_klick_warte_breite_in_reihenfolge(shots, tmp_path):
    (a,) = _parse(shots, tmp_path,
                  '<!-- shot: /memory | klick "Kristalle" | warte 800 | breite 1200 | klick "Neu anlegen" | name=x-y -->')
    assert a.schritte == (("klick", "Kristalle"), ("warte", 800), ("breite", 1200), ("klick", "Neu anlegen"))


def test_f1_klick_enthaelt_fuer_listeneintraege(shots, tmp_path):
    """Probelauf 29.11.: Listeneinträge haben Name + Untertitel (z. B. Agent + ID) – genauer Text passt nie."""
    (a,) = _parse(shots, tmp_path, '<!-- shot: /memory | klick-enthaelt "Spiegelfrage" | klick "Kristalle" | name=a -->')
    assert a.schritte == (("klick-enthaelt", "Spiegelfrage"), ("klick", "Kristalle"))


def test_f1_senkrechter_strich_im_klicktext_ist_erlaubt(shots, tmp_path):
    (a,) = _parse(shots, tmp_path, '<!-- shot: /x | klick "Tag | Nacht" | name=a -->')
    assert a.schritte == (("klick", "Tag | Nacht"),)


def test_f1_mehrere_anweisungen_und_zeilennummern_und_fremde_kommentare(shots, tmp_path):
    text = '<!-- nur ein Kommentar -->\n<!-- shot: /a | name=eins -->\nText\n\n<!--shot:/b|name=zwei-->\n'
    got = _parse(shots, tmp_path, text)
    assert [(g.name, g.pfad, g.zeile) for g in got] == [("eins", "/a", 2), ("zwei", "/b", 5)]


def test_f1_artikel_ohne_anweisung_liefert_nichts(shots, tmp_path):
    assert _parse(shots, tmp_path, "# Nur Text\n\nkein Bild\n") == []


# --- F1: Fehlerfälle mit Artikel, Zeile, Schritt -----------------------------------------------------------------

@pytest.mark.parametrize("anw,schritt", [
    ('/memory | blinzeln | name=a', "blinzeln"),
    ('/memory | klick Kristalle | name=a', "klick Kristalle"),
    ('/memory | klick "" | name=a', 'klick ""'),
    ('/memory | warte lang | name=a', "warte lang"),
    ('/memory | warte 99999 | name=a', "warte 99999"),
    ('/memory | breite 100 | name=a', "breite 100"),
    ('/memory | breite 9000 | name=a', "breite 9000"),
    ('/memory | breite 800 | breite 900 | name=a', "breite 900"),
    ('/memory | name=../boese', "name=../boese"),
    ('/memory | name=Gross', "name=Gross"),
    ('/memory | name=a | name=b', "name=b"),
])
def test_f1_fehler_nennt_artikel_zeile_und_schritt(shots, tmp_path, anw, schritt):
    with pytest.raises(shots.ShotError) as e:
        _parse(shots, tmp_path, f"Zeile eins\n<!-- shot: {anw} -->\n")
    msg = str(e.value)
    assert "memory.md" in msg and "Zeile 2" in msg and schritt in msg


@pytest.mark.parametrize("anw", ["name=a", "| name=a", "memory | name=a", "http://boese.example/ | name=a",
                                 "//boese.example/x | name=a", "/../etc | name=a", "/a?b=1 | name=a", "/a b | name=a"])
def test_f1_pfad_muss_ein_app_pfad_sein(shots, tmp_path, anw):
    with pytest.raises(shots.ShotError) as e:
        _parse(shots, tmp_path, f"<!-- shot: {anw} -->")
    assert "Zeile 1" in str(e.value) and "Pfad" in str(e.value)


def test_f1_name_fehlt(shots, tmp_path):
    with pytest.raises(shots.ShotError) as e:
        _parse(shots, tmp_path, "<!-- shot: /memory | warte 100 -->")
    assert "name=" in str(e.value) and "Zeile 1" in str(e.value)


def test_f1_offenes_anfuehrungszeichen(shots, tmp_path):
    with pytest.raises(shots.ShotError) as e:
        _parse(shots, tmp_path, '<!-- shot: /memory | klick "Kristalle | name=a -->')
    assert "Anführungszeichen" in str(e.value)


def test_f1_doppelter_name_im_selben_bilderordner(shots, tmp_path):
    core = tmp_path
    _artikel(core, shots, "<!-- shot: /a | name=gleich -->", "memory.md")
    _artikel(core, shots, "<!-- shot: /b | name=gleich -->", "chat.md")
    with pytest.raises(shots.ShotError) as e:
        shots.collect(core, None)
    assert "gleich" in str(e.value) and "mehrfach" in str(e.value)


def test_f1_gleicher_name_in_kern_und_modul_ist_erlaubt(shots, tmp_path):
    _artikel(tmp_path, shots, "<!-- shot: /a | name=start -->", "memory.md")
    _artikel(tmp_path, shots, "<!-- shot: /b | name=start -->", "haushaltsbuch.md", kind="haushaltsbuch")
    got = shots.collect(tmp_path, tmp_path / "mods")
    assert len(got) == 2


# --- F1/F5: Zielpfade und Artikelsuche -----------------------------------------------------------------------------

def test_f5_zielpfad_kern_und_modul(shots, tmp_path):
    _artikel(tmp_path, shots, "<!-- shot: /memory | name=gedaechtnis-start -->", "memory.md")
    _artikel(tmp_path, shots, "<!-- shot: /haushaltsbuch | name=buchungen -->", "haushaltsbuch.md", kind="haushaltsbuch")
    kern, modul = shots.collect(tmp_path, tmp_path / "mods")
    assert shots.target(kern) == tmp_path / "frontend/src/i18n/help/de/bilder/gedaechtnis-start.webp"
    assert shots.target(modul) == tmp_path / "mods/haushaltsbuch/frontend/help/de/bilder/buchungen.webp"


def test_f5_collect_ohne_modulordner_und_sortiert(shots, tmp_path):
    _artikel(tmp_path, shots, "<!-- shot: /b | name=zwei -->", "zebra.md")
    _artikel(tmp_path, shots, "<!-- shot: /a | name=eins -->", "affe.md")
    assert [i.name for i in shots.collect(tmp_path, None)] == ["eins", "zwei"]
    assert shots.collect(tmp_path, tmp_path / "gibt-es-nicht")[0].name == "eins"


def test_f5_nur_filtert_nach_artikelname(shots, tmp_path):
    _artikel(tmp_path, shots, "<!-- shot: /a | name=eins -->", "memory.md")
    _artikel(tmp_path, shots, "<!-- shot: /b | name=zwei -->", "chat.md")
    assert [i.name for i in shots.collect(tmp_path, None, nur=["chat"])] == ["zwei"]
    with pytest.raises(shots.ShotError) as e:
        shots.collect(tmp_path, None, nur=["gibt-es-nicht"])
    assert "gibt-es-nicht" in str(e.value)


# --- F3: neutraler Hostname -----------------------------------------------------------------------------------------

def test_f3_regel_und_neutrale_adresse(shots):
    base, rule = shots.neutral_target("http://10.9.8.7:8001/")
    assert rule == "MAP hydrahive.local 10.9.8.7" and base == "http://hydrahive.local:8001"
    base, rule = shots.neutral_target("https://10.9.8.7")
    assert rule == "MAP hydrahive.local 10.9.8.7" and base == "https://hydrahive.local"


def test_f3_hostname_wird_aufgeloest_und_nie_in_die_adresse_uebernommen(shots):
    base, rule = shots.neutral_target("https://handbuch.invalid", resolver=lambda h: "10.1.2.3")
    assert rule == "MAP hydrahive.local 10.1.2.3" and "invalid" not in base


@pytest.mark.parametrize("url", ["", "ftp://10.0.0.1", "file:///etc/passwd", "10.0.0.1:8000", "http://"])
def test_f3_ungueltige_url(shots, url):
    with pytest.raises(shots.ShotError):
        shots.neutral_target(url)


# --- F2: Anmeldung ---------------------------------------------------------------------------------------------------

def test_f2_init_script_setzt_hh_auth_im_zustand_format(shots):
    js = shots.auth_script("tok-123", "schneewittchen", "admin")
    assert js.startswith("sessionStorage.setItem(")
    arg = js.split("sessionStorage.setItem(", 1)[1].rsplit(")", 1)[0]
    key, value = json.loads("[" + arg + "]")
    assert key == "hh-auth"
    assert json.loads(value) == {"state": {"token": "tok-123", "username": "schneewittchen", "role": "admin"}, "version": 0}


def test_f2_init_script_ist_gegen_einschleusen_geschuetzt(shots):
    js = shots.auth_script('x");alert(1);("', "u", "admin")
    arg = js.split("sessionStorage.setItem(", 1)[1].rsplit(")", 1)[0]
    key, value = json.loads("[" + arg + "]")                                   # bleibt gültiges JSON
    assert json.loads(value)["state"]["token"] == 'x");alert(1);("'


def test_f2_login_holt_den_token_ueber_die_api(shots):
    seen = []

    def post(url, body):
        seen.append((url, body))
        return 200, {"access_token": "tok", "username": "schneewittchen", "role": "admin"}

    got = shots.login(URL, "schneewittchen", "pw", post=post)
    assert got == {"token": "tok", "username": "schneewittchen", "role": "admin"}
    assert seen == [(URL + "/api/auth/login", {"username": "schneewittchen", "password": "pw"})]


def test_f2_login_fehler_nennt_weder_passwort_noch_token(shots):
    with pytest.raises(shots.ShotError) as e:
        shots.login(URL, "schneewittchen", "geheimes-pw", post=lambda u, b: (401, {"detail": {"code": "invalid_credentials"}}))
    assert "geheimes-pw" not in str(e.value) and "invalid_credentials" in str(e.value)


# --- F4: Datenschutz --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text,label", [
    ("Server 192.168.178.2", "private IP"), ("Server 10.0.0.7", "private IP"), ("auf hydratest", "Rechnername"),
    ("frag Till", "Personenname"), ("ghp_abcdefghijklmnopqrstuvwxyz12", "Token"), ("/home/hydrahive/x", "interner Pfad"),
    ("nur 192.168. ohne Rest", "192.168."),
])
def test_f4_treffer_werden_gemeldet(shots, text, label):
    hits = shots.check_privacy(f"Kopfzeile\nSeite\n{text}\n")
    assert hits and any(label in h for h in hits) and all("Zeile 3" in h or "Zeile" in h for h in hits)


def test_f4_meldung_enthaelt_den_treffer_nicht(shots):
    hits = shots.check_privacy("Token ghp_abcdefghijklmnopqrstuvwxyz12 und 192.168.5.5")
    assert hits and not any("ghp_" in h or "192.168.5.5" in h for h in hits)


def test_f4_maerchentext_ist_sauber(shots, daten):
    text = "\n".join(n["text"] for c in daten["chats"] for n in c["nachrichten"]) + "\nSCHNEEWITTCHEN · hydrahive.local:8001"
    assert shots.check_privacy(text) == []


def test_f4_fremde_nutzer_werden_erkannt(shots, daten):
    users = [{"username": n} for n in ("admin", "schneewittchen", "rumpelstilzchen", "max.mustermann", "bibi")]
    assert shots.foreign_users(users, daten) == ["bibi", "max.mustermann"]
    assert shots.foreign_users(users[:3], daten) == []


# --- F5: Bild und Größenregel -------------------------------------------------------------------------------------------

def _png(size=(1440, 900), noise=False):
    from PIL import Image
    if noise:
        img = Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3))
    else:
        img = Image.new("RGB", size, (30, 40, 60))
        for x in range(0, size[0], 40):
            for y in range(0, size[1], 40):
                img.paste((200, 180, 60) if (x + y) % 80 == 0 else (60, 70, 90), (x, y, x + 20, y + 20))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_f5_webp_unter_150_kb_und_gueltig(shots, tmp_path):
    build = _load(REPO / "scripts" / "wiki" / "build.py", "wiki_build_fuer_shots")
    dest = tmp_path / "bilder" / "seite.webp"
    size = shots.encode_webp(_png(), dest)
    assert dest.read_bytes()[:4] == b"RIFF" and dest.read_bytes()[8:12] == b"WEBP"
    assert size == dest.stat().st_size < 150 * 1024
    assert build.image_ok(dest) == ""                                          # besteht die Prüfung des Wiki-Baus
    from PIL import Image
    assert Image.open(dest).size == (1440, 900)


def test_f5_zu_grosses_bild_wird_abgelehnt_und_nichts_geschrieben(shots, tmp_path):
    dest = tmp_path / "bilder" / "rauschen.webp"
    with pytest.raises(shots.ShotError) as e:
        shots.encode_webp(_png(noise=True), dest)
    assert "300" in str(e.value) and not dest.exists()


def test_f5_groessenregel_zwischen_150_und_300_kb_wird_gemeldet_nicht_abgelehnt(shots, tmp_path, monkeypatch):
    monkeypatch.setattr(shots, "WARN_BYTES", 10)
    dest = tmp_path / "bilder" / "a.webp"
    assert shots.encode_webp(_png(), dest) > 10 and dest.exists()


def test_f5_verlinkter_bilderordner_wird_abgelehnt(shots, tmp_path):
    echt = tmp_path / "echt"
    echt.mkdir()
    (tmp_path / "bilder").symlink_to(echt)
    with pytest.raises(shots.ShotError) as e:
        shots.encode_webp(_png((200, 100)), tmp_path / "bilder" / "a.webp")
    assert "Verknüpfung" in str(e.value) and list(echt.iterdir()) == []


def test_f5_vorhandene_verlinkte_datei_wird_nicht_durchgeschrieben(shots, tmp_path):
    ziel = tmp_path / "geheim.txt"
    ziel.write_text("bleibt")
    d = tmp_path / "bilder"
    d.mkdir()
    (d / "a.webp").symlink_to(ziel)
    with pytest.raises(shots.ShotError):
        shots.encode_webp(_png((200, 100)), d / "a.webp")
    assert ziel.read_text() == "bleibt"


def test_f5_bildmasse_aus_daten_viewport_konstanten(shots):
    assert (shots.WIDTH, shots.HEIGHT) == (1440, 900)


# --- Ablauf mit Fake-Fotograf (kein Browser) ----------------------------------------------------------------------------

class FakeShooter:
    def __init__(self, text="Gedächtnis\nDas Spinnrad steht im Turmzimmer.", png=None, fail_click=None):
        self.text, self.png, self.fail_click, self.calls = text, png or _png((400, 250)), fail_click, []

    def shoot(self, ins):
        self.calls.append(ins.name)
        if self.fail_click:
            raise self.fail_click
        return self.text, self.png


def _two(shots, tmp_path):
    _artikel(tmp_path, shots, "<!-- shot: /memory | name=eins -->\n<!-- shot: /memory | klick \"X\" | name=zwei -->", "memory.md")
    return shots.collect(tmp_path, None)


def test_f1_execute_schreibt_neben_den_artikel(shots, tmp_path):
    ins = _two(shots, tmp_path)
    out = shots.execute(ins, FakeShooter())
    d = tmp_path / "frontend/src/i18n/help/de/bilder"
    assert sorted(p.name for p in d.iterdir()) == ["eins.webp", "zwei.webp"] and len(out) == 2


def test_f4_treffer_bricht_ab_ohne_bild(shots, tmp_path):
    ins = _two(shots, tmp_path)
    with pytest.raises(shots.ShotError) as e:
        shots.execute(ins, FakeShooter(text="SCHNEEWITTCHEN · 192.168.178.45:8001"))
    assert "memory.md" in str(e.value) and "Zeile 1" in str(e.value) and "192.168.178.45" not in str(e.value)
    assert not (tmp_path / "frontend/src/i18n/help/de/bilder").exists()


def test_f1_klick_nicht_gefunden_meldet_artikel_zeile_schritt(shots, tmp_path):
    ins = _two(shots, tmp_path)
    boom = shots.StepError(("klick", "X"), "nicht gefunden")
    with pytest.raises(shots.ShotError) as e:
        shots.execute(ins[1:], FakeShooter(fail_click=boom))
    msg = str(e.value)
    assert "memory.md" in msg and "Zeile 2" in msg and 'klick "X"' in msg and "nicht gefunden" in msg


def test_f1_trocken_schreibt_nichts_und_braucht_keine_umgebung(shots, tmp_path, capsys):
    _two(shots, tmp_path)
    rc = shots.main(["--trocken", "--repo", str(tmp_path)], {})
    out = capsys.readouterr().out
    assert rc == 0 and "eins" in out and 'klick "X"' in out and "/memory" in out
    assert not (tmp_path / "frontend/src/i18n/help/de/bilder").exists()


def test_f1_trocken_meldet_fehler_im_artikel(shots, tmp_path, capsys):
    _artikel(tmp_path, shots, "<!-- shot: /memory | blinzeln | name=a -->", "memory.md")
    assert shots.main(["--trocken", "--repo", str(tmp_path)], {}) == 2
    assert "blinzeln" in capsys.readouterr().err


@pytest.mark.parametrize("missing", ["HH_HANDBUCH_URL", "HH_HANDBUCH_SHOT_USER", "HH_HANDBUCH_SHOT_PW"])
def test_f2_ohne_umgebungsvariable_kein_lauf(shots, tmp_path, missing, capsys):
    _two(shots, tmp_path)
    env = {k: v for k, v in ENV.items() if k != missing}
    assert shots.main(["--repo", str(tmp_path)], env, shooter_factory=lambda *a: pytest.fail("kein Browser")) == 1
    assert missing in capsys.readouterr().err


def test_f4_fremde_nutzer_stoppen_vor_dem_ersten_foto(shots, tmp_path, capsys, monkeypatch):
    _two(shots, tmp_path)
    monkeypatch.setattr(shots, "login", lambda *a, **k: {"token": "t", "username": "schneewittchen", "role": "admin"})
    monkeypatch.setattr(shots, "list_users", lambda *a, **k: [{"username": n} for n in ("admin", "schneewittchen", "bibi")])
    fab = lambda *a: pytest.fail("kein Foto bei fremden Nutzern")  # noqa: E731
    assert shots.main(["--repo", str(tmp_path)], dict(ENV), shooter_factory=fab) == 2
    assert "fremde Nutzer" in capsys.readouterr().err


def test_f2_ausgabe_enthaelt_weder_passwort_noch_token_noch_ip(shots, tmp_path, capsys, monkeypatch):
    _two(shots, tmp_path)
    monkeypatch.setattr(shots, "login", lambda *a, **k: {"token": "geheimer-token-xyz", "username": "schneewittchen", "role": "admin"})
    monkeypatch.setattr(shots, "list_users", lambda *a, **k: [{"username": "admin"}, {"username": "schneewittchen"}])
    got = {}

    def fab(base, rule, auth):
        got.update(base=base, rule=rule, auth=auth)
        return FakeShooter()

    assert shots.main(["--repo", str(tmp_path)], dict(ENV), shooter_factory=fab) == 0
    out = capsys.readouterr()
    text = out.out + out.err
    assert ENV["HH_HANDBUCH_SHOT_PW"] not in text and "geheimer-token-xyz" not in text and "10.9.8.7" not in text
    assert got["base"] == "http://hydrahive.local:8001" and got["rule"] == "MAP hydrahive.local 10.9.8.7"
    assert got["auth"]["token"] == "geheimer-token-xyz"


def test_f3_playwright_wird_erst_beim_echten_lauf_geladen():
    import re
    src = (HB / "shots.py").read_text(encoding="utf-8")
    assert not re.search(r"^(import|from) playwright", src, re.M)          # nur eingerückt, in der Klasse


def test_f3_chromium_argumente_und_zertifikat(shots):
    src = (HB / "shots.py").read_text(encoding="utf-8")
    assert "--host-resolver-rules=" in src and "ignore_https_errors=True" in src


def test_keine_zugangsdaten_im_skript():
    import re
    t = (HB / "shots.py").read_text(encoding="utf-8")
    assert not re.search(r"""(?i)["']?(pw|passwort|password)["']?\s*[:=]\s*["'][^"']{4,}""", t)
    assert not re.search(r"https?://\S*(\d{1,3}\.){3}\d{1,3}", t)



# --- Selbstsigniertes Zertifikat nur bei privater IP (Probelauf 29.11. gegen den Handbuch-Container) ----------------

@pytest.mark.parametrize(("url", "lax"), [
    ("https://192.168.10.20", True), ("https://10.1.2.3:8443", True), ("https://127.0.0.1", True),
    ("https://203.0.113.5", False), ("https://example.org", False), ("http://192.168.10.20", False),
])
def test_zertifikat_nur_bei_privater_ip_nicht_geprueft(shots, url, lax):
    import ssl
    ctx = shots._ssl_context(url)
    assert (ctx is not None and ctx.verify_mode == ssl.CERT_NONE) is lax



class _El:
    def __init__(self, text: str, sichtbar: bool = True):
        self.text, self.sichtbar, self.geklickt = text, sichtbar, False

    def inner_text(self):
        return self.text

    def is_visible(self):
        return self.sichtbar

    def click(self, timeout=None):
        self.geklickt = True


class _Page:
    def __init__(self, els):
        self.els = els

    def locator(self, sel):
        return self

    def all(self):
        return self.els

    def wait_for_timeout(self, ms):
        pass


def test_f1_klick_fasst_zeilenumbruch_im_knopftext_zusammen(shots):
    """Echter Lauf 29.11.: Reiter „Projekte (1)“ kommt als 'Projekte\\n(1)' aus inner_text."""
    reiter = _El("Projekte\n(1)")
    page = _Page([_El("Projekte"), reiter])
    shots._PlaywrightShooter._klick(page, ("klick-enthaelt", "Projekte ("), exact=False)
    assert reiter.geklickt
    nur_text = _El("Direkt\n(1)")
    shots._PlaywrightShooter._klick(_Page([nur_text]), ("klick", "Direkt (1)"), exact=True)
    assert nur_text.geklickt
