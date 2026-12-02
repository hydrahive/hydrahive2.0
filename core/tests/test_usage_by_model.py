"""Tests für db/usage_by_model.by_model (Task 8b76b327, Teil 2).

Muster wie test_usage_window.py: eigener Nutzer pro Test, Zeilen direkt per
llm_calls_db.insert angelegt. by_model() fasst die zwei admin/user-Varianten
aus analytics.overview zu einer parametrisierten Funktion zusammen.
"""
from __future__ import annotations

import uuid

import pytest

from hydrahive.db import init_db
from hydrahive.db import llm_calls as llm_calls_db
from hydrahive.db import sessions as sessions_db
from hydrahive.db.connection import db
from hydrahive.db.usage_by_model import by_model

SINCE = "2026-01-01T00:00:00+00:00"


@pytest.fixture(autouse=True)
def _db(setup_test_env):
    init_db()


@pytest.fixture
def user():
    return f"ubm-{uuid.uuid4().hex[:8]}"


def _llm(user: str, *, model: str, cost: int = 100, prompt: int = 10, completion: int = 5) -> None:
    sid = sessions_db.create(agent_id="a-ubm", user_id=user, title="ubm").id
    llm_calls_db.insert(llm_calls_db.LlmCall(
        session_id=sid, agent_id="a-ubm", user_id=user, provider="anthropic", model=model,
        temperature=0.7, max_tokens=100, reasoning_effort=None,
        prompt_tokens=prompt, completion_tokens=completion, cache_read_tokens=0, cache_creation_tokens=0,
        stop_reason="end_turn", ttft_ms=None, total_ms=100, cost_micros=cost, turn_in_session=1,
    ))


def test_leere_daten(user):
    with db() as conn:
        rows = by_model(conn, since=SINCE, username=user)
    assert rows == []


def test_admin_sieht_alle(user):
    other = f"{user}-y"
    _llm(user, model="modell-x", cost=10)
    _llm(other, model="modell-y", cost=20)
    with db() as conn:
        rows = by_model(conn, since=SINCE, username=None)
    models = {r["model"] for r in rows}
    assert {"modell-x", "modell-y"} <= models


def test_user_sieht_nur_eigene_zeilen(user):
    other = f"{user}-z"
    _llm(user, model="modell-eigen", cost=7, prompt=11, completion=3)
    _llm(other, model="modell-fremd", cost=999)  # Gegenprobe: darf die eigene Summe nicht beeinflussen

    with db() as conn:
        rows = by_model(conn, since=SINCE, username=user)
    assert {r["model"] for r in rows} == {"modell-eigen"}
    row = next(r for r in rows if r["model"] == "modell-eigen")
    assert row["cost_micros"] == 7
    assert row["input_tokens"] == 11 and row["output_tokens"] == 3


def test_sortiert_nach_kosten_absteigend(user):
    _llm(user, model="billig", cost=1)
    _llm(user, model="teuer", cost=1000)
    with db() as conn:
        rows = by_model(conn, since=SINCE, username=user)
    assert [r["model"] for r in rows] == ["teuer", "billig"]
