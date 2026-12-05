"""Ziel review-dez-2026-teil2.md, Punkt 1 (Security-Review #896): volle shell_exec-Kopie.

N1/S1 Symlink im Ablageordner → nichts außerhalb des Workspace schreiben/löschen; M1/S2 lange Secret-Werte über
Stückgrenzen; M2/S3 Muster-Token an den Schnittkanten (Anfang/Ende); N4/S4 Aufräumen zählt Läufe, nicht Dateien.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from hydrahive.tools import _shell_output_file as sof

# GitHub-PAT-Muster mit lauter verschiedenen Zeichen: jedes 6er-Bruchstück ist eindeutig
TOKEN = "ghp_" + "aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xYzCDe"


def _tmp(data: bytes):
    f = tempfile.TemporaryFile()
    f.write(data)
    f.flush()
    return f


def _fragments(secret: str, n: int = sof.MIN_FRAGMENT) -> list[str]:
    return [secret[i:i + n] for i in range(len(secret) - n + 1)]


@pytest.fixture
def no_values():
    token = sof.use_secrets(lambda: set())
    yield
    sof.reset_secrets(token)


# --- S1: Symlink ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("link", [".hydrahive", ".hydrahive/shell-output"])
def test_s1_symlink_ablage_schreibt_und_loescht_nichts_ausserhalb(tmp_path, monkeypatch, no_values, link):
    ws, outside = tmp_path / "ws", tmp_path / "fremd"
    ws.mkdir()
    outside.mkdir()
    (outside / "shell-output").mkdir()
    for d in (outside, outside / "shell-output"):
        (d / "wichtig.log").write_text("fremd")
    (ws / link).parent.mkdir(parents=True, exist_ok=True)
    os.symlink(outside, ws / link)
    monkeypatch.setattr(sof, "KEEP_FILES", 0)          # Aufräumen würde sofort alles löschen
    before = sorted(p.relative_to(outside) for p in outside.rglob("*"))
    with _tmp(b"x" * 100) as f:
        assert sof.save_full(f, ws, "r1", "stdout") is None
    assert sorted(p.relative_to(outside) for p in outside.rglob("*")) == before
    assert (outside / "wichtig.log").read_text() == "fremd"


def test_s1_gitignore_symlink_wird_nicht_beschrieben(tmp_path, no_values):
    target_dir = tmp_path / sof.OUTPUT_DIR
    target_dir.mkdir(parents=True)
    victim = tmp_path.parent / f"{tmp_path.name}-opfer.txt"
    os.symlink(victim, target_dir / ".gitignore")          # hängender Link nach draußen
    with _tmp(b"x") as f:
        sof.save_full(f, tmp_path, "r1", "stdout")
    assert not victim.exists()


def test_s1_cleanup_loescht_nur_regulaere_dateien(tmp_path, monkeypatch, no_values):
    target_dir = tmp_path / sof.OUTPUT_DIR
    target_dir.mkdir(parents=True)
    victim = tmp_path / "opfer.txt"
    victim.write_text("bleibt")
    os.symlink(victim, target_dir / "alt.stdout.log")
    os.utime(target_dir / "alt.stdout.log", (1, 1), follow_symlinks=False)
    monkeypatch.setattr(sof, "KEEP_FILES", 1)
    with _tmp(b"x") as f:
        assert sof.save_full(f, tmp_path, "neu", "stdout")
    assert victim.read_text() == "bleibt" and (target_dir / "alt.stdout.log").is_symlink()


def test_s1_normaler_workspace_unveraendert(tmp_path, no_values):
    with _tmp(b"hallo\n") as f:
        path = sof.save_full(f, tmp_path, "r1", "stdout")
    assert Path(path).read_bytes() == b"hallo\n"


# --- S2: Wert > 16 KiB über Stückgrenze ----------------------------------------------------------------------------

@pytest.mark.parametrize("pre", [0, 17_000, 18_500, 20_000, 37_000, 39_000])
def test_s2_langer_secret_wert_ueber_stueckgrenze(tmp_path, monkeypatch, pre):
    monkeypatch.setattr(sof, "CHUNK", 4096)
    value = "".join(chr(ord("a") + (i * 7) % 26) for i in range(20 * 1024))      # 20 KiB, kein Muster
    data = ("-" * pre + value + "-" * 30_000 + value + "-" * 3000).encode()
    token = sof.use_secrets(lambda: {value})
    try:
        with _tmp(data) as f:
            path = sof.save_full(f, tmp_path, "r1", "stdout")
    finally:
        sof.reset_secrets(token)
    content = Path(path).read_text()
    assert value[:64] not in content and value[-64:] not in content
    assert content.count(sof.PLACEHOLDER) == 2


# --- S3: Muster-Token an den Schnittkanten -------------------------------------------------------------------------

def _edges(size: int, limit: int) -> tuple[int, int]:
    gap_len = len(sof._GAP.format(n=size, limit=limit).encode())
    budget = limit - gap_len - 2 * sof._SLACK
    head = int(budget * sof.HEAD_SHARE)
    return head, size - (budget - head)


@pytest.mark.parametrize("edge", ["tail", "head"])
@pytest.mark.parametrize("offset", [6, 18, 30])
def test_s3_muster_token_an_der_kante_kein_fragment(tmp_path, monkeypatch, no_values, edge, offset):
    monkeypatch.setattr(sof, "MAX_COPY", 50_000)
    size = 200_000
    head, tail_start = _edges(size, 50_000)
    pos = (tail_start if edge == "tail" else head) - offset          # Token liegt genau über der Kante
    data = bytearray(b"-" * size)
    data[pos:pos + len(TOKEN)] = TOKEN.encode()
    with _tmp(bytes(data)) as f:
        path = sof.save_full(f, tmp_path, "r1", "stdout")
    content = Path(path).read_text()
    assert len(content.encode()) <= 50_000
    leaks = [fr for fr in _fragments(TOKEN) if fr in content]
    assert not leaks


# --- S4: Aufräumen je Lauf -----------------------------------------------------------------------------------------

def test_s4_aufraeumen_zaehlt_laeufe_nicht_dateien(tmp_path, monkeypatch, no_values):
    monkeypatch.setattr(sof, "KEEP_FILES", 5)
    target_dir = tmp_path / sof.OUTPUT_DIR
    for i in range(12):
        for name in ("stdout", "stderr"):
            with _tmp(b"x") as f:
                p = sof.save_full(f, tmp_path, f"run{i:02d}", name)
            os.utime(p, (1000 + i, 1000 + i))                   # eindeutige Reihenfolge der Läufe
    left = sorted(p.name for p in target_dir.glob("*.log"))
    assert left == sorted(f"run{i:02d}.{n}.log" for i in range(7, 12) for n in ("stdout", "stderr"))


def test_s4_standard_sind_20_laeufe():
    assert sof.KEEP_FILES == 20
