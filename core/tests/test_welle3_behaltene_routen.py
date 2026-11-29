"""Review Welle 3, R4: bewusst behaltene Routen ohne Oberfläche tragen ihren Spec-/Plan-Verweis.

Damit ein späteres Aufräum-Review sie nicht als verwaist löscht. Der Test prüft Kommentar direkt über der Route,
dass der verwiesene Pfad im Repo existiert und dass die Route weiter registriert ist.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ROUTES = ROOT / "core" / "src" / "hydrahive" / "api" / "routes"

FAELLE = [
    ("catalog_metrics.py", '@router.get("/api/catalog/metrics")', "docs/specs/tool-skill-katalog.md",
     ("GET", "/api/catalog/metrics")),
    ("system_admin.py", '@router.get("/integrity/summary"', "docs/plans/agent-integrity-metrics.md",
     ("GET", "/api/system/integrity/summary")),
    ("compute_game_resources.py", '@router.get("/game-isolation-approvals")', "docs/specs/game-studio-module-v0.1.md",
     ("GET", "/api/compute/game-isolation-approvals")),
    ("compute_nodes.py", '@router.post("/nodes/{node_id}/console-tickets"',
     "docs/audit/compute-implementation-completion-2026-07-20.md",
     ("POST", "/api/compute/nodes/{node_id}/console-tickets")),
]


def _kommentar_ueber(datei: str, decorator: str) -> str:
    lines = (ROUTES / datei).read_text(encoding="utf-8").splitlines()
    idx = next(i for i, ln in enumerate(lines) if ln.startswith(decorator))
    block: list[str] = []
    for ln in reversed(lines[:idx]):
        if not ln.startswith("#"):
            break
        block.insert(0, ln.lstrip("# "))
    return " ".join(block)


@pytest.mark.parametrize("datei,decorator,spec,_route", FAELLE)
def test_kommentar_mit_spec_verweis(datei, decorator, spec, _route):
    k = _kommentar_ueber(datei, decorator)
    assert k.startswith("Noch ohne Oberfläche, gehört zu "), k
    assert spec in k
    assert (ROOT / spec).is_file(), f"verwiesene Spec fehlt: {spec}"


def test_catalog_verweist_auch_auf_modul_ziel():
    assert re.search(r"hydrahive2-modules/ziele/tool-skill-katalog\.md \(KX1\)",
                     _kommentar_ueber("catalog_metrics.py", '@router.get("/api/catalog/metrics")'))


@pytest.mark.parametrize("datei,decorator,spec,route", FAELLE)
def test_route_bleibt_registriert(datei, decorator, spec, route):
    from hydrahive.api import main
    have = {(m, r.path) for r in main.app.routes for m in (getattr(r, "methods", None) or ())}
    assert route in have
