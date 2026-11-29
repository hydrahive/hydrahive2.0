"""Install/Update füllen den Modul-Hub-Cache (Review-Welle 1, Etappe D, D1/D4).

Der Kern repariert das Pflichtmodul `tasks` beim Start aus dem Hub-Cache
($HH_DATA_DIR/.module-cache/hub). Damit das auch ohne Netz klappt, holen Install
und Update den Cache – auf Linux (install.sh → modules/30-python.sh, update.sh)
und macOS (install-mac.sh → modules-mac/30-python.sh, update-mac.sh).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
INSTALLER = REPO / "installer"
HELPER = INSTALLER / "lib" / "module-hub-cache.sh"
PIP_LINE = re.compile(r"pip\"? install(?: --quiet)? -e \"\$HH_REPO_DIR/core\"")


@pytest.mark.parametrize("script", [
    "update.sh", "update-mac.sh", "modules/30-python.sh", "modules-mac/30-python.sh",
])
def test_skript_fuellt_hub_cache_nach_pip_install(script):
    text = (INSTALLER / script).read_text()
    assert "lib/module-hub-cache.sh" in text, f"{script} bindet den Helfer nicht ein"
    pip = PIP_LINE.search(text)
    call = text.find("hh_module_hub_cache ")
    assert pip and call > pip.end(), f"{script}: Hub-Cache muss NACH pip install -e core kommen (braucht das Paket)"


@pytest.mark.parametrize("installer,module", [
    ("install.sh", "modules/30-python.sh"),
    ("install-mac.sh", "modules-mac/30-python.sh"),
])
def test_installer_ruft_python_modul_mit_hub_cache_auf(installer, module):
    assert module in (INSTALLER / installer).read_text()


@pytest.mark.parametrize("script", [
    HELPER, INSTALLER / "update.sh", INSTALLER / "update-mac.sh",
    INSTALLER / "modules" / "30-python.sh", INSTALLER / "modules-mac" / "30-python.sh",
])
def test_bash_syntax(script):
    assert subprocess.run(["bash", "-n", str(script)], capture_output=True).returncode == 0


def _fake_repo(tmp_path: Path, exit_code: int) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    log = tmp_path / "py.log"
    py = repo / ".venv" / "bin" / "python"
    py.write_text(f'#!/bin/bash\necho "args=$* data=$HH_DATA_DIR home=$HOME cwd=$PWD" >> "{log}"\nexit {exit_code}\n')
    py.chmod(0o755)
    return repo, log


def _run_helper(repo: Path, data: Path, user: str, home: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", f'set -euo pipefail; source "{HELPER}"; hh_module_hub_cache "$1" "$2" "$3" "$4"; echo RC=$?',
         "_", str(repo), str(data), user, home],
        capture_output=True, text=True, env={**os.environ},
    )


def test_helfer_ruft_prefetch_mit_datenverzeichnis_auf(tmp_path):
    repo, log = _fake_repo(tmp_path, 0)
    user = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
    r = _run_helper(repo, tmp_path / "data", user, str(tmp_path / "home"))
    assert r.returncode == 0 and "RC=0" in r.stdout
    line = log.read_text()
    assert "-m hydrahive.modules.hub_prefetch" in line
    assert f"data={tmp_path / 'data'}" in line
    assert f"cwd={repo}" in line


def test_helfer_bricht_ohne_netz_nicht_ab(tmp_path):
    """Prefetch scheitert (z. B. kein Netz) → Install/Update läuft trotz set -e weiter."""
    repo, _ = _fake_repo(tmp_path, 1)
    user = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
    r = _run_helper(repo, tmp_path / "data", user, str(tmp_path / "home"))
    assert r.returncode == 0 and "RC=0" in r.stdout
    assert "vorhandener Cache bleibt" in r.stdout


def test_helfer_ohne_venv_ueberspringt(tmp_path):
    r = _run_helper(tmp_path / "leer", tmp_path / "data", "nobody", "/tmp")
    assert r.returncode == 0 and "übersprungen" in r.stdout


def test_helfer_bash32_tauglich():
    """macOS /bin/bash 3.2: keine Arrays/assoziativen Arrays/${var,,} im Helfer."""
    text = HELPER.read_text()
    assert "declare -A" not in text and "[@]" not in text and ",," not in text and "^^" not in text


def test_hub_prefetch_meldet_version_und_ruft_refresh(mod_env, monkeypatch, capsys):
    import json

    from hydrahive.modules import hub_client, hub_prefetch

    called: list[bool] = []

    def fake_refresh():
        called.append(True)
        t = mod_env / "hub" / "tasks"
        t.mkdir(parents=True)
        (t / "manifest.json").write_text(json.dumps({"id": "tasks", "name": "Aufgaben", "version": "1.6.0"}))

    monkeypatch.setattr(hub_client, "refresh", fake_refresh)
    assert hub_prefetch.main() == 0
    assert called == [True]
    assert "tasks 1.6.0" in capsys.readouterr().out


def test_hub_prefetch_ohne_netz_exit_0(mod_env, monkeypatch, capsys):
    from hydrahive.modules import hub_client, hub_prefetch

    monkeypatch.setattr(hub_client, "refresh", lambda: None)   # refresh loggt Fehler selbst, wirft nie
    assert hub_prefetch.main() == 0
    assert "fehlt" in capsys.readouterr().out
