"""72-local-media.sh / setup-local-media.sh: Docker-Daemon und GPU-Runtime reparieren.

Fall aus der Praxis: Docker und NVIDIA-Toolkit sind installiert, aber der Daemon
ist aus und die Runtime nie in daemon.json eingetragen. Früher meldete das Skript
nur „Runtime nicht funktionsfähig“; jetzt richtet es alles selbst ein.
Ersatz-Programme im PATH schreiben ihre Aufrufe mit (kein echtes Docker/systemctl).
"""
from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = {
    "installer": ROOT / "installer" / "modules" / "72-local-media.sh",
    "node": ROOT / "node-agent" / "scripts" / "setup-local-media.sh",
}

# docker: „info“ klappt erst, wenn der Daemon (Flag-Datei) gestartet wurde.
DOCKER = """#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
case "$1" in
  info)
    [ -e "$DAEMON_FLAG" ] || { echo "Cannot connect to the Docker daemon" >&2; exit 1; }
    case "$*" in *Runtimes*) [ -e "$RUNTIME_FLAG" ] && echo '{"nvidia":{}}' || echo '{"runc":{}}';; esac
    exit 0 ;;
  run) echo "${FAKE_RUN_MSG:-}" >&2; exit "${FAKE_RUN_RC:-1}" ;;
esac
exit 0
"""
SYSTEMCTL = """#!/usr/bin/env bash
echo "systemctl $*" >> "$FAKE_LOG"
case "$1" in
  start) [ "${FAKE_DAEMON_BROKEN:-}" = 1 ] || touch "$DAEMON_FLAG" ;;
  restart) [ "${FAKE_DAEMON_BROKEN:-}" = 1 ] || touch "$DAEMON_FLAG" "$RUNTIME_FLAG" ;;
esac
exit 0
"""
CTK = """#!/usr/bin/env bash
echo "nvidia-ctk $*" >> "$FAKE_LOG"
touch "$RUNTIME_FLAG_PENDING"
exit 0
"""
SMI = """#!/usr/bin/env bash
case "$*" in *memory.total*) echo 16311 ;; *) echo "RTX 5060 Ti" ;; esac
"""
NOOP = '#!/usr/bin/env bash\necho "$(basename "$0") $*" >> "$FAKE_LOG"\nexit 0\n'


def _exe(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def box(tmp_path: Path) -> dict:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _exe(bin_dir / "docker", DOCKER)
    _exe(bin_dir / "systemctl", SYSTEMCTL)
    _exe(bin_dir / "nvidia-ctk", CTK)
    _exe(bin_dir / "nvidia-smi", SMI)
    for name in ("apt-get", "curl", "gpg"):
        _exe(bin_dir / name, NOOP)
    media = tmp_path / "media"
    media.mkdir()
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_LOG": str(tmp_path / "calls.log"),
        "DAEMON_FLAG": str(tmp_path / "daemon"),
        "RUNTIME_FLAG": str(tmp_path / "runtime"),
        "RUNTIME_FLAG_PENDING": str(tmp_path / "pending"),
        "HH_MEDIA_ROOT": str(media),
        "HH_MEDIA_FORCE": "1",
        "HH_LOCAL_MEDIA_SKIP_ROOT_CHECK": "1",
        "HH_DOCKER_WAIT_SECS": "1",
    }
    return {"env": env, "tmp": tmp_path}


def _run(name: str, box: dict, **extra: str) -> subprocess.CompletedProcess:
    shell = "bash" if name == "installer" else "sh"
    script = SCRIPTS[name]
    if name == "node":  # prüft id -u; als Nicht-root nur per Wrapper testbar
        script = box["tmp"] / "node.sh"
        text = SCRIPTS["node"].read_text().replace('[ "$(id -u)" -eq 0 ]', "true")
        script.write_text(text)
    return subprocess.run([shell, str(script)], env={**box["env"], **extra},
                          capture_output=True, text=True, timeout=60)


def _calls(box: dict) -> str:
    log = box["tmp"] / "calls.log"
    return log.read_text() if log.exists() else ""


@pytest.mark.parametrize("name", ["installer", "node"])
def test_stopped_daemon_is_configured_and_started(box: dict, name: str) -> None:
    r = _run(name, box)  # GPU-Test schlägt am Ende absichtlich fehl (FAKE_RUN_RC=1)
    calls = _calls(box)
    assert "nvidia-ctk runtime configure --runtime=docker" in calls
    assert "systemctl enable docker" in calls
    assert "systemctl start docker" in calls
    assert "docker run --rm --gpus all" in calls  # Daemon war erreichbar → Test lief
    assert r.returncode != 0


@pytest.mark.parametrize("name", ["installer", "node"])
def test_running_daemon_without_nvidia_runtime_is_restarted(box: dict, name: str) -> None:
    Path(box["env"]["DAEMON_FLAG"]).touch()
    _run(name, box)
    assert "systemctl restart docker" in _calls(box)
    assert "systemctl start docker" not in _calls(box)


@pytest.mark.parametrize("name", ["installer", "node"])
def test_healthy_runtime_is_not_restarted(box: dict, name: str) -> None:
    Path(box["env"]["DAEMON_FLAG"]).touch()
    Path(box["env"]["RUNTIME_FLAG"]).touch()
    _run(name, box)
    calls = _calls(box)
    assert "systemctl restart" not in calls and "systemctl start" not in calls


@pytest.mark.parametrize("name", ["installer", "node"])
def test_daemon_that_cannot_start_gives_clear_error(box: dict, name: str) -> None:
    r = _run(name, box, FAKE_DAEMON_BROKEN="1")
    assert r.returncode != 0
    assert "Docker-Daemon läuft nicht" in r.stderr
    assert "docker run" not in _calls(box)


@pytest.mark.parametrize("name", ["installer", "node"])
def test_gpu_test_failure_shows_docker_output(box: dict, name: str) -> None:
    Path(box["env"]["DAEMON_FLAG"]).touch()
    Path(box["env"]["RUNTIME_FLAG"]).touch()
    r = _run(name, box, FAKE_RUN_MSG="could not select device driver")
    assert r.returncode != 0
    assert "could not select device driver" in r.stderr
    assert "GPU-Test im Docker-Container fehlgeschlagen" in r.stderr
