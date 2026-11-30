"""Anfrage model:<id> in local-media-ctl.sh: nur Katalog-Modelle, mit Prüfsumme.

Ein Ersatz-curl schreibt eine feste Zeichenfolge in die Zieldatei und merkt sich
die URL. Es wird nie etwas heruntergeladen. Katalog und Skripte liegen als Kopie
in einem Testordner, damit der Katalog klein und das Ergebnis berechenbar ist.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[2] / "installer"
CONTENT = b"modell-inhalt-fuer-den-test"
SHA = hashlib.sha256(CONTENT).hexdigest()
GOOD_URL = "https://huggingface.co/x/y/resolve/main/m.safetensors"

FAKE_CURL = """#!/usr/bin/env bash
out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
printf 'curl %s\\n' "$url" >> "$FAKE_LOG"
printf '%s' "$FAKE_CURL_CONTENT" > "$out"
"""


def _exe(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _entry(**over: object) -> dict:
    base = {
        "id": "testmodell-1.0", "name": "Testmodell", "purpose": "Test",
        "file": "m.safetensors", "dir": "checkpoints", "url": GOOD_URL,
        "size_bytes": len(CONTENT), "sha256": SHA, "license": "Testlizenz",
    }
    return {**base, **over}


@pytest.fixture
def box(tmp_path: Path) -> dict:
    repo = tmp_path / "repo"
    (repo / "installer" / "lib").mkdir(parents=True)
    for name in ("local-media-download.sh", "local-media-catalog.py"):
        shutil.copy(INSTALLER / "lib" / name, repo / "installer" / "lib" / name)
    shutil.copy(INSTALLER / "local-media-ctl.sh", repo / "installer" / "local-media-ctl.sh")
    (repo / "installer" / "local-media-models.json").write_text(
        json.dumps({"version": 1, "models": [_entry()]}))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _exe(bin_dir / "curl", FAKE_CURL)
    cfg, data, media = tmp_path / "etc", tmp_path / "data", tmp_path / "media"
    for d in (cfg, data, media / "models" / "checkpoints"):
        d.mkdir(parents=True)
    (cfg / "local-media.enabled").write_text("1")
    env = {
        **os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_LOG": str(tmp_path / "calls.log"), "FAKE_CURL_CONTENT": CONTENT.decode(),
        "HH_CONFIG_DIR": str(cfg), "HH_DATA_DIR": str(data), "HH_MEDIA_ROOT": str(media),
        "HH_REPO_DIR": str(repo),
    }
    return {"env": env, "repo": repo, "cfg": cfg, "data": data, "media": media, "tmp": tmp_path}


def _ctl(box: dict, request: str, **extra: str) -> subprocess.CompletedProcess:
    (box["data"] / ".local_media_request").write_text(request)
    return subprocess.run(
        ["bash", str(box["repo"] / "installer" / "local-media-ctl.sh")],
        env={**box["env"], **extra}, capture_output=True, text=True, timeout=60)


def _calls(box: dict) -> str:
    log = box["tmp"] / "calls.log"
    return log.read_text() if log.exists() else ""


def _target(box: dict) -> Path:
    return box["media"] / "models" / "checkpoints" / "m.safetensors"


def test_catalog_model_is_loaded_and_marked(box: dict) -> None:
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _target(box).read_bytes() == CONTENT
    assert (box["media"] / "models" / ".catalog" / "testmodell-1.0").read_text().strip() == SHA
    assert f"curl {GOOD_URL}" in _calls(box)
    assert "FERTIG: Modell testmodell-1.0 ok" in r.stdout
    assert not (box["data"] / ".local_media_request").exists()


def test_unknown_id_is_rejected_without_download(box: dict) -> None:
    r = _ctl(box, "model:gibt-es-nicht")
    assert r.returncode != 0
    assert "curl" not in _calls(box)
    assert "steht nicht im Katalog" in r.stdout
    assert not (box["data"] / ".local_media_request").exists()


@pytest.mark.parametrize("bad", [
    "model:../etc/passwd", "model:a;rm -rf /", "model:$(id)", "model:`id`", "model:UPPER",
    "model:", "model:-x", "model:" + "a" * 49, "model:a/b", "model:a b",
])
def test_special_characters_in_id_are_rejected(box: dict, bad: str) -> None:
    r = _ctl(box, bad)
    assert r.returncode != 0
    assert "curl" not in _calls(box)
    assert not (box["data"] / ".local_media_request").exists()


def test_free_url_in_request_is_never_fetched(box: dict) -> None:
    r = _ctl(box, "model:https://evil.example/x.bin")
    assert r.returncode != 0
    assert "curl" not in _calls(box)
    assert "evil" not in _calls(box)


def test_url_comes_from_catalog_only(box: dict) -> None:
    _ctl(box, "model:testmodell-1.0")
    urls = [line for line in _calls(box).splitlines() if line.startswith("curl ")]
    assert urls == [f"curl {GOOD_URL}"]


def test_wrong_checksum_is_an_error_and_file_is_deleted(box: dict) -> None:
    r = _ctl(box, "model:testmodell-1.0", FAKE_CURL_CONTENT="X" * len(CONTENT))
    assert r.returncode != 0
    assert "ungültige Prüfsumme" in r.stderr
    assert not _target(box).exists()
    assert not (box["media"] / "models" / ".catalog" / "testmodell-1.0").exists()
    assert "FEHLER: Modell testmodell-1.0 nicht geladen" in r.stdout


def test_incomplete_download_is_error_without_marker(box: dict) -> None:
    r = _ctl(box, "model:testmodell-1.0", FAKE_CURL_CONTENT="kurz")
    assert r.returncode != 0
    assert not (box["media"] / "models" / ".catalog" / "testmodell-1.0").exists()


def test_existing_good_file_is_not_downloaded_again(box: dict) -> None:
    _target(box).write_bytes(CONTENT)
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "curl" not in _calls(box)
    assert (box["media"] / "models" / ".catalog" / "testmodell-1.0").exists()


def test_requires_installed_local_media(box: dict) -> None:
    (box["cfg"] / "local-media.enabled").unlink()
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode != 0
    assert "curl" not in _calls(box)


@pytest.mark.parametrize("over", [
    {"url": "https://evil.example/m.safetensors"},
    {"url": "https://huggingface.co/a b"},
    {"url": "https://huggingface.co/a$(id)"},
    {"file": "../evil"},
    {"file": "a/b"},
    {"dir": "../../etc"},
    {"sha256": "abc"},
    {"size_bytes": 0},
])
def test_manipulated_catalog_entry_is_not_loaded(box: dict, over: dict) -> None:
    (box["repo"] / "installer" / "local-media-models.json").write_text(
        json.dumps({"models": [_entry(**over)]}))
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode != 0
    assert "curl" not in _calls(box)


def test_old_words_still_known_and_others_rejected(box: dict) -> None:
    r = _ctl(box, "rm -rf /")
    assert r.returncode == 2
    assert "curl" not in _calls(box)


def test_download_function_is_shared_with_installer() -> None:
    installer = (INSTALLER / "modules" / "72-local-media.sh").read_text()
    assert "lib/local-media-download.sh" in installer
    assert "download_model() {" not in installer
    assert "download_model() {" in (INSTALLER / "lib" / "local-media-download.sh").read_text()
