"""API für Install/Entfernen der lokalen Bild-/Videogenerierung.

Die API stellt nur eine Anfrage (Trigger-Datei mit festem Wort). Ausgeführt
wird als root von hydrahive2-local-media.service über
installer/local-media-ctl.sh, nach dem Muster von Voice/Bridge.
"""
from __future__ import annotations

from pathlib import Path

import pytest


OK_STATUS = {
    "installed": False, "can_install": True, "can_uninstall": False, "blocked_reason": None,
    "gpu": {"name": "RTX 5060 Ti", "vram_mib": 16311}, "min_vram_mib": 12000,
    "free_bytes": 400 * 1024**3, "min_free_bytes": 40 * 1024**3, "download_bytes": 33 * 1024**3,
}


# Das Routen-Modul erst in den Fixtures importieren: Ein Import beim Sammeln
# der Tests hat früher settings.data_dir festgeschrieben, bevor conftest
# HH_DATA_DIR gesetzt hatte, und damit 53 fremde Tests rot gemacht.
@pytest.fixture
def route():
    from hydrahive.api.routes import system_local_media
    return system_local_media


@pytest.fixture
def log_file(tmp_path: Path, route, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "hydrahive2-local-media.log"
    monkeypatch.setattr(route, "_log_path", lambda: path)
    return path


@pytest.fixture
def trigger(tmp_path: Path, route, monkeypatch: pytest.MonkeyPatch, log_file: Path) -> Path:
    path = tmp_path / ".local_media_request"
    monkeypatch.setattr(route, "_trigger", lambda: path)
    return path


@pytest.fixture
def set_status(route, monkeypatch: pytest.MonkeyPatch):
    def _set(**changes: object) -> None:
        monkeypatch.setattr(route, "get_status", lambda: {**OK_STATUS, **changes})
    return _set


def test_status_requires_admin(client, auth_headers) -> None:
    assert client.get("/api/system/local-media/status", headers=auth_headers).status_code == 403


def test_install_requires_auth(client) -> None:
    assert client.post("/api/system/local-media/install").status_code == 401


def test_install_requires_admin(client, auth_headers, trigger: Path) -> None:
    assert client.post("/api/system/local-media/install", headers=auth_headers).status_code == 403
    assert not trigger.exists()


def test_status_returns_hardware_check(client, admin_headers, set_status, trigger) -> None:
    set_status()
    body = client.get("/api/system/local-media/status", headers=admin_headers).json()
    assert body["can_install"] is True
    assert body["running"] is False


def test_install_writes_fixed_word(client, admin_headers, set_status, trigger: Path) -> None:
    set_status()
    r = client.post("/api/system/local-media/install", headers=admin_headers)
    assert r.status_code == 200
    assert trigger.read_text() == "install"


def test_install_blocked_on_small_gpu(client, admin_headers, set_status, trigger: Path) -> None:
    set_status(can_install=False, blocked_reason="vram_too_small")
    r = client.post("/api/system/local-media/install", headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "local_media_blocked"
    assert r.json()["detail"]["params"]["reason"] == "vram_too_small"
    assert not trigger.exists()


def test_uninstall_only_when_installed(client, admin_headers, set_status, trigger: Path) -> None:
    set_status()
    r = client.post("/api/system/local-media/uninstall", headers=admin_headers)
    assert r.status_code == 409
    assert not trigger.exists()


def test_uninstall_writes_fixed_word(client, admin_headers, set_status, trigger: Path) -> None:
    set_status(installed=True, can_install=False, can_uninstall=True)
    r = client.post("/api/system/local-media/uninstall", headers=admin_headers)
    assert r.status_code == 200
    assert trigger.read_text() == "uninstall"


def test_second_request_while_pending_is_rejected(client, admin_headers, set_status, trigger: Path) -> None:
    set_status()
    trigger.write_text("install")
    r = client.post("/api/system/local-media/install", headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "local_media_busy"


def test_status_reports_pending_request(client, admin_headers, set_status, trigger: Path) -> None:
    set_status()
    trigger.write_text("uninstall")
    assert client.get("/api/system/local-media/status", headers=admin_headers).json()["running"] is True


def test_log_tail_is_capped(client, admin_headers, trigger: Path, log_file: Path) -> None:
    log_file.write_text("".join(f"zeile {i}\n" for i in range(3000)))
    body = client.get("/api/system/local-media/log?tail=99999", headers=admin_headers).json()
    assert body["exists"] is True
    assert len(body["lines"]) == 1000
    assert body["lines"][-1] == "zeile 2999\n"


def test_log_strips_terminal_colour_codes(client, admin_headers, trigger: Path, log_file: Path) -> None:
    # Die Installer-Skripte färben ihre Ausgabe. Roh im Dialog erschien das als "[1;36m".
    log_file.write_text("\x1b[1;36m[hh2-media]\x1b[0m Container entfernen\n")
    body = client.get("/api/system/local-media/log", headers=admin_headers).json()
    assert body["lines"] == ["[hh2-media] Container entfernen\n"]


def test_log_missing(client, admin_headers, trigger: Path) -> None:
    body = client.get("/api/system/local-media/log", headers=admin_headers).json()
    assert body == {"exists": False, "lines": []}


# ------------------------------------------------------------ Zusatzmodelle

MODEL = "hunyuan3d-2.1"
MODEL_SIZE = 7365943290
MODEL_URL = f"/api/system/local-media/models/{MODEL}/install"
CONFIRM = {"confirm_size_bytes": MODEL_SIZE, "accept_license": True}


def test_models_list_requires_admin(client, auth_headers) -> None:
    assert client.get("/api/system/local-media/models", headers=auth_headers).status_code == 403


def test_model_install_requires_admin(client, auth_headers, set_status, trigger: Path) -> None:
    set_status(installed=True)
    r = client.post(MODEL_URL, json=CONFIRM, headers=auth_headers)
    assert r.status_code == 403
    assert not trigger.exists()


def test_models_list_shows_catalog_without_url(client, admin_headers, trigger: Path) -> None:
    body = client.get("/api/system/local-media/models", headers=admin_headers).json()
    m = body["models"][0]
    assert m["id"] == MODEL and m["size_bytes"] == MODEL_SIZE and m["state"] == "missing"
    assert "NICHT in EU" in m["license"]
    assert "url" not in m and "sha256" not in m


def test_models_list_marks_loading_model(client, admin_headers, trigger: Path) -> None:
    trigger.write_text(f"model:{MODEL}")
    body = client.get("/api/system/local-media/models", headers=admin_headers).json()
    assert body["models"][0]["state"] == "loading"


def test_model_install_writes_catalog_id_only(client, admin_headers, set_status, trigger: Path) -> None:
    set_status(installed=True)
    r = client.post(MODEL_URL, json=CONFIRM, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert trigger.read_text() == f"model:{MODEL}"


@pytest.mark.parametrize("body", [
    None, {}, {"confirm_size_bytes": MODEL_SIZE}, {"accept_license": True},
    {"confirm_size_bytes": MODEL_SIZE, "accept_license": False},
    {"confirm_size_bytes": MODEL_SIZE, "accept_license": "true"},
])
def test_model_install_without_confirmation_is_400(client, admin_headers, set_status, trigger: Path, body) -> None:
    set_status(installed=True)
    r = client.post(MODEL_URL, json=body, headers=admin_headers)
    assert r.status_code == 400
    assert not trigger.exists()


@pytest.mark.parametrize("size", [0, MODEL_SIZE - 1, MODEL_SIZE + 1, "7365943290", True, None, 7.3e9])
def test_model_install_wrong_size_is_400(client, admin_headers, set_status, trigger: Path, size) -> None:
    set_status(installed=True)
    r = client.post(MODEL_URL, json={"confirm_size_bytes": size, "accept_license": True}, headers=admin_headers)
    assert r.status_code == 400
    assert r.json()["detail"]["code"] in {"local_media_size_not_confirmed"}
    assert not trigger.exists()


def test_model_install_needs_installed_local_media(client, admin_headers, set_status, trigger: Path) -> None:
    set_status(installed=False)
    r = client.post(MODEL_URL, json=CONFIRM, headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "local_media_not_installed"
    assert not trigger.exists()


@pytest.mark.parametrize("model_id", ["gibt-es-nicht", "..%2Fetc", "a;rm", "UPPER"])
def test_model_install_unknown_id_is_404_and_writes_nothing(client, admin_headers, set_status, trigger: Path, model_id: str) -> None:
    set_status(installed=True)
    r = client.post(f"/api/system/local-media/models/{model_id}/install", json=CONFIRM, headers=admin_headers)
    assert r.status_code in {404, 405}
    assert not trigger.exists()


def test_model_install_while_busy_is_409(client, admin_headers, set_status, trigger: Path) -> None:
    set_status(installed=True)
    trigger.write_text("install")
    r = client.post(MODEL_URL, json=CONFIRM, headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "local_media_busy"
    assert trigger.read_text() == "install"


def test_model_install_when_present_is_409(client, admin_headers, set_status, trigger: Path, route, monkeypatch) -> None:
    set_status(installed=True)
    monkeypatch.setattr(route, "is_present", lambda _m: True)
    r = client.post(MODEL_URL, json=CONFIRM, headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "local_media_model_present"
    assert not trigger.exists()


def test_status_reports_pending_model_request(client, admin_headers, set_status, trigger: Path) -> None:
    set_status()
    trigger.write_text(f"model:{MODEL}")
    body = client.get("/api/system/local-media/status", headers=admin_headers).json()
    assert body["running"] is True and body["running_action"] == f"model:{MODEL}"


# ------------------------------------------------------------ Review F7: atomare Anfrage

def test_f7_request_is_written_complete_and_leaves_no_temp_file(route, trigger: Path) -> None:
    route._request(f"model:{MODEL}")
    assert trigger.read_text() == f"model:{MODEL}"
    assert [p.name for p in trigger.parent.iterdir() if p.name.endswith(".tmp")] == []


def test_f7_existing_request_is_never_overwritten(route, trigger: Path) -> None:
    from fastapi import HTTPException
    trigger.write_text("install")
    with pytest.raises(HTTPException) as e:
        route._request(f"model:{MODEL}")
    assert e.value.status_code == 409
    assert trigger.read_text() == "install"
    assert [p.name for p in trigger.parent.iterdir() if p.name.endswith(".tmp")] == []


def test_f7_symlink_at_request_path_counts_as_busy(route, trigger: Path, tmp_path: Path) -> None:
    from fastapi import HTTPException
    target = tmp_path / "ziel"
    target.write_text("unberuehrt")
    trigger.symlink_to(target)
    with pytest.raises(HTTPException) as e:
        route._request("install")
    assert e.value.status_code == 409
    assert target.read_text() == "unberuehrt"


def test_f7_concurrent_requests_exactly_one_wins(route, trigger: Path) -> None:
    import threading
    from fastapi import HTTPException
    results: list[str] = []
    start = threading.Barrier(8)

    def worker(word: str) -> None:
        start.wait()
        try:
            route._request(word)
            results.append("ok")
        except HTTPException as e:
            results.append(str(e.status_code))

    threads = [threading.Thread(target=worker, args=(f"model:w{i}",)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1 and results.count("409") == 7
    assert trigger.read_text().startswith("model:w") and len(trigger.read_text()) <= 9
    assert [p.name for p in trigger.parent.iterdir() if p.name.endswith(".tmp")] == []
