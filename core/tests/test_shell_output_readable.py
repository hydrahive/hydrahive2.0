"""Shell-Ausgabe für das Modell lesbar (Ziel review-dez-2026.md, Auftrag 3, G1–G4).

Vorher: shell_exec-Dict per json.dumps → mehrzeilige Ausgabe als eine Zeile mit \\n; Kürzung nur vorn (Ende/stderr
weg); Timeout lieferte stdout=""; die Temp-Datei wurde komplett in den RAM gelesen.
"""
from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import pytest

from hydrahive.runner.dispatcher import to_tool_result_block
from hydrahive.tools import _launcher, shell
from hydrahive.tools._launcher import DevLauncher, LaunchResult, set_launcher
from hydrahive.tools.base import ToolContext, ToolResult

needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash nicht verfügbar")


class _Fake:
    def __init__(self, res: LaunchResult):
        self.res = res

    async def run(self, cmd, cwd, timeout=60, env=None):
        return self.res


@pytest.fixture
def fake(monkeypatch):
    def use(res: LaunchResult):
        set_launcher(_Fake(res))
    monkeypatch.setattr(shell, "_build_env", lambda ctx: {})
    yield use
    set_launcher(DevLauncher())


def _exec(tmp_path: Path, cmd="x", timeout=60) -> ToolResult:
    ctx = ToolContext(session_id="s", agent_id="", user_id="u", workspace=tmp_path)
    return asyncio.run(shell._execute({"cmd": cmd, "timeout": timeout}, ctx))


# ── G1 ─────────────────────────────────────────────────────────────────────

def test_g1_klartext_mit_echten_zeilenumbruechen(fake, tmp_path):
    fake(LaunchResult(exit_code=0, stdout="zeile1\nzeile2\n", stderr="warnung\n"))
    res = _exec(tmp_path)
    text = res.to_llm()
    assert text.startswith("exit_code: 0\n")
    assert "zeile1\nzeile2" in text and "\\n" not in text
    assert text.index("--- stdout ---") < text.index("zeile1") < text.index("--- stderr ---") < text.index("warnung")
    # Dict für Oberfläche/DB bleibt
    assert res.output == {"exit_code": 0, "stdout": "zeile1\nzeile2\n", "stderr": "warnung\n"}


def test_g1_andere_tools_unveraendert():
    assert ToolResult.ok({"k": 1}).to_llm() == json.dumps({"k": 1}, indent=2, ensure_ascii=False)
    assert ToolResult.ok({"exit_code": 0, "stdout": "a"}).to_llm().startswith("{")   # ohne Hook: JSON


def test_g1_timeout_text_hat_fehler_und_ausgabe(fake, tmp_path):
    fake(LaunchResult(exit_code=-1, stdout="bisher\n", stderr="Timeout nach 5s", timed_out=True))
    res = _exec(tmp_path, timeout=5)
    assert not res.success
    text = res.to_llm()
    assert text.startswith("FEHLER: Timeout nach 5s\nexit_code: -1\n")
    assert "timed_out: true" in text and "bisher" in text


# ── G2 ─────────────────────────────────────────────────────────────────────

def test_g2_kuerzung_behaelt_anfang_und_ende(fake, tmp_path):
    out = "ANFANG\n" + "x" * 50_000 + "\nletzte stdout-zeile\n"
    fake(LaunchResult(exit_code=2, stdout=out, stderr="Error: am Ende kaputt\n"))
    block = to_tool_result_block("t1", _exec(tmp_path), max_chars=12_000)
    c = block["content"]
    assert c.startswith("exit_code: 2\n") and "ANFANG" in c
    assert "letzte stdout-zeile" in c and c.rstrip().endswith("Error: am Ende kaputt")
    assert "abgeschnitten" in c and "tool_result_max_chars=12000" in c
    assert len(c) < 12_000 + 300


def test_g2_aufteilung_30_70():
    r = ToolResult.ok("A" * 10_000 + "B" * 10_000)
    c = to_tool_result_block("t", r, max_chars=1_000)["content"]
    assert c.startswith("A" * 300) and not c.startswith("A" * 301)
    assert c.endswith("B" * 700)


def test_g2_kurze_ausgabe_unveraendert():
    assert to_tool_result_block("t", ToolResult.ok("kurz"), max_chars=1_000)["content"] == "kurz"


# ── G3 ─────────────────────────────────────────────────────────────────────

@needs_bash
def test_g3_timeout_liefert_bisherige_ausgabe(tmp_path):
    res = asyncio.run(DevLauncher().run("echo vor-dem-haenger; echo fehler-bisher >&2; sleep 30",
                                        cwd=tmp_path, timeout=1))
    assert res.timed_out and res.exit_code == -1
    assert "vor-dem-haenger" in res.stdout
    assert "fehler-bisher" in res.stderr and "Timeout nach 1s" in res.stderr


# ── G4 ─────────────────────────────────────────────────────────────────────

@needs_bash
def test_g4_grosse_ausgabe_nur_ende_im_speicher_datei_im_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(_launcher, "READ_LIMIT", 100_000)
    res = asyncio.run(DevLauncher().run("head -c 300000 /dev/zero | tr '\\0' a; echo; echo ENDE",
                                        cwd=tmp_path, timeout=30))
    assert res.exit_code == 0
    assert len(res.stdout.encode()) < 100_000 + 300
    assert res.stdout.rstrip().endswith("ENDE") and "ausgelassen" in res.stdout
    p = Path(res.stdout_file)
    assert p.is_file() and tmp_path.resolve() in p.resolve().parents
    assert p.stat().st_size >= 300_000
    assert res.stderr_file is None


@needs_bash
def test_g4_kleine_ausgabe_keine_datei(tmp_path):
    res = asyncio.run(DevLauncher().run("echo hallo", cwd=tmp_path, timeout=10))
    assert res.stdout == "hallo\n" and res.stdout_file is None
    assert not (tmp_path / ".hydrahive").exists()


def test_g4_pfad_im_ergebnis(fake, tmp_path):
    fake(LaunchResult(exit_code=0, stdout="[…]ende", stderr="", stdout_file="/ws/.hydrahive/shell-output/a.stdout.log"))
    res = _exec(tmp_path)
    assert res.output["stdout_file"] == "/ws/.hydrahive/shell-output/a.stdout.log"
    assert "stdout_file: /ws/.hydrahive/shell-output/a.stdout.log" in res.to_llm().split("--- stdout ---")[0]
