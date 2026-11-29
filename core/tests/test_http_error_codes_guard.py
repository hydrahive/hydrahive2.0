"""Guard: Fehlerantworten des Kerns sind kodiert (Review 29.11.2026, Welle 1, Etappe E).

Ein `HTTPException(detail="text")`, ein f-String oder `detail=str(exc)` landet roh im
Frontend (shared/api-client.ts zeigt Text-Details unübersetzt an) und leakt bei str(exc)
interne Fehlertexte an den Client. Richtig ist `raise coded(status.HTTP_..., "code", **params)`
aus hydrahive.api.middleware.errors, der Fehlertext gehört per logger.warning ins Log.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CORE_SRC = REPO / "core" / "src"
LOCALES = REPO / "frontend" / "src" / "i18n" / "locales"

# Begründete Ausnahmen: "pfad/relativ/zu/core/src.py:funktion" -> Grund.
# Bewusst leer. Wer hier etwas einträgt, schreibt dazu, warum ein Text-Detail nötig ist.
ALLOWED: dict[str, str] = {}

# Codes, die Etappe E eingeführt bzw. auf coded() gezogen hat. Sie brauchen de- und en-Text.
ETAPPE_E_CODES = {
    "path_outside_workspace", "not_a_directory", "path_not_found", "file_not_found", "file_too_large",
    "repo_not_found", "empty_message", "git_stage_failed", "git_commit_failed",
    "teamchat_not_configured", "teamchat_room_failed", "teamchat_message_failed",
    "teamchat_agent_join_failed", "not_a_member", "not_your_agent", "room_not_found",
    "not_room_manager", "room_not_open", "cannot_remove_room_owner",
    "prompt_not_found", "not_your_prompt", "prompt_not_found_or_not_owned",
    "workstation_not_found", "workstation_token_missing", "workstation_card_unreachable",
    "workstation_audit_failed", "federation_client_not_found",
    "rate_limited", "bad_secret", "missing_fields", "research_api_not_found",
    "datamining_mirror_inactive", "datamining_mirror_not_configured", "datamining_export_not_found",
    "datamining_repo_not_found", "datamining_github_rate_limited",
    "streaming_credentials_missing", "streaming_scrape_failed", "streaming_no_episodes",
    "streaming_job_not_found", "tailscale_up_failed", "tailscale_login_failed",
    "tailscale_logout_failed", "tailscale_admin_key_invalid", "tailscale_admin_not_configured",
    "tailscale_api_unreachable", "session_not_found", "session_no_access",
}
# Kommen nicht als Literal in coded(): die Tailscale-Invite-Codes als RuntimeError-Text aus
# tailscale/admin.py, die Matrix-Codes aus _MATRIX_CODES in api/routes/teamchat.py (geprüft unten).
_DYNAMISCHE_CODES = {"tailscale_admin_not_configured", "tailscale_api_unreachable"}
_TEAMCHAT_MATRIX_CODES = {"teamchat_room_failed", "teamchat_message_failed", "teamchat_agent_join_failed"}


def _is_text(node: ast.expr) -> bool:
    """String-Literal, f-String, str()/repr(), "..." + x, "...".format(...) oder "..." % x."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id in {"str", "repr"}:
            return True
        if isinstance(func, ast.Attribute) and func.attr == "format" and _is_text(func.value):
            return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return _is_text(node.left) or _is_text(node.right)
    return False


def _call_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def find_text_details(source: str, rel: str) -> list[str]:
    """Liefert "rel:zeile:funktion" für jedes HTTPException mit Text-Detail."""
    hits: list[str] = []

    def visit(node: ast.AST, func: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else func
            if isinstance(child, ast.Call) and _call_name(child) == "HTTPException":
                detail = next((k.value for k in child.keywords if k.arg == "detail"), None)
                if detail is None and len(child.args) >= 2:
                    detail = child.args[1]
                if detail is not None and _is_text(detail):
                    hits.append(f"{rel}:{child.lineno}:{name}")
            visit(child, name)

    visit(ast.parse(source), "<modul>")
    return hits


def _scan() -> list[str]:
    hits: list[str] = []
    for path in sorted(CORE_SRC.rglob("*.py")):
        rel = path.relative_to(CORE_SRC).as_posix()
        hits += find_text_details(path.read_text(encoding="utf-8"), rel)
    return hits


def _key(hit: str) -> str:
    rel, _line, func = hit.split(":")
    return f"{rel}:{func}"


def test_kein_http_exception_mit_text_detail_im_kern():
    offen = [h for h in _scan() if _key(h) not in ALLOWED]
    assert not offen, (
        "HTTPException mit Text-Detail gefunden. Bitte `raise coded(status.HTTP_..., \"code\", **params)` "
        "aus hydrahive.api.middleware.errors nutzen, den Fehlertext per logger.warning ins Log schreiben "
        "und den Code in frontend/src/i18n/locales/{de,en}/errors.json eintragen:\n  " + "\n  ".join(offen)
    )


def test_ausnahmeliste_ist_aktuell():
    """Jede Ausnahme muss noch einen Treffer haben und begründet sein, sonst verrottet die Liste."""
    keys = {_key(h) for h in _scan()}
    veraltet = [k for k in ALLOWED if k not in keys]
    assert not veraltet, f"Veraltete Ausnahmen in ALLOWED: {veraltet}"
    assert all(len(reason.strip()) >= 10 for reason in ALLOWED.values())


def test_guard_erkennt_alle_textformen():
    """Gegenprobe ohne Dateisystem: jede verbotene Form wird gefunden, kodierte Details nicht."""
    bad = '''
from fastapi import HTTPException
import fastapi
def a(): raise HTTPException(status_code=400, detail="x")
def b(e): raise HTTPException(502, str(e))
def c(n): raise HTTPException(404, f"{n} fehlt")
def d(n): raise fastapi.HTTPException(status_code=404, detail="a" + n)
def e(n): raise HTTPException(404, detail="{}".format(n))
def f(e): raise HTTPException(500, detail=repr(e))
'''
    assert [h.split(":")[2] for h in find_text_details(bad, "x.py")] == ["a", "b", "c", "d", "e", "f"]
    good = '''
from fastapi import HTTPException
def ok(detail): raise HTTPException(status_code=400, detail=detail)
def ok2(): raise HTTPException(400, detail={"code": "x"})
def ok3(): raise HTTPException(status_code=401)
'''
    assert find_text_details(good, "y.py") == []


def _errors(lang: str) -> dict[str, str]:
    return json.loads((LOCALES / lang / "errors.json").read_text(encoding="utf-8"))


def test_errors_json_de_en_haben_dieselben_schluessel():
    de, en = _errors("de"), _errors("en")
    assert sorted(set(de) - set(en)) == [], "fehlt in en/errors.json"
    assert sorted(set(en) - set(de)) == [], "fehlt in de/errors.json"


def test_etappe_e_codes_sind_uebersetzt():
    de, en = _errors("de"), _errors("en")
    fehlt = sorted(c for c in ETAPPE_E_CODES if not de.get(c) or not en.get(c))
    assert not fehlt, f"Ohne de/en-Text: {fehlt}"
    gleich = sorted(c for c in ETAPPE_E_CODES if de[c] == en[c])
    assert not gleich, f"en ist eine Kopie von de: {gleich}"


def test_etappe_e_codes_werden_im_kern_genutzt():
    """Die Liste oben bleibt ehrlich: jeder Code kommt als coded()-Literal im Kern vor."""
    used: set[str] = set()
    for path in CORE_SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and _call_name(node) == "coded" and len(node.args) >= 2:
                if isinstance(node.args[1], ast.Constant):
                    used.add(node.args[1].value)
    teamchat = (CORE_SRC / "hydrahive" / "api" / "routes" / "teamchat.py").read_text(encoding="utf-8")
    assert all(f'"{c}"' in teamchat for c in _TEAMCHAT_MATRIX_CODES)
    assert sorted(ETAPPE_E_CODES - used - _DYNAMISCHE_CODES - _TEAMCHAT_MATRIX_CODES) == []
