"""Browser-Erweiterung: Download als ZIP (Zieldokument browser-erweiterung.md §5.5, B14).

Das ZIP wird beim Abruf aus dem Ordner ``browser-extension/`` gebaut. Getestet wird gegen einen kleinen Beispielordner
(``package.EXTENSION_DIR`` umgelenkt) und einmal gegen den echten Ordner im Repo.
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from hydrahive.browser import keys, package
from tests._own_rows import only_own_rows

URL = "/api/browser/extension.zip"


@pytest.fixture
def beispiel(tmp_path, monkeypatch) -> Path:
    root = tmp_path / "browser-extension"
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / ".hidden").mkdir()
    (root / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "X", "version": "1.2.3"}))
    (root / "popup.html").write_text("<p>popup</p>")
    (root / "README.md").write_text("# Erweiterung")
    (root / "src" / "api.js").write_text("export const a = 1;\n")
    (root / "tests" / "api.test.mjs").write_text("// Test")
    (root / "package.json").write_text("{}")
    (root / ".secret").write_text("geheim")
    (root / ".hidden" / "x.txt").write_text("versteckt")
    monkeypatch.setattr(package, "EXTENSION_DIR", root)
    return root


def _names(data: bytes) -> set[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return set(z.namelist())


def test_zip_enthaelt_nur_die_erweiterung(beispiel):
    names = _names(package.build_zip().data)
    assert names == {"hydrahive-browser-extension/manifest.json", "hydrahive-browser-extension/popup.html",
                     "hydrahive-browser-extension/README.md", "hydrahive-browser-extension/src/api.js"}


def test_zip_ohne_tests_package_json_und_versteckte_dateien(beispiel):
    names = _names(package.build_zip().data)
    assert not any("/tests/" in n or n.endswith("package.json") or "/." in n for n in names)


def test_manifest_im_zip_ist_byte_gleich(beispiel):
    built = package.build_zip()
    with zipfile.ZipFile(io.BytesIO(built.data)) as z:
        assert z.read("hydrahive-browser-extension/manifest.json") == (beispiel / "manifest.json").read_bytes()


def test_dateiname_enthaelt_die_version(beispiel):
    assert package.build_zip().filename == "hydrahive-browser-extension-1.2.3.zip"


def test_zip_ist_reproduzierbar(beispiel):
    assert package.build_zip().data == package.build_zip().data


def test_symlink_wird_nicht_gefolgt(beispiel, tmp_path):
    (tmp_path / "ausserhalb.txt").write_text("nicht ausliefern")
    (beispiel / "link.txt").symlink_to(tmp_path / "ausserhalb.txt")
    assert not any(n.endswith("link.txt") for n in _names(package.build_zip().data))


def test_fehlender_ordner_ist_ein_klarer_fehler(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "EXTENSION_DIR", tmp_path / "gibt-es-nicht")
    with pytest.raises(package.ExtensionMissing):
        package.build_zip()


def test_kaputtes_manifest_ist_ein_klarer_fehler(beispiel):
    (beispiel / "manifest.json").write_text("{kaputt")
    with pytest.raises(package.ExtensionMissing):
        package.build_zip()


def test_manifest_ohne_version_ist_ein_klarer_fehler(beispiel):
    (beispiel / "manifest.json").write_text("{}")
    with pytest.raises(package.ExtensionMissing):
        package.build_zip()


def test_unsichere_version_im_manifest_landet_nicht_im_dateinamen(beispiel):
    (beispiel / "manifest.json").write_text(json.dumps({"version": '1.0"; x=\r\n../../etc'}))
    with pytest.raises(package.ExtensionMissing):
        package.build_zip()


def test_echter_ordner_im_repo_ist_vollstaendig():
    """Der Ordner, den der Kern ausliefert, existiert und enthält alles, was Chrome zum Laden braucht."""
    names = _names(package.build_zip().data)
    for datei in ("manifest.json", "popup.html", "popup.js", "options.html", "options.js", "styles.css", "src/api.js"):
        assert f"hydrahive-browser-extension/{datei}" in names, datei
    assert not any("/tests/" in n for n in names)


def test_route_mit_login_liefert_zip(client, auth_headers):
    r = client.get(URL, headers=auth_headers)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/zip")
    assert "hydrahive-browser-extension-" in r.headers["content-disposition"]
    assert r.headers["content-disposition"].count(".zip") == 1
    assert r.headers["cache-control"] == "no-store"
    assert "hydrahive-browser-extension/manifest.json" in _names(r.content)


def test_route_ohne_login_401(client):
    assert client.get(URL).status_code == 401


def test_route_mit_api_key_ist_erlaubt(client):
    from hydrahive.api.middleware import api_keys, users
    uid = users.get_by_username("testuser")["user_id"]
    plain = api_keys.create("zip-test", "testuser", "user", uid)
    try:
        assert client.get(URL, headers={"Authorization": f"Bearer {plain}"}).status_code == 200
    finally:
        api_keys.delete_for_user("testuser")   # nur die Schlüssel dieses Testnutzers, im isolierten Test-Verzeichnis


def test_route_mit_browser_schluessel_401(client, auth_headers):
    from hydrahive.api.middleware import users
    uid = users.get_by_username("testuser")["user_id"]
    with only_own_rows("browser_keys"):
        issued = keys.issue_key(user_id=uid, device_name="Chrome")
        assert client.get(URL, headers={"Authorization": f"Bearer {issued.key}"}).status_code == 401


def test_route_ohne_ordner_503_mit_code(client, auth_headers, monkeypatch, tmp_path):
    monkeypatch.setattr(package, "EXTENSION_DIR", tmp_path / "weg")
    r = client.get(URL, headers=auth_headers)
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "browser_extension_missing"


def test_nicht_lesbare_datei_ist_ein_klarer_fehler(beispiel):
    """Eine Datei ohne Leserecht darf nicht als 500 enden, sondern als ExtensionMissing (→ 503 mit Text)."""
    gesperrt = beispiel / "popup.html"
    gesperrt.chmod(0)
    try:
        if gesperrt.open("rb"):  # läuft der Test als root, gilt chmod 0 nicht: dann ist nichts zu beweisen
            pytest.skip("Dateirechte greifen nicht (root)")
    except PermissionError:
        pass
    with pytest.raises(package.ExtensionMissing):
        package.build_zip()


def test_route_nicht_lesbare_datei_503_nicht_500(client, auth_headers, beispiel):
    gesperrt = beispiel / "popup.html"
    gesperrt.chmod(0)
    try:
        try:
            gesperrt.open("rb").close()
            pytest.skip("Dateirechte greifen nicht (root)")
        except PermissionError:
            pass
        r = client.get(URL, headers=auth_headers)
        assert r.status_code == 503
        assert r.json()["detail"]["code"] == "browser_extension_missing"
    finally:
        gesperrt.chmod(0o644)


def test_nicht_lesbarer_unterordner_wird_nicht_still_ausgelassen(beispiel):
    """Fehlt durch einen unlesbaren Ordner Inhalt, wäre das ZIP unvollständig: lieber ein Fehler als eine kaputte Erweiterung."""
    ordner = beispiel / "src"
    ordner.chmod(0)
    try:
        try:
            list(ordner.iterdir())
            pytest.skip("Verzeichnisrechte greifen nicht (root)")
        except PermissionError:
            pass
        with pytest.raises(package.ExtensionMissing):
            package.build_zip()
    finally:
        ordner.chmod(0o755)


def test_sehr_lange_zahl_in_der_version_wird_abgelehnt(beispiel):
    (beispiel / "manifest.json").write_text(json.dumps({"version": "9" * 5000}))
    with pytest.raises(package.ExtensionMissing):
        package.build_zip()


def test_version_mit_vier_gliedern_ist_erlaubt(beispiel):
    (beispiel / "manifest.json").write_text(json.dumps({"version": "1.22.333.4444"}))
    assert package.build_zip().filename == "hydrahive-browser-extension-1.22.333.4444.zip"
