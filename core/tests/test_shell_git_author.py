"""Etappe 2 (docs/specs/instance-identity.md): shell_exec setzt GIT_AUTHOR/COMMITTER_* pro Agent.

Erst gemockter Launcher (prüft die weitergereichte env), dann ein echter `git commit` in einem
Temp-Repo über den vollen shell_exec-Pfad (zeigt den Agent-Autor statt der repo-lokalen config).
"""
from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import pytest

from hydrahive.tools import shell
from hydrahive.tools._launcher import LaunchResult, set_launcher
from hydrahive.tools.base import ToolContext


class FakeLauncher:
    def __init__(self, result: LaunchResult | None = None):
        self.calls: list[dict] = []
        self.result = result or LaunchResult(exit_code=0, stdout="ok", stderr="")

    async def run(self, cmd: str, cwd: Path, timeout: int = 60, env: dict | None = None):
        self.calls.append({"cmd": cmd, "cwd": cwd, "timeout": timeout, "env": env or {}})
        return self.result


def _ctx(workspace: Path, agent_id: str = "a-test") -> ToolContext:
    return ToolContext(session_id="s1", agent_id=agent_id, user_id="u1", workspace=workspace)


def _run(args: dict, ctx: ToolContext):
    return asyncio.run(shell._execute(args, ctx))


@pytest.fixture
def launcher():
    fake = FakeLauncher()
    set_launcher(fake)
    yield fake
    from hydrahive.tools._launcher import DevLauncher
    set_launcher(DevLauncher())


@pytest.fixture
def fake_agent(monkeypatch):
    """`agent_config.get(agent_id)` liefert ein Agenten-Dict nur für `a-test`."""
    from hydrahive.agents import config as agent_config

    def fake_get(agent_id):
        if agent_id == "a-test":
            return {"id": "a-test", "name": "TestBuddy"}
        return None

    monkeypatch.setattr(agent_config, "get", fake_get)


# ---------- Env, über den gemockten Launcher geprüft ----------

def test_shell_exec_setzt_git_author_env(launcher, fake_agent, tmp_path, monkeypatch):
    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    _run({"cmd": "echo hallo"}, _ctx(tmp_path))
    env = launcher.calls[0]["env"]
    assert env["GIT_AUTHOR_NAME"] == "TestBuddy (hydrahome)"
    assert env["GIT_AUTHOR_EMAIL"] == "a-test@hydrahome.hydrahive.local"
    assert env["GIT_COMMITTER_NAME"] == env["GIT_AUTHOR_NAME"]
    assert env["GIT_COMMITTER_EMAIL"] == env["GIT_AUTHOR_EMAIL"]


def test_shell_exec_email_nutzt_nur_die_agent_id_nicht_den_namen(launcher, fake_agent, tmp_path, monkeypatch):
    """Spec: Agent-Namen nicht in der E-Mail verwenden — nur die ID (eindeutig, auch bei Namensgleichheit)."""
    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    _run({"cmd": "echo hallo"}, _ctx(tmp_path))
    env = launcher.calls[0]["env"]
    assert "testbuddy" not in env["GIT_AUTHOR_EMAIL"].lower()
    assert env["GIT_AUTHOR_EMAIL"].startswith("a-test@")


def test_shell_exec_ohne_agenten_config_setzt_kein_git_env(launcher, tmp_path, monkeypatch):
    """Unbekannte agent_id (z.B. Master ohne agent_id=""): kein Eintrag — bisheriges Verhalten bleibt
    (Git nimmt repo-lokale/globale config)."""
    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    _run({"cmd": "echo hallo"}, _ctx(tmp_path, agent_id=""))
    env = launcher.calls[0]["env"]
    assert "GIT_AUTHOR_NAME" not in env
    assert "GIT_AUTHOR_EMAIL" not in env


def test_shell_exec_saeubert_steuerzeichen_und_spitzklammern_im_namen(launcher, tmp_path, monkeypatch):
    from hydrahive.agents import config as agent_config

    monkeypatch.setattr(agent_config, "get",
                        lambda agent_id: {"id": agent_id, "name": "Böse<evil@x.com>\nName"} if agent_id == "a-evil" else None)
    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    _run({"cmd": "echo hallo"}, _ctx(tmp_path, agent_id="a-evil"))
    env = launcher.calls[0]["env"]
    assert "<" not in env["GIT_AUTHOR_NAME"] and ">" not in env["GIT_AUTHOR_NAME"]
    assert "\n" not in env["GIT_AUTHOR_NAME"]


def test_shell_exec_leerer_name_nach_saeuberung_faellt_zurueck(launcher, tmp_path, monkeypatch):
    from hydrahive.agents import config as agent_config

    monkeypatch.setattr(agent_config, "get",
                        lambda agent_id: {"id": agent_id, "name": "<<<>>>"} if agent_id == "a-weird" else None)
    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    _run({"cmd": "echo hallo"}, _ctx(tmp_path, agent_id="a-weird"))
    env = launcher.calls[0]["env"]
    assert env["GIT_AUTHOR_NAME"] == "HydraHive-Agent (hydrahome)"


def test_shell_exec_instance_name_steckt_in_name_und_mail(launcher, fake_agent, tmp_path, monkeypatch):
    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahive-vps")
    _run({"cmd": "echo hallo"}, _ctx(tmp_path))
    env = launcher.calls[0]["env"]
    assert env["GIT_AUTHOR_NAME"] == "TestBuddy (hydrahive-vps)"
    assert env["GIT_AUTHOR_EMAIL"] == "a-test@hydrahive-vps.hydrahive.local"


# ---------- Echtlauf: git commit im Temp-Repo über den vollen shell_exec-Pfad ----------

def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def test_echter_git_commit_zeigt_agenten_autor_statt_repo_config(fake_agent, tmp_path, monkeypatch):
    """Env hat bei Git Vorrang vor `git config user.*` — das Repo trägt bewusst eine andere (die übliche
    feste „Hydrahive DEV Agent“-Einstellung), der Commit muss trotzdem den Agenten-Autor zeigen."""
    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "Hydrahive DEV Agent")
    _git(repo, "config", "user.email", "agent@hydrahive.dev")
    (repo / "datei.txt").write_text("hallo\n", encoding="utf-8")

    result = _run({"cmd": "git add -A && git commit -m 'Testcommit über shell_exec'"}, _ctx(repo))
    assert result.success, result.error

    log = subprocess.run(["git", "log", "--format=%an <%ae>", "-1"], cwd=repo,
                         capture_output=True, text=True, check=True).stdout.strip()
    assert log == "TestBuddy (hydrahome) <a-test@hydrahome.hydrahive.local>"
    assert "Hydrahive DEV Agent" not in log
