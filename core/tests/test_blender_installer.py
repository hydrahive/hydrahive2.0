"""73-blender.sh / 73-blender-uninstall.sh und der Runner (local-media-ctl.sh) wirklich ausführen.

Ersatz-Programme (nvidia-smi, curl, apt-get, sha256sum bleibt echt) im PATH; ein selbst gebautes „Blender-Archiv“
statt 380 MB aus dem Netz. So wird das echte Verhalten geprüft: Sperre, Prüfsumme, Entpacken, Start-Test.
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import stat
import subprocess
import tarfile
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[2] / "installer"
INSTALL = INSTALLER / "modules" / "73-blender.sh"
UNINSTALL = INSTALLER / "modules" / "73-blender-uninstall.sh"
CTL = INSTALLER / "local-media-ctl.sh"
VERSION = "9.9.9"
DOWNLOAD = "curl -fL"          # Download-Aufruf (das Wort curl steht auch in der apt-get-Paketliste)

SMI = """#!/usr/bin/env bash
echo "nvidia-smi $*" >> "$FAKE_LOG"
case "$*" in *memory.total*) echo "${FAKE_VRAM:-16311}" ;; *) echo "RTX" ;; esac
"""
NOOP = '#!/usr/bin/env bash\necho "$(basename "$0") $*" >> "$FAKE_LOG"\nexit 0\n'
# curl „lädt“ die vorbereitete Datei; schreibt URL ins Log.
CURL = """#!/usr/bin/env bash
echo "curl $*" >> "$FAKE_LOG"
out=""
while [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift 2 ;; *) shift ;; esac; done
[ "${FAKE_CURL_FAIL:-}" = 1 ] && exit 22
cp "$FAKE_ARCHIVE" "$out"
"""
# Fake-Blender im Archiv: meldet sich mit dem erwarteten Start-Test-Text (oder kaputt).
BLENDER = """#!/usr/bin/env bash
[ "${FAKE_BLENDER_BROKEN:-}" = 1 ] && { echo "error while loading shared libraries: libGL.so.1" >&2; exit 127; }
echo "HH_BLENDER_OK 9.9.9"
"""


def _exe(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _archive(path: Path) -> str:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tar:
        data = BLENDER.encode()
        info = tarfile.TarInfo(f"blender-{VERSION}-linux-x64/blender")
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    path.write_bytes(buf.getvalue())
    return hashlib.sha256(buf.getvalue()).hexdigest()


@pytest.fixture
def box(tmp_path: Path) -> dict:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _exe(bin_dir / "nvidia-smi", SMI)
    _exe(bin_dir / "curl", CURL)
    _exe(bin_dir / "apt-get", NOOP)
    archive = tmp_path / "archiv.tar.xz"
    sha = _archive(archive)
    root, cfg, data = tmp_path / "blender", tmp_path / "etc", tmp_path / "data"
    cfg.mkdir(); data.mkdir()
    env = {
        **os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_LOG": str(tmp_path / "calls.log"), "FAKE_ARCHIVE": str(archive),
        "HH_BLENDER_DIR": str(root), "HH_BLENDER_VERSION": VERSION, "HH_BLENDER_SHA256": sha,
        "HH_BLENDER_SKIP_ROOT_CHECK": "1", "HH_LOCAL_MEDIA_SKIP_ROOT_CHECK": "1",
        "HH_CONFIG_DIR": str(cfg), "HH_DATA_DIR": str(data),
        "HH_REPO_DIR": str(INSTALLER.parent),
    }
    return {"env": env, "root": root, "cfg": cfg, "data": data, "tmp": tmp_path, "sha": sha, "archive": archive}


def _run(script: Path, box: dict, **extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(script)], env={**box["env"], **extra}, capture_output=True, text=True, timeout=60)


def _calls(box: dict) -> str:
    log = box["tmp"] / "calls.log"
    return log.read_text() if log.exists() else ""


# ------------------------------------------------------------------ Sperre

def test_no_gpu_blocks_before_anything_is_done(box: dict) -> None:
    # Eigener PATH nur mit den nötigen Werkzeugen: ein echtes /usr/bin/nvidia-smi darf nicht mitzählen.
    tools = box["tmp"] / "nur-tools"
    tools.mkdir()
    for name in ("bash", "env", "dirname", "stat", "df", "awk", "tr", "grep", "sort", "tail", "uname", "id", "mktemp",
                 "install", "date", "cut", "head", "ls", "rm", "sed", "cat"):
        found = shutil.which(name)
        if found:
            (tools / name).symlink_to(found)
    assert not (tools / "nvidia-smi").exists()
    r = _run(INSTALL, box, PATH=str(tools))
    assert r.returncode != 0 and "Keine NVIDIA-GPU" in r.stderr
    assert DOWNLOAD not in _calls(box) and not box["root"].exists()


def test_small_gpu_is_blocked_and_nothing_is_downloaded(box: dict) -> None:
    r = _run(INSTALL, box, FAKE_VRAM="4096")
    assert r.returncode != 0 and "5000" in r.stderr and "4096" in r.stderr
    assert DOWNLOAD not in _calls(box) and "apt-get" not in _calls(box) and not box["root"].exists()


def test_exactly_5_gb_is_allowed(box: dict) -> None:
    assert _run(INSTALL, box, FAKE_VRAM="5120").returncode == 0


def test_unreadable_vram_is_reported_not_silent(box: dict) -> None:
    r = _run(INSTALL, box, FAKE_VRAM="?")
    assert r.returncode != 0 and "Grafikspeicher nicht ermittelbar" in r.stderr


def test_force_overrides_the_block(box: dict) -> None:
    assert _run(INSTALL, box, FAKE_VRAM="1024", HH_BLENDER_FORCE="1").returncode == 0


# ------------------------------------------------------------------ Installation

def test_install_downloads_verifies_extracts_and_starts(box: dict) -> None:
    r = _run(INSTALL, box)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (box["root"] / VERSION / "blender").is_file()
    assert os.path.realpath(box["root"] / "current") == str(box["root"] / VERSION)
    assert f"blender-{VERSION}-linux-x64.tar.xz" in _calls(box)
    assert "download.blender.org/release/Blender9.9/" in _calls(box)
    assert "Blender läuft: 9.9.9" in r.stdout
    assert [p.name for p in box["root"].iterdir() if p.name.startswith(".dl")] == []      # Temp aufgeräumt


def test_wrong_checksum_installs_nothing(box: dict) -> None:
    r = _run(INSTALL, box, HH_BLENDER_SHA256="0" * 64)
    assert r.returncode != 0 and "SHA-256 stimmt nicht" in r.stderr
    assert not (box["root"] / VERSION).exists() and not (box["root"] / "current").exists()


def test_download_failure_is_reported(box: dict) -> None:
    r = _run(INSTALL, box, FAKE_CURL_FAIL="1")
    assert r.returncode != 0 and "Download fehlgeschlagen" in r.stderr
    assert not (box["root"] / "current").exists()


def test_broken_blender_fails_the_start_test(box: dict) -> None:
    r = _run(INSTALL, box)                                       # erst sauber installieren
    assert r.returncode == 0
    r = _run(INSTALL, box, FAKE_BLENDER_BROKEN="1")              # vorhanden → Start-Test schlägt fehl
    assert r.returncode != 0 and "Blender startet nicht" in r.stderr and "libGL.so.1" in r.stderr


def test_second_run_does_not_download_again(box: dict) -> None:
    _run(INSTALL, box)
    (box["tmp"] / "calls.log").write_text("")
    r = _run(INSTALL, box)
    assert r.returncode == 0 and "schon vorhanden" in r.stdout and DOWNLOAD not in _calls(box)


def test_old_versions_are_removed_on_update(box: dict) -> None:
    old = box["root"] / "1.0.0"
    old.mkdir(parents=True)
    (old / "blender").write_text("alt")
    assert _run(INSTALL, box).returncode == 0
    assert not old.exists() and (box["root"] / VERSION).exists()


def test_unknown_version_without_checksum_is_refused(box: dict) -> None:
    env = {k: v for k, v in box["env"].items() if k != "HH_BLENDER_SHA256"}
    r = subprocess.run(["bash", str(INSTALL)], env={**env, "HH_BLENDER_VERSION": "7.7.7"},
                       capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "HH_BLENDER_SHA256" in r.stderr and DOWNLOAD not in _calls(box)


@pytest.mark.parametrize("bad", ["../../etc", "4.5", "4.5.17; rm -rf /", "$(id)", "latest", " 4.5.17"])
def test_version_is_validated(box: dict, bad: str) -> None:
    r = _run(INSTALL, box, HH_BLENDER_VERSION=bad)
    assert r.returncode != 0 and DOWNLOAD not in _calls(box)


def test_default_pin_is_the_verified_release() -> None:
    text = INSTALL.read_text()
    assert "DEFAULT_VERSION=4.5.17" in text
    assert "DEFAULT_SHA256=b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d" in text


def test_symlinked_root_is_refused(box: dict) -> None:
    target = box["tmp"] / "fremd"
    target.mkdir()
    box["root"].symlink_to(target)
    r = _run(INSTALL, box)
    assert r.returncode != 0 and "Symlink" in r.stderr and list(target.iterdir()) == []


# ------------------------------------------------------------------ Entfernen

def test_uninstall_removes_everything(box: dict) -> None:
    _run(INSTALL, box)
    r = _run(UNINSTALL, box)
    assert r.returncode == 0 and not box["root"].exists()


def test_uninstall_without_install_is_fine(box: dict) -> None:
    assert _run(UNINSTALL, box).returncode == 0


@pytest.mark.parametrize("root", ["/", "relativ/pfad"])
def test_uninstall_refuses_dangerous_root(box: dict, root: str) -> None:
    r = _run(UNINSTALL, box, HH_BLENDER_DIR=root)
    assert r.returncode != 0


def test_uninstall_refuses_foreign_directory(box: dict) -> None:
    box["root"].mkdir()
    (box["root"] / "wichtig.txt").write_text("nicht löschen")
    r = _run(UNINSTALL, box)
    assert r.returncode != 0 and "sieht nicht nach Blender aus" in r.stderr
    assert (box["root"] / "wichtig.txt").exists()


# ------------------------------------------------------------------ Runner (gemeinsam mit Local Media)

def _ctl(box: dict, word: str, **extra: str) -> subprocess.CompletedProcess:
    (box["data"] / ".local_media_request").write_text(word)
    env = {**box["env"], **extra}
    return subprocess.run(["bash", str(CTL)], env=env, capture_output=True, text=True, timeout=90)


def test_ctl_install_sets_marker_and_consumes_request(box: dict) -> None:
    r = _ctl(box, "blender-install")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (box["cfg"] / "blender.enabled").exists() and not (box["cfg"] / "local-media.enabled").exists()
    assert "FERTIG: blender-install ok" in r.stdout
    assert not (box["data"] / ".local_media_request").exists()


def test_ctl_failed_install_leaves_no_marker(box: dict) -> None:
    r = _ctl(box, "blender-install", FAKE_VRAM="1024")
    assert r.returncode != 0 and not (box["cfg"] / "blender.enabled").exists()
    assert "FEHLER: blender-install fehlgeschlagen" in r.stdout
    assert not (box["data"] / ".local_media_request").exists()


def test_ctl_uninstall_removes_marker_and_program(box: dict) -> None:
    _ctl(box, "blender-install")
    r = _ctl(box, "blender-uninstall")
    assert r.returncode == 0 and not (box["cfg"] / "blender.enabled").exists() and not box["root"].exists()
    assert "FERTIG: blender-uninstall ok" in r.stdout


@pytest.mark.parametrize("word", ["blender-install; rm -rf /", "blender", "blender-install extra", "BLENDER-INSTALL",
                                  "blender-", "../blender-install", "blender-update"])
def test_ctl_rejects_lookalikes(box: dict, word: str) -> None:
    r = _ctl(box, word)
    assert r.returncode == 2 and not box["root"].exists()
    assert DOWNLOAD not in _calls(box) and not (box["cfg"] / "blender.enabled").exists()
    assert "unbekannte Anfrage verworfen" in r.stdout
