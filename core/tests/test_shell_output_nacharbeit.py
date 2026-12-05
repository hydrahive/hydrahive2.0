"""Ziel review-dez-2026-nacharbeit.md, Punkt 1 (b–e): volle Kopie begrenzt + geschwärzt, kein Blockieren der
Event-Loop, Marke ``--- stderr ---`` bleibt bei langer stderr. (K1/K2: tests/test_project_container_exec.py)"""
from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path

import pytest

from hydrahive.runner.dispatcher import to_tool_result_block
from hydrahive.tools import _launcher, _shell_output_file as sof
from hydrahive.tools._shell_output import STDERR_MARK, STDOUT_MARK
from hydrahive.tools.base import ToolResult

needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash nicht verfügbar")
TOKEN = "ghp_" + "Q" * 36                       # GitHub-PAT-Muster (redaction.SECRET_PATTERNS)
VALUE = "mein-ganz-geheimer-wert-4711"          # Secret-WERT ohne Muster (kommt aus dem Credential-Store)


def _tmp(data: bytes):
    f = tempfile.TemporaryFile()
    f.write(data)
    f.flush()
    return f


@pytest.fixture
def secrets():
    token = sof.use_secrets(lambda: {VALUE})
    yield
    sof.reset_secrets(token)


# --- K3: Kopie begrenzt, Anfang + Ende ----------------------------------------------------------------------------

def test_k3_kopie_ist_begrenzt_mit_anfang_und_ende(tmp_path, monkeypatch, secrets):
    monkeypatch.setattr(sof, "MAX_COPY", 200_000)
    monkeypatch.setattr(sof, "CHUNK", 16 * 1024)
    data = b"ANFANG-MARKE\n" + b"m" * 1_000_000 + b"\nENDE-MARKE\n"
    with _tmp(data) as f:
        path = sof.save_full(f, tmp_path, "r1", "stdout")
    assert path
    content = Path(path).read_bytes()
    assert len(content) <= 200_000
    assert content.startswith(b"ANFANG-MARKE\n") and content.endswith(b"\nENDE-MARKE\n")
    assert b"in der Mitte ausgelassen" in content


def test_k3_unter_der_grenze_bytegleich(tmp_path, secrets):
    data = bytes(range(256)) * 100 + "äöü €\n".encode()   # auch Binär/UTF-8 bleibt exakt
    with _tmp(data) as f:
        path = sof.save_full(f, tmp_path, "r2", "stdout")
    assert Path(path).read_bytes() == data


def test_k3_aufraeumen_alter_dateien_bleibt(tmp_path, monkeypatch, secrets):
    monkeypatch.setattr(sof, "KEEP_FILES", 3)
    for i in range(6):
        with _tmp(b"x") as f:
            sof.save_full(f, tmp_path, f"r{i}", "stdout")
    assert len(list((tmp_path / sof.OUTPUT_DIR).glob("*.log"))) == 3


# --- K4: keine Klartext-Secrets in der Datei ----------------------------------------------------------------------

def test_k4_token_muster_und_secret_werte_geschwaerzt(tmp_path, monkeypatch, secrets):
    monkeypatch.setattr(sof, "CHUNK", 4096)               # viele Stückgrenzen
    filler = b"z" * 4090
    data = (filler + f"token={TOKEN}\n".encode() + filler + f"pw {VALUE} ende\n".encode()) * 20
    with _tmp(data) as f:
        path = sof.save_full(f, tmp_path, "r3", "stdout")
    content = Path(path).read_text()
    assert TOKEN not in content and VALUE not in content
    assert content.count(sof.PLACEHOLDER) == 40
    assert "token=[REDACTED]" in content and "pw [REDACTED] ende" in content


def test_k4_secret_an_der_schnittkante_anfang_ende(tmp_path, monkeypatch, secrets):
    """Bei der Kürzung (Anfang + Ende) kann ein Secret halbiert werden – auch die Bruchstücke werden geschwärzt."""
    monkeypatch.setattr(sof, "MAX_COPY", 50_000)
    size = 200_000
    gap_len = len(sof._GAP.format(n=size, limit=50_000).encode())
    budget = 50_000 - gap_len - 2 * sof._SLACK
    head = int(budget * sof.HEAD_SHARE)
    tail = budget - head
    data = bytearray(b"-" * size)
    data[head - 10:head - 10 + len(VALUE)] = VALUE.encode()          # über die Kopf-Kante
    data[size - tail - 10:size - tail - 10 + len(VALUE)] = VALUE.encode()   # über die Schwanz-Kante
    with _tmp(bytes(data)) as f:
        path = sof.save_full(f, tmp_path, "r4", "stdout")
    content = Path(path).read_text()
    assert VALUE[:10] not in content and VALUE[10:] not in content
    assert len(content.encode()) <= 50_000


def test_k4_ordner_ist_fuer_git_ausgeschlossen(tmp_path, secrets):
    with _tmp(b"x") as f:
        sof.save_full(f, tmp_path, "r5", "stdout")
    assert (tmp_path / sof.OUTPUT_DIR / ".gitignore").read_text().splitlines()[-1] == "*"


@needs_bash
def test_k4_ende_zu_ende_dev_launcher(tmp_path, monkeypatch, secrets):
    """Echter Lauf: Ausgabe > READ_LIMIT mit Token → Datei im Workspace ohne Klartext-Token."""
    monkeypatch.setattr(_launcher, "READ_LIMIT", 1000)
    res = asyncio.run(_launcher.DevLauncher().run(
        f"echo {TOKEN}; echo {VALUE}; head -c 5000 /dev/zero | tr '\\0' y; echo", tmp_path, timeout=20))
    assert res.stdout_file
    content = Path(res.stdout_file).read_text()
    assert TOKEN not in content and VALUE not in content and content.count(sof.PLACEHOLDER) == 2


# --- K5: kein Blockieren der Event-Loop; --- stderr --- bleibt ----------------------------------------------------

@needs_bash
def test_k5_lesen_und_kopieren_in_to_thread(tmp_path, monkeypatch):
    calls: list[str] = []
    real = asyncio.to_thread

    async def spy(fn, *a, **kw):
        calls.append(getattr(fn, "__name__", repr(fn)))
        return await real(fn, *a, **kw)

    monkeypatch.setattr(_launcher.asyncio, "to_thread", spy)
    asyncio.run(_launcher.DevLauncher().run("echo hi; echo err >&2", tmp_path, timeout=10))
    assert calls.count("_read") == 2             # _read ruft save_full auf → beides im Thread


def test_k5_container_lesen_in_to_thread():
    import inspect

    from hydrahive.tools import _launcher_container
    src = inspect.getsource(_launcher_container.ContainerLauncher.run)
    assert "asyncio.to_thread(_read, out)" in src and "asyncio.to_thread(_read, err)" in src


def _shell_block(stdout: str, stderr: str, max_chars: int) -> str:
    res = ToolResult.ok({"exit_code": 1, "stdout": stdout, "stderr": stderr}, llm_format="shell")
    return to_tool_result_block("t1", res, max_chars=max_chars)["content"]


def test_k5_stderr_marke_bleibt_bei_langer_stderr():
    content = _shell_block("kurz", "E" * 100_000 + "\nLETZTER FEHLER", 10_000)
    assert len(content) <= 10_000
    assert STDOUT_MARK in content and STDERR_MARK in content and "kurz" in content
    assert content.endswith("LETZTER FEHLER")


def test_k5_beide_stroeme_lang_je_eigenes_budget():
    content = _shell_block("O" * 80_000 + "\nletzte stdout", "E" * 80_000 + "\nletzte stderr", 10_000)
    assert len(content) <= 10_000
    out, err = content.split(f"\n{STDERR_MARK}\n")
    assert out.endswith("letzte stdout") and err.endswith("letzte stderr")
    assert out.count("O") > 2000 and err.count("E") > 2000           # keiner der Ströme verdrängt den anderen


def test_k5_kurze_ausgabe_unveraendert():
    res = ToolResult.ok({"exit_code": 0, "stdout": "a\nb", "stderr": "w"}, llm_format="shell")
    assert to_tool_result_block("t1", res, max_chars=10_000)["content"] == res.to_llm()
