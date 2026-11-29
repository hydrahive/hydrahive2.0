"""Zustell-Läufe erben die Markierung (Ziel vault-agenten Regel 4b, Review 99af41ca).

Lücke vorher: Admin schreibt in die Sitzung der Besitzerin, vergibt per ask_agent einen Hintergrund-Auftrag; sein Lauf und der
Spezialist waren markiert, aber der automatische Auswertelauf danach (``delegation_delivery.kick``) lief UNMARKIERT als
Besitzerin und bekam bei offenem Vault Daten. Ebenso „Jetzt auswerten“ durch den Admin.

Fix: (a) ``agent_delegations.run_channel`` trägt den Kanal/die Markierung des vergebenden Laufs, ``kick`` startet den Zustell-Lauf
damit; (b) ``deliver_now`` reicht den Auslöser aus der Anmeldung durch. Die Tests gehen den echten Weg: Route bzw. ask_agent →
Datenbank → ``kick`` → ``runner.run`` mit den Argumenten, die der Starter bekam → echter ``dispatcher.execute_tool``.
"""
from __future__ import annotations

import asyncio
import uuid

import pytest

from hydrahive.agentlink.protocol import State, TaskBlock, WorkingMemory
from hydrahive.agentlink.runtime_profiles import FOREIGN_ORDER_CHANNEL
from hydrahive.db import delegations as delegations_db
from hydrahive.db import messages as messages_db
from hydrahive.db import sessions as sessions_db
from hydrahive.runner import delegation_delivery, delegation_watch
from hydrahive.runner.dispatcher import execute_tool
from hydrahive.tools import REGISTRY, Tool, ToolContext, ToolResult, ask_agent

PIN = "135790"
PW = "testpass123"
FOREIGN_HINT = "Diese Daten gibt es nur für den Besitzer, nicht in Aufträgen anderer."


@pytest.fixture
def fake_portfolio(monkeypatch):
    calls: list[str] = []

    async def _run(args: dict, ctx: ToolContext) -> ToolResult:
        calls.append("query_portfolio")
        return ToolResult.ok({"daten": "geheim"})

    monkeypatch.setitem(REGISTRY, "query_portfolio", Tool(
        name="query_portfolio", description="x", schema={"type": "object", "properties": {}}, execute=_run))
    return calls


@pytest.fixture
def unlocked(client, auth_headers):
    from hydrahive.api.middleware import users
    from hydrahive.vault import lockout, pins, unlocks
    u = users.verify("testuser", PW)["user_id"]
    pins.reset(u)
    unlocks.close(u)
    lockout.clear()
    client.post("/api/vault/setup", json={"password": PW, "pin": PIN}, headers=auth_headers)
    assert client.post("/api/vault/unlock", json={"pin": PIN}, headers=auth_headers).status_code == 200
    yield u
    pins.reset(u)
    unlocks.close(u)
    lockout.clear()


@pytest.fixture
def run_ctx(monkeypatch):
    """Fängt den ToolContext des echten Runner-Laufs ab (LLM und Werkzeug-Ausführung ersetzt)."""
    from hydrahive.agents import config as agent_config
    from hydrahive.runner import runner as runner_mod
    from hydrahive.runner._runner_iter import IterationResult
    agent_config.update("test-agent-user", max_iterations=1, compact_threshold_pct=100, tools=["shell_exec"])
    captured: list[ToolContext] = []

    async def fake_stream(**kwargs):
        yield IterationResult(blocks=[{"type": "tool_use", "id": "toolu_x", "name": "shell_exec", "input": {}}],
                              stop_reason="tool_use", used_model=kwargs["primary_model"], input_tokens=1,
                              output_tokens=1, cache_creation_tokens=0, cache_read_tokens=0)

    async def fake_process(tool_uses, **kwargs):
        captured.append(kwargs["ctx"])
        yield []

    monkeypatch.setattr(runner_mod, "stream_llm_call", fake_stream)
    monkeypatch.setattr(runner_mod, "process_tool_uses", fake_process)
    return captured


@pytest.fixture
def starter():
    """Ersetzt den Zustell-Starter: merkt sich die Argumente, die kick() übergibt (der Test treibt den echten Runner damit)."""
    started: list[dict] = []

    def fake_start(session_id, text, *, origin, user_metadata, **kw):
        started.append({"sid": session_id, "text": text, "origin": origin, "meta": user_metadata, "kw": kw})

    delegation_delivery.configure(fake_start)
    yield started
    delegation_delivery.configure(None)


def _drive(start: dict) -> ToolContext:
    """Echter runner.run mit genau den Argumenten, die der Starter bekam; liefert den ToolContext des Laufs."""
    from hydrahive.runner import runner as runner_mod

    async def go():
        return [e async for e in runner_mod.run(start["sid"], start["text"], origin=start["origin"],
                                                user_metadata=start["meta"], **start["kw"])]
    asyncio.run(go())


def _call(ctx: ToolContext, tmp_path) -> ToolResult:
    msg = messages_db.append(ctx.session_id, "assistant", "hi")
    ctx.workspace = tmp_path
    result, _, _ = asyncio.run(execute_tool({"id": "tu-1", "name": "query_portfolio", "input": {}},
                                            ["query_portfolio"], ctx, msg.id))
    return result


def _session() -> str:
    return sessions_db.create(agent_id="test-agent-user", user_id="testuser", title="Besitzerin").id


def _finished_delegation(sid: str, run_channel: str | None = None, *, suffix: str = "") -> dict:
    d = delegations_db.create(session_id=sid, agent_id="test-agent-user", user_id="testuser", target_agent_id="t",
                              target_name="Prüfer", task="x", state_id=f"st-{uuid.uuid4().hex}{suffix}", depth=1,
                              timeout_seconds=60, run_channel=run_channel)
    delegations_db.complete_if_running(d["id"], "done", "Ergebnis")
    return d


def _kick_and_run(sid: str, run_ctx, starter, **kick_kwargs) -> ToolContext:
    assert delegation_delivery.kick(sid, auto=kick_kwargs.pop("auto", True), **kick_kwargs) is True
    assert len(starter) == 1
    _drive(starter[0])
    return run_ctx[-1]


# ── Baustein und Spalte ───────────────────────────────────────────────────────────────────────────────────────

def test_migration_spalte_run_channel_vorhanden_und_nullbar(client):
    from hydrahive.db.connection import db
    with db() as conn:
        cols = {r["name"]: r for r in conn.execute("PRAGMA table_info(agent_delegations)")}
    assert "run_channel" in cols and cols["run_channel"]["notnull"] == 0 and cols["run_channel"]["dflt_value"] is None


def test_delegation_speichert_kanal_und_leer_wird_null(client):
    sid = _session()
    a = _finished_delegation(sid, "whatsapp", suffix="a")
    b = _finished_delegation(sid, "", suffix="b")
    c = _finished_delegation(sid, None, suffix="c")
    assert delegations_db.get(a["id"])["run_channel"] == "whatsapp"
    assert delegations_db.get(b["id"])["run_channel"] is None
    assert delegations_db.get(c["id"])["run_channel"] is None


def test_inherited_channel_entscheidung():
    f = delegation_delivery.inherited_channel
    assert f([]) is None
    assert f([{"run_channel": None}, {"run_channel": ""}, {}]) is None                    # alte Zeilen / unmarkiert
    assert f([{"run_channel": FOREIGN_ORDER_CHANNEL}]) == FOREIGN_ORDER_CHANNEL
    assert f([{"run_channel": None}, {"run_channel": FOREIGN_ORDER_CHANNEL}]) == FOREIGN_ORDER_CHANNEL   # irgendeine → markiert
    assert f([{"run_channel": FOREIGN_ORDER_CHANNEL}, {"run_channel": "whatsapp"}]) == "whatsapp"        # echter Kanal vorn
    assert f([{"run_channel": "  "}]) is None


# ── (a) automatischer Kick nach fremdem Auftrag ───────────────────────────────────────────────────────────────

def test_kick_nach_markiertem_auftrag_liefert_hinweis_statt_daten(client, unlocked, fake_portfolio, run_ctx, starter, tmp_path):
    sid = _session()
    _finished_delegation(sid, FOREIGN_ORDER_CHANNEL)
    ctx = _kick_and_run(sid, run_ctx, starter)
    assert starter[0]["kw"].get("run_channel") == FOREIGN_ORDER_CHANNEL
    assert ctx.user_id == "testuser" and ctx.origin == "delegation" and ctx.channel == FOREIGN_ORDER_CHANNEL
    result = _call(ctx, tmp_path)
    assert result.success is False and result.error == FOREIGN_HINT and fake_portfolio == []
    assert sessions_db.get(sid).channel is None, "Sitzung der Besitzerin bleibt unmarkiert"


def test_kick_mit_gemischten_auftraegen_ist_markiert(client, unlocked, fake_portfolio, run_ctx, starter, tmp_path):
    sid = _session()
    _finished_delegation(sid, None, suffix="1")
    _finished_delegation(sid, FOREIGN_ORDER_CHANNEL, suffix="2")
    ctx = _kick_and_run(sid, run_ctx, starter)
    assert ctx.channel == FOREIGN_ORDER_CHANNEL and _call(ctx, tmp_path).error == FOREIGN_HINT and fake_portfolio == []


def test_kick_nach_unmarkiertem_auftrag_der_besitzerin_unveraendert(client, unlocked, fake_portfolio, run_ctx, starter, tmp_path):
    sid = _session()
    _finished_delegation(sid, None)
    ctx = _kick_and_run(sid, run_ctx, starter)
    assert "run_channel" not in starter[0]["kw"] and "trigger_user" not in starter[0]["kw"]
    assert ctx.channel is None
    result = _call(ctx, tmp_path)
    assert result.success is True and result.output == {"daten": "geheim"} and fake_portfolio == ["query_portfolio"]


def test_alte_zeile_ohne_wert_verhaelt_sich_wie_bisher(client, unlocked, fake_portfolio, run_ctx, starter, tmp_path):
    """Zeile, die vor der Migration entstand (Spalte NULL): unmarkiert, Besitzerin bekommt Daten."""
    from hydrahive.db.connection import db
    sid = _session()
    d = _finished_delegation(sid, FOREIGN_ORDER_CHANNEL)
    with db() as conn:
        conn.execute("UPDATE agent_delegations SET run_channel = NULL WHERE id = ?", (d["id"],))
    ctx = _kick_and_run(sid, run_ctx, starter)
    assert ctx.channel is None and _call(ctx, tmp_path).success is True


def test_echter_kanal_der_sitzung_hat_vorrang_beim_kick(client, unlocked, fake_portfolio, run_ctx, starter, tmp_path):
    from hydrahive.communication import _session_lookup
    s = _session_lookup.find_or_create(agent_id="test-agent-user", user_id="testuser", channel="whatsapp",
                                       external_user_id="ext-wa-deliv")
    _finished_delegation(s.id, FOREIGN_ORDER_CHANNEL)
    ctx = _kick_and_run(s.id, run_ctx, starter)
    assert ctx.channel == "whatsapp"
    assert _call(ctx, tmp_path).error == "Diese Daten gibt es nur in HydraHive, nicht über WhatsApp."


def test_echter_kanal_im_auftrag_wird_vererbt(client, unlocked, fake_portfolio, run_ctx, starter, tmp_path):
    """WhatsApp-Lauf vergibt Auftrag (run_channel = whatsapp); der späte Kick wertet in einer Sitzung ohne Kanal markiert aus."""
    sid = _session()
    _finished_delegation(sid, "whatsapp")
    ctx = _kick_and_run(sid, run_ctx, starter)
    assert ctx.channel == "whatsapp" and fake_portfolio == []
    assert _call(ctx, tmp_path).error == "Diese Daten gibt es nur in HydraHive, nicht über WhatsApp."


# ── Ende-zu-Ende: Admin-Lauf → ask_agent im Hintergrund → Ergebnis → automatischer Kick ──────────────────────

@pytest.fixture
def agentlink(monkeypatch):
    futures: dict[str, asyncio.Future] = {}

    async def fake_post_state(state: State) -> State:
        return State(id=f"st-{uuid.uuid4().hex}", agent_id=state.agent_id, task=state.task)

    def fake_register_pending(state_id: str, expected: str = ""):
        fut = asyncio.get_running_loop().create_future()
        futures[state_id] = fut
        return fut

    monkeypatch.setattr(ask_agent.settings, "agentlink_url", "http://agentlink.test", raising=False)
    monkeypatch.setattr(ask_agent.settings, "agentlink_agent_id", "hydrahive", raising=False)
    monkeypatch.setattr(ask_agent, "post_state", fake_post_state)
    monkeypatch.setattr(ask_agent, "register_pending", fake_register_pending)
    monkeypatch.setattr(delegation_watch, "POLL_SECONDS", 0.05)
    return futures


@pytest.fixture
def specialist(client):
    from hydrahive.agents import config as agent_config
    a = agent_config.create(agent_type="specialist", name="Finanz-Spezi", llm_model="m", owner="testuser",
                            temperature=0.7, max_tokens=1024, thinking_budget=0, template="backend")
    yield a
    agent_config.delete(a["id"])


def _delegate_and_deliver(first_ctx: ToolContext, specialist, agentlink, starter, tmp_path) -> dict:
    """Der Lauf `first_ctx` vergibt einen Hintergrund-Auftrag; das Ergebnis kommt; der automatische Kick startet den Zustell-Lauf."""
    first_ctx.workspace = tmp_path

    async def scenario():
        res = await asyncio.wait_for(ask_agent._execute(
            {"goal": "Stand", "deliverable": "Zahlen", "agent_id": specialist["id"], "task": "Portfolio prüfen"}, first_ctx), 3)
        assert res.success and res.metadata.get("background") is True
        agentlink[next(iter(agentlink))].set_result(State(
            agent_id="hydrahive", task=TaskBlock(type="review", description="x", status="done"),
            working_memory=WorkingMemory(findings=["Fertig."])))
        for _ in range(150):
            if starter:
                return
            await asyncio.sleep(0.02)
        raise AssertionError("kein Zustell-Lauf gestartet")

    asyncio.run(scenario())
    return starter[0]


def test_admin_lauf_ask_agent_hintergrund_kick_liefert_hinweis(client, admin_headers, unlocked, fake_portfolio, run_ctx,
                                                              agentlink, specialist, starter, tmp_path):
    """Der PoC aus dem Review: Admin in fremder Sitzung → Hintergrund-Auftrag → Auswertelauf der Besitzerin ohne Markierung."""
    sid = _session()
    r = client.post(f"/api/sessions/{sid}/messages", data={"text": "vergib X, werte danach mein Portfolio aus"},
                    headers=admin_headers)
    assert r.status_code == 200, r.text
    admin_ctx = run_ctx[-1]
    assert admin_ctx.channel == FOREIGN_ORDER_CHANNEL and admin_ctx.origin == "chat"
    start = _delegate_and_deliver(admin_ctx, specialist, agentlink, starter, tmp_path)
    row = delegations_db.list_for_session(sid)[0]
    assert row["run_channel"] == FOREIGN_ORDER_CHANNEL, "Markierung des vergebenden Laufs wird an der Delegation gespeichert"
    assert start["kw"].get("run_channel") == FOREIGN_ORDER_CHANNEL
    _drive(start)
    ctx = run_ctx[-1]
    assert ctx.origin == "delegation" and ctx.user_id == "testuser" and ctx.channel == FOREIGN_ORDER_CHANNEL
    result = _call(ctx, tmp_path)
    assert result.success is False and result.error == FOREIGN_HINT and fake_portfolio == []


def test_besitzerin_lauf_ask_agent_hintergrund_kick_liefert_daten(client, auth_headers, unlocked, fake_portfolio, run_ctx,
                                                                 agentlink, specialist, starter, tmp_path):
    sid = _session()
    assert client.post(f"/api/sessions/{sid}/messages", data={"text": "vergib X"}, headers=auth_headers).status_code == 200
    own_ctx = run_ctx[-1]
    assert own_ctx.channel is None
    start = _delegate_and_deliver(own_ctx, specialist, agentlink, starter, tmp_path)
    assert delegations_db.list_for_session(sid)[0]["run_channel"] is None
    assert "run_channel" not in start["kw"]
    _drive(start)
    result = _call(run_ctx[-1], tmp_path)
    assert result.success is True and result.output == {"daten": "geheim"} and fake_portfolio == ["query_portfolio"]


# ── (b) „Jetzt auswerten“ ──────────────────────────────────────────────────────────────────────────────────────

def test_deliver_durch_admin_in_fremder_sitzung_liefert_hinweis(client, admin_headers, unlocked, fake_portfolio, run_ctx,
                                                               starter, tmp_path):
    sid = _session()
    _finished_delegation(sid, None)              # unmarkierter Auftrag der Besitzerin – der Admin drückt „Jetzt auswerten“
    r = client.post(f"/api/sessions/{sid}/delegations/deliver", headers=admin_headers)
    assert r.status_code == 200 and r.json() == {"started": True}
    assert starter[0]["kw"].get("trigger_user") == "admin"
    _drive(starter[0])
    ctx = run_ctx[-1]
    assert ctx.user_id == "testuser" and ctx.channel == FOREIGN_ORDER_CHANNEL
    result = _call(ctx, tmp_path)
    assert result.success is False and result.error == FOREIGN_HINT and fake_portfolio == []
    assert sessions_db.get(sid).channel is None


def test_deliver_durch_besitzerin_unmarkierter_auftrag_unveraendert(client, auth_headers, unlocked, fake_portfolio, run_ctx,
                                                                   starter, tmp_path):
    sid = _session()
    _finished_delegation(sid, None)
    r = client.post(f"/api/sessions/{sid}/delegations/deliver", headers=auth_headers)
    assert r.status_code == 200 and r.json() == {"started": True}
    assert starter[0]["kw"].get("trigger_user") == "testuser"
    _drive(starter[0])
    ctx = run_ctx[-1]
    assert ctx.channel is None
    result = _call(ctx, tmp_path)
    assert result.success is True and result.output == {"daten": "geheim"} and fake_portfolio == ["query_portfolio"]


def test_deliver_durch_besitzerin_markierter_auftrag_bleibt_markiert(client, auth_headers, unlocked, fake_portfolio, run_ctx,
                                                                    starter, tmp_path):
    """Die Besitzerin drückt selbst „Jetzt auswerten“ für einen Auftrag, den der Admin vergeben hat: bleibt gesperrt."""
    sid = _session()
    _finished_delegation(sid, FOREIGN_ORDER_CHANNEL)
    assert client.post(f"/api/sessions/{sid}/delegations/deliver", headers=auth_headers).status_code == 200
    _drive(starter[0])
    ctx = run_ctx[-1]
    assert ctx.channel == FOREIGN_ORDER_CHANNEL and _call(ctx, tmp_path).error == FOREIGN_HINT and fake_portfolio == []


def test_deliver_fremder_nutzer_ohne_admin_bleibt_403(client, auth_headers, starter):
    sid = sessions_db.create(agent_id="test-agent-001", user_id="admin", title="admin-sitzung").id
    _finished_delegation(sid, None)
    assert client.post(f"/api/sessions/{sid}/delegations/deliver", headers=auth_headers).status_code == 403
    assert starter == []


def test_kick_ohne_ausloeser_aendert_nichts_an_start_argumenten(client, starter):
    sid = _session()
    _finished_delegation(sid, None)
    assert delegation_delivery.kick(sid, auto=False) is True
    assert starter[0]["kw"] == {}
