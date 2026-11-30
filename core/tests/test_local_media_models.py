"""Katalog der Zusatzmodelle: Regeln und Gleichlauf mit der Shell-Prüfung."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from hydrahive.system import local_media_models as lmm

INSTALLER = Path(__file__).resolve().parents[2] / "installer"
CATALOG = INSTALLER / "local-media-models.json"
CHECK = INSTALLER / "lib" / "local-media-catalog.py"


def test_first_entry_is_hunyuan_with_measured_values() -> None:
    m = json.loads(CATALOG.read_text())["models"][0]
    assert m["id"] == "hunyuan3d-2.1"
    assert m["size_bytes"] == 7365943290
    assert m["sha256"] == "5f21e98a6cb99b13b5e224abaee33929570fff7af2b6a0060001559a04ba9d72"
    assert m["dir"] == "checkpoints"
    assert "NICHT in EU" in m["license"]


def test_shipped_catalog_passes_python_rules() -> None:
    ids = [m["id"] for m in lmm.load_catalog()]
    assert ids == [m["id"] for m in json.loads(CATALOG.read_text())["models"]]


def test_public_view_hides_url_and_checksum() -> None:
    view = lmm.public_view(lmm.load_catalog()[0], loading=False)
    assert "url" not in view and "sha256" not in view
    assert set(view) == {"id", "name", "purpose", "size_bytes", "license", "state"}


@pytest.mark.parametrize("over", [
    {"url": "https://evil.example/m"}, {"file": "../x"}, {"dir": "etc"}, {"id": "A"},
    {"sha256": "zz"}, {"size_bytes": True}, {"url": "https://huggingface.co/a'b"},
])
def test_python_and_shell_rules_agree(tmp_path: Path, over: dict) -> None:
    good = json.loads(CATALOG.read_text())["models"][0]
    bad = {**good, **over}
    cat = tmp_path / "c.json"
    cat.write_text(json.dumps({"models": [bad]}))
    assert lmm.entry_ok(bad) is False
    ident = bad["id"]
    r = subprocess.run([sys.executable, str(CHECK), str(cat), ident], capture_output=True, text=True)
    assert r.returncode != 0 and r.stdout == ""


def test_shell_lookup_returns_catalog_fields(tmp_path: Path) -> None:
    good = json.loads(CATALOG.read_text())["models"][0]
    r = subprocess.run([sys.executable, str(CHECK), str(CATALOG), good["id"]],
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert r.stdout.rstrip("\n").split("\t") == [
        good["url"], good["dir"], good["file"], str(good["size_bytes"]), good["sha256"]]


# Review F5 (PR #857): "$" ließ ein Zeilenende am Ende durch.
@pytest.mark.parametrize("field,value", [
    ("file", "m.safetensors\n"), ("id", "hunyuan3d-2.1\n"), ("sha256", "a" * 64 + "\n"),
])
def test_f5_trailing_newline_is_rejected_by_both_checks(tmp_path: Path, field: str, value: str) -> None:
    good = json.loads(CATALOG.read_text())["models"][0]
    bad = {**good, field: value}
    cat = tmp_path / "c.json"
    cat.write_text(json.dumps({"models": [bad]}))
    assert lmm.entry_ok(bad) is False
    r = subprocess.run([sys.executable, str(CHECK), str(cat), good["id"]], capture_output=True, text=True)
    assert r.returncode != 0 and r.stdout == ""


def test_f5_lookup_with_trailing_newline_id_is_rejected() -> None:
    r = subprocess.run([sys.executable, str(CHECK), str(CATALOG), "hunyuan3d-2.1\n"],
                       capture_output=True, text=True)
    assert r.returncode != 0 and r.stdout == ""


def test_f5_find_model_rejects_newline_id() -> None:
    assert lmm.find_model("hunyuan3d-2.1\n") is None
    assert lmm.ID_RE.fullmatch("hunyuan3d-2.1\n") is None


def test_f8_spec_states_limit_of_confirmation() -> None:
    spec = (INSTALLER.parent / "docs" / "specs" / "local-media-runtime.md").read_text()
    section = spec[spec.index("## Zusatzmodelle"):spec.index("## Akzeptanzkriterien")]
    assert "Grenze der Bestätigung" in section
    assert "Dienst-UID" in section
