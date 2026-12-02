"""Tests für das Tool usage_report (Task 8b76b327, Teil 1).

Nutzt den session-weiten testuser/admin aus setup_test_env (tests/conftest.py)
für die Rechteprüfung, und eigene Sessions+llm_calls je Test (DB ist geteilt).
Muster angelehnt an test_usage_window.py (DB-Fixtures) und test_find_skills.py
(Tool direkt über TOOL.execute aufrufen).
"""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import pytest

from hydrahive.db import init_db
from hydrahive.db import llm_calls as llm_calls_db
from hydrahive.db import messages as messages_db
from hydrahive.db import sessions as sessions_db
from hydrahive.tools import usage_report
from hydrahive.tools.base import ToolContext


@pytest.fixture(autouse=True)
def _db(setup_test_env):
    init_db()


def _ctx(session_id: str, user_id: str, tmp_path: Path) -> ToolContext:
    return ToolContext(session_id=session_id, agent_id="test-agent-001", user_id=user_id, workspace=tmp_path)


def _llm(sid: str, user: str, *, cost: int = 1000, prompt: int = 100, completion: int = 10,
         cache_read: int = 0, model: str = "ur-model") -> None:
    llm_calls_db.insert(llm_calls_db.LlmCall(
        session_id=sid, agent_id="test-agent-001", user_id=user, provider="anthropic", model=model,
        temperature=0.7, max_tokens=100, reasoning_effort=None,
        prompt_tokens=prompt, completion_tokens=completion, cache_read_tokens=cache_read, cache_creation_tokens=0,
        stop_reason="end_turn", ttft_ms=None, total_ms=100, cost_micros=cost, turn_in_session=1,
    ))


def _session(user: str) -> str:
    return sessions_db.create(agent_id="test-agent-001", user_id=user, title="usage-report test session").id


def _run(args: dict, *, user: str, session_id: str, tmp_path: Path):
    return asyncio.run(usage_report.TOOL.execute(args, _ctx(session_id, user, tmp_path)))


def test_leere_daten(tmp_path):
    uid = f"uq-{uuid.uuid4().hex[:8]}"
    sid = _session(uid)
    res = _run({}, user=uid, session_id=sid, tmp_path=tmp_path)
    assert res.success, res.error
    assert res.output["llm_calls"] == 0
    assert res.output["cost_micros"] == 0
    assert res.output["by_model"] == []
    assert res.output["top_sessions"] == []


def test_kosteneinheit_micros_sind_tausendstel_cent(tmp_path):
    """1 USD = 100_000 micros (MICROS_PER_USD, nicht 1e6) — pricing.ts/MICROS_PER_USD."""
    uid = f"uc-{uuid.uuid4().hex[:8]}"
    sid = _session(uid)
    _llm(sid, uid, cost=450)
    res = _run({"period": "7d"}, user=uid, session_id=sid, tmp_path=tmp_path)
    assert res.success, res.error
    assert res.output["cost_usd"] == 0.0045


def test_summen_und_modell_aufschluesselung(tmp_path):
    uid = f"ur-{uuid.uuid4().hex[:8]}"
    sid = _session(uid)
    _llm(sid, uid, cost=1_000_000, prompt=100, completion=10, model="modell-a")
    _llm(sid, uid, cost=500_000, prompt=50, completion=5, model="modell-b")

    res = _run({"period": "7d"}, user=uid, session_id=sid, tmp_path=tmp_path)
    assert res.success, res.error
    out = res.output
    assert out["llm_calls"] == 2
    assert out["input_tokens"] == 150 and out["output_tokens"] == 15
    assert out["cost_micros"] == 1_500_000
    assert out["cost_usd"] == 15.0  # 1 USD = 100_000 micros (Tausendstel Cent)
    models = {m["model"] for m in out["by_model"]}
    assert {"modell-a", "modell-b"} <= models
    assert len(out["by_model"]) <= 5
    assert len(out["top_sessions"]) <= 3


def test_user_sieht_nur_eigene_zeilen(tmp_path):
    uid = f"us-{uuid.uuid4().hex[:8]}"
    other = f"{uid}-fremd"
    sid = _session(uid)
    sid_other = _session(other)
    _llm(sid, uid, cost=10)
    _llm(sid_other, other, cost=999_999)  # Gegenprobe: fremde Zeile darf Summe nicht ändern

    res = _run({"period": "30d"}, user=uid, session_id=sid, tmp_path=tmp_path)
    assert res.success, res.error
    assert res.output["cost_micros"] == 10


def test_fremde_session_id_abgewiesen(tmp_path):
    uid = f"ux-{uuid.uuid4().hex[:8]}"
    other = f"{uid}-fremd2"
    own_sid = _session(uid)
    fremd_sid = _session(other)

    res = _run({"scope": "session", "session_id": fremd_sid}, user=uid, session_id=own_sid, tmp_path=tmp_path)
    assert not res.success
    assert "keine berechtigung" in res.error.lower()


def test_scope_session_eigene_funktioniert(tmp_path):
    uid = f"uy-{uuid.uuid4().hex[:8]}"
    sid = _session(uid)
    messages_db.append(sid, "assistant", "hallo", metadata={"input_tokens": 100, "output_tokens": 20,
                                                             "cache_read_tokens": 0, "cache_creation_tokens": 0})

    res = _run({"scope": "session"}, user=uid, session_id=sid, tmp_path=tmp_path)
    assert res.success, res.error
    assert res.output["session_id"] == sid
    assert res.output["input_tokens"] == 100


def test_admin_sieht_alle(tmp_path):
    sid_admin = _session("admin")
    other = f"ua-{uuid.uuid4().hex[:8]}"
    sid_other = _session(other)
    _llm(sid_admin, "admin", cost=1)
    _llm(sid_other, other, cost=777)

    res = _run({"period": "30d"}, user="admin", session_id=sid_admin, tmp_path=tmp_path)
    assert res.success, res.error
    assert res.output["cost_micros"] >= 778


def test_ungueltige_period_klare_fehlermeldung(tmp_path):
    uid = f"uz-{uuid.uuid4().hex[:8]}"
    sid = _session(uid)
    res = _run({"period": "60d"}, user=uid, session_id=sid, tmp_path=tmp_path)
    assert not res.success
    assert "period" in res.error.lower()


def test_ungueltiger_scope_klare_fehlermeldung(tmp_path):
    uid = f"uv-{uuid.uuid4().hex[:8]}"
    sid = _session(uid)
    res = _run({"scope": "andere"}, user=uid, session_id=sid, tmp_path=tmp_path)
    assert not res.success
    assert "scope" in res.error.lower()


def test_fremde_session_fuer_admin_erlaubt(tmp_path):
    other = f"uw-{uuid.uuid4().hex[:8]}"
    sid_other = _session(other)
    messages_db.append(sid_other, "assistant", "hi", metadata={"input_tokens": 5, "output_tokens": 1})
    sid_admin = _session("admin")

    res = _run({"scope": "session", "session_id": sid_other}, user="admin", session_id=sid_admin, tmp_path=tmp_path)
    assert res.success, res.error
    assert res.output["session_id"] == sid_other
