"""Dateigrößen-Wächter (scripts/check_file_size.py, CONTRIBUTING.md „Datei-Größen“, Review Dez. 2026 Punkt 12)."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_file_size.py"
_spec = importlib.util.spec_from_file_location("check_file_size", _SCRIPT)
guard = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = guard          # @dataclass braucht das Modul in sys.modules
_spec.loader.exec_module(guard)


def _write(repo: Path, rel: str, lines: int) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x = 1\n" * lines, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _write(tmp_path, "core/src/hydrahive/klein.py", 100)
    _write(tmp_path, "core/src/hydrahive/alt_gross.py", 300)
    _write(tmp_path, "frontend/src/features/x/Alt.tsx", 280)
    return tmp_path


def _baseline(repo: Path) -> dict[str, int]:
    out = repo / "baseline.json"
    guard.write_baseline(guard.scan(repo), out)
    return guard.load_baseline(out)


def test_bestand_ohne_wachstum_wird_nicht_gemeldet(repo):
    result = guard.evaluate(guard.scan(repo), _baseline(repo))
    assert not result.violation
    assert result.known == 2
    assert "Keine neue oder wachsende Datei" in guard.message(result)


def test_neue_datei_ueber_limit_wird_gemeldet(repo):
    baseline = _baseline(repo)
    _write(repo, "core/src/hydrahive/neu.py", 251)
    _write(repo, "frontend/src/features/x/Neu.ts", 400)
    result = guard.evaluate(guard.scan(repo), baseline)
    assert result.new == {"core/src/hydrahive/neu.py": 251, "frontend/src/features/x/Neu.ts": 400}
    assert "NEU zu groß: core/src/hydrahive/neu.py" in guard.message(result)


def test_genau_am_limit_ist_erlaubt(repo):
    baseline = _baseline(repo)
    _write(repo, "core/src/hydrahive/grenze.py", 250)
    assert not guard.evaluate(guard.scan(repo), baseline).violation


def test_wachsende_bestandsdatei_wird_gemeldet(repo):
    baseline = _baseline(repo)
    _write(repo, "core/src/hydrahive/alt_gross.py", 301)
    result = guard.evaluate(guard.scan(repo), baseline)
    assert result.grown == {"core/src/hydrahive/alt_gross.py": (300, 301)}
    assert "WÄCHST: core/src/hydrahive/alt_gross.py – 300 → 301" in guard.message(result)


def test_schrumpfende_bestandsdatei_ist_ok_und_wird_als_hinweis_genannt(repo):
    baseline = _baseline(repo)
    _write(repo, "core/src/hydrahive/alt_gross.py", 200)
    result = guard.evaluate(guard.scan(repo), baseline)
    assert not result.violation
    assert result.shrunk_below == ["core/src/hydrahive/alt_gross.py"]


def test_andere_endungen_und_ordner_werden_ignoriert(repo):
    baseline = _baseline(repo)
    _write(repo, "frontend/src/locales/de.json", 900)
    _write(repo, "frontend/src/node_modules/pkg/big.ts", 900)
    _write(repo, "core/tests/test_riesig.py", 900)
    assert not guard.evaluate(guard.scan(repo), baseline).violation


def test_warnmodus_bricht_nicht_ab_blockmodus_schon(repo):
    baseline = _baseline(repo)
    _write(repo, "core/src/hydrahive/neu.py", 260)
    result = guard.evaluate(guard.scan(repo), baseline)
    assert guard.exit_code(result, "warn") == 0
    assert guard.exit_code(result, "") == 0
    assert guard.exit_code(result, "block") == 1


def test_main_schreibt_zusammenfassung_und_bleibt_im_warnmodus_gruen(repo, monkeypatch, tmp_path, capsys):
    baseline_file = repo / "baseline.json"
    guard.write_baseline(guard.scan(repo), baseline_file)
    _write(repo, "core/src/hydrahive/neu.py", 260)
    summary = tmp_path / "summary.md"
    monkeypatch.setattr(guard, "REPO", repo)
    monkeypatch.setattr(guard, "BASELINE", baseline_file)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.delenv("FILE_SIZE_GUARD_MODE", raising=False)
    assert guard.main(["check_file_size.py"]) == 0
    out = capsys.readouterr().out
    assert "::warning file=core/src/hydrahive/neu.py" in out
    assert "Dateigrößen-Wächter (warn)" in summary.read_text(encoding="utf-8")


def test_eingecheckter_bestand_ist_gueltig():
    """Bestand lädt, Limit stimmt, nur Dateien aus den geprüften Ordnern. Kein Abgleich mit dem Ist-Stand –
    sonst würde pytest den Warnmodus des Workflow-Schritts aushebeln."""
    data = json.loads(guard.BASELINE.read_text(encoding="utf-8"))
    assert data["limit"] == guard.LIMIT
    files = guard.load_baseline()
    assert files and all(n > guard.LIMIT for n in files.values())
    assert all(p.startswith(("core/src/", "frontend/src/")) for p in files)
