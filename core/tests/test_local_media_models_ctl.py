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
printf 'curlargs %s\\n' "$*" >> "$FAKE_LOG"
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


# ------------------------------------------------------------ Review F2–F6 (PR #857)

def _outside(box: dict) -> Path:
    out = box["tmp"] / "outside"
    out.mkdir()
    (out / "wichtig").write_text("unberuehrt")
    return out


def _untouched(out: Path) -> bool:
    return sorted(p.name for p in out.iterdir()) == ["wichtig"] and (out / "wichtig").read_text() == "unberuehrt"


def test_f2_symlinked_target_dir_aborts_without_writing_outside(box: dict) -> None:
    out = _outside(box)
    (box["media"] / "models" / "checkpoints").rmdir()
    (box["media"] / "models" / "checkpoints").symlink_to(out)
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode != 0 and "Symlink" in r.stdout
    assert _untouched(out) and "curl" not in _calls(box)


def test_f2_symlinked_catalog_dir_aborts_without_writing_outside(box: dict) -> None:
    out = _outside(box)
    (box["media"] / "models" / ".catalog").symlink_to(out)
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode != 0 and _untouched(out) and "curl" not in _calls(box)


def test_f2_symlinked_target_file_aborts_without_overwriting(box: dict) -> None:
    out = _outside(box)
    _target(box).symlink_to(out / "wichtig")
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode != 0 and _untouched(out) and "curl" not in _calls(box)


def test_f2_symlinked_marker_aborts_without_overwriting(box: dict) -> None:
    out = _outside(box)
    (box["media"] / "models" / ".catalog").mkdir()
    (box["media"] / "models" / ".catalog" / "testmodell-1.0").symlink_to(out / "wichtig")
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode != 0 and _untouched(out)


def test_f2_symlinked_models_dir_aborts(box: dict) -> None:
    out = _outside(box)
    (out / "checkpoints").mkdir()
    real = box["media"] / "models"
    real.rename(box["tmp"] / "models-real")
    real.symlink_to(out)
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode != 0 and "curl" not in _calls(box)
    assert sorted(p.name for p in out.iterdir()) == ["checkpoints", "wichtig"]
    assert list((out / "checkpoints").iterdir()) == []


def test_f2_symlinked_media_root_aborts(box: dict) -> None:
    out = _outside(box)
    link = box["tmp"] / "media-link"
    link.symlink_to(box["media"])
    r = _ctl(box, "model:testmodell-1.0", HH_MEDIA_ROOT=str(link))
    assert r.returncode != 0 and "curl" not in _calls(box)
    assert _untouched(out)


def test_f2_loads_into_fresh_temp_dir_and_moves_without_leftovers(box: dict) -> None:
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode == 0, r.stdout + r.stderr
    left = [p.name for p in (box["media"] / "models").iterdir() if p.name.startswith(".catalog-tmp")]
    assert left == []
    args = [ln for ln in _calls(box).splitlines() if ln.startswith("curlargs ")][0]
    assert str(box["media"] / "models" / ".catalog-tmp.") in args
    assert str(_target(box)) not in args


def test_f3_curl_is_https_only_and_size_limited(box: dict) -> None:
    _ctl(box, "model:testmodell-1.0")
    args = [ln for ln in _calls(box).splitlines() if ln.startswith("curlargs ")][0]
    assert "--proto =https" in args and "--proto-redir =https" in args
    assert f"--max-filesize {len(CONTENT)}" in args
    assert "--continue-at" not in args and "-C" not in args


def test_f3_wrong_size_is_error_and_nothing_at_target(box: dict) -> None:
    r = _ctl(box, "model:testmodell-1.0", FAKE_CURL_CONTENT=CONTENT.decode() + "zu viel")
    assert r.returncode != 0 and "falsche Größe" in r.stderr
    assert not _target(box).exists()


def test_f3_base_installer_download_function_unchanged() -> None:
    text = (INSTALLER / "lib" / "local-media-download.sh").read_text()
    base = text[text.index("download_model() {"):text.index("download_catalog_file() {")]
    assert "--continue-at -" in base and "--proto" not in base


def test_f4_request_symlink_is_rejected_and_content_not_logged(box: dict) -> None:
    secret = box["tmp"] / "secret"
    secret.write_text("root:HASHZEILE-GEHEIM")
    (box["data"] / ".local_media_request").symlink_to(secret)
    r = subprocess.run(["bash", str(box["repo"] / "installer" / "local-media-ctl.sh")],
                       env=box["env"], capture_output=True, text=True, timeout=60)
    assert r.returncode != 0
    assert "GEHEIM" not in r.stdout + r.stderr
    assert secret.read_text() == "root:HASHZEILE-GEHEIM"
    assert not (box["data"] / ".local_media_request").is_symlink()
    assert "curl" not in _calls(box)


@pytest.mark.parametrize("raw", ["passwort123 geheim", "model:ABC$(id)", "x" * 64])
def test_f4_unknown_request_is_not_logged_raw(box: dict, raw: str) -> None:
    r = _ctl(box, raw)
    assert r.returncode != 0
    assert raw.replace(" ", "") not in r.stdout + r.stderr
    assert "Anfrage: <unbekannt>" in r.stdout or "Anfrage: model:<ungültig>" in r.stdout


def test_f6_catalog_lookup_runs_isolated(box: dict) -> None:
    text = (INSTALLER / "local-media-ctl.sh").read_text()
    assert 'python3 -I "$HH_REPO_DIR/installer/lib/local-media-catalog.py"' in text
    # Wirkung: ein Modul gleichen Namens im Skriptordner wird nicht geladen.
    (box["repo"] / "installer" / "lib" / "json.py").write_text('print("GEKAPERT")\nraise SystemExit(0)\n')
    r = _ctl(box, "model:testmodell-1.0")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "GEKAPERT" not in r.stdout + r.stderr
    assert _target(box).read_bytes() == CONTENT
