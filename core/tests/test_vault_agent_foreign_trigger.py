"""Läufe, die ein ANDERER Nutzer als der Sitzungsbesitzer auslöst, bekommen keine Vault-Daten
(Ziel vault-agenten Regel 4b, V11).

Wichtigster Fall: Admin schreibt in die Sitzung eines anderen Nutzers (Nachricht senden, erneut senden, einfügen).
Der Auslöser kommt aus der Anmeldung der Route (``trigger_user``), die Sitzung selbst bleibt unmarkiert. Der Runner
setzt ``ToolContext.channel`` nur für diesen Lauf; Folgeaufträge (``ask_agent``) erben das über den Kanal-Weg.

Die Tests gehen den echten Weg: HTTP-Route → ``runner.run`` (nur LLM und Werkzeug-Ausführung ersetzt, der ToolContext
ist der echte) → echter ``dispatcher.execute_tool`` mit dem abgegriffenen Kontext.
"""
from __future__ import annotations

import asyncio

import pytest

from hydrahive.agentlink.runtime_profiles import FOREIGN_ORDER_CHANNEL, channel_from_reason
from hydrahive.db import messages as messages_db
from hydrahive.db import sessions as sessions_db
from hydrahive.runner.dispatcher import execute_tool
from hydrahive.tools import REGISTRY, Tool, ToolContext, ToolResult, ask_agent
from hydrahive.agentlink.protocol import State, TaskBlock

PIN = "135790"
PW = "testpass123"
FOREIGN_HINT = "Diese Daten gibt es nur für den Besitzer, nicht in Aufträgen anderer."
LOCKED = "Vault gesperrt – bitte in HydraHive entsperren."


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
    """Vault der Besitzerin (testuser) in der Oberfläche entsperrt."""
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


def _session():
    return sessions_db.create(agent_id="test-agent-user", user_id="testuser", title="Besitzerin")


def _call(ctx: ToolContext, tmp_path):
    msg = messages_db.append(ctx.session_id, "assistant", "hi")
    ctx.workspace = tmp_path
    result, _, _ = asyncio.run(execute_tool({"id": "tu-1", "name": "query_portfolio", "input": {}},
                                            ["query_portfolio"], ctx, msg.id))
    return result


def _post(client, headers, sid, text="Wie steht mein Portfolio?"):
    r = client.post(f"/api/sessions/{sid}/messages", data={"text": text}, headers=headers)
    assert r.status_code == 200, r.text
    return r


# ── V11: Admin schreibt in die Sitzung der Besitzerin ─────────────────────────────────────────────────────────

def test_v11_admin_post_in_fremde_sitzung_entsperrt_keine_daten(client, admin_headers, unlocked, fake_portfolio, run_ctx, tmp_path):
    s = _session()
    _post(client, admin_headers, s.id)
    ctx = run_ctx[-1]
    assert ctx.user_id == "testuser" and ctx.channel == FOREIGN_ORDER_CHANNEL
    result = _call(ctx, tmp_path)
    assert result.success is False and result.error == FOREIGN_HINT
    assert "geheim" not in result.to_llm()
    assert fake_portfolio == [], "Vault-Werkzeug darf im Lauf eines fremden Auslösers gar nicht laufen"


def test_v11_besitzerin_selbst_unveraendert(client, auth_headers, unlocked, fake_portfolio, run_ctx, tmp_path):
    s = _session()
    _post(client, auth_headers, s.id)
    ctx = run_ctx[-1]
    assert ctx.channel is None
    result = _call(ctx, tmp_path)
    assert result.success is True and result.output == {"daten": "geheim"} and fake_portfolio == ["query_portfolio"]


def test_v11_sitzung_der_besitzerin_wird_nicht_dauerhaft_markiert(client, admin_headers, auth_headers, unlocked,
                                                                 fake_portfolio, run_ctx, tmp_path):
    """Nur DIESER Lauf ist fremd: danach ist die Sitzung unmarkiert, die Besitzerin bekommt wieder Daten und die
    Sitzung bleibt in der Web-Liste der Buddy-Sitzungen."""
    from hydrahive.db import _buddy_sessions as web
    s = _session()
    _post(client, admin_headers, s.id)
    assert sessions_db.get(s.id).channel is None, "Sitzung darf nicht dauerhaft markiert werden"
    assert web.get_web("test-agent-user", "testuser", s.id) is not None
    _post(client, auth_headers, s.id, "und jetzt ich")
    ctx = run_ctx[-1]
    assert ctx.channel is None
    assert _call(ctx, tmp_path).success is True


def test_v11_markierung_gilt_nur_fuer_den_admin_lauf_auch_umgekehrt(client, admin_headers, auth_headers, unlocked,
                                                                   fake_portfolio, run_ctx, tmp_path):
    s = _session()
    _post(client, auth_headers, s.id, "erst ich")
    _post(client, admin_headers, s.id, "dann admin")
    _post(client, auth_headers, s.id, "dann wieder ich")
    channels = [c.channel for c in run_ctx]
    assert channels == [None, FOREIGN_ORDER_CHANNEL, None]


def test_v11_erneut_senden_durch_admin(client, admin_headers, unlocked, fake_portfolio, run_ctx, tmp_path):
    s = _session()
    first = messages_db.append(s.id, "user", "alte Frage")
    r = client.post(f"/api/sessions/{s.id}/messages/{first.id}/resend", data={"text": "neue Frage"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    ctx = run_ctx[-1]
    assert ctx.channel == FOREIGN_ORDER_CHANNEL
    assert _call(ctx, tmp_path).error == FOREIGN_HINT and fake_portfolio == []
    assert sessions_db.get(s.id).channel is None


def test_v11_erneut_senden_durch_besitzerin_unveraendert(client, auth_headers, unlocked, fake_portfolio, run_ctx, tmp_path):
    s = _session()
    first = messages_db.append(s.id, "user", "alte Frage")
    r = client.post(f"/api/sessions/{s.id}/messages/{first.id}/resend", data={"text": "neue Frage"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    ctx = run_ctx[-1]
    assert ctx.channel is None and _call(ctx, tmp_path).success is True


def test_v11_inject_durch_admin(client, admin_headers, unlocked, fake_portfolio, run_ctx, tmp_path):
    s = _session()
    r = client.post(f"/api/sessions/{s.id}/inject", data={"text": "Supervisor"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert run_ctx, "inject hat keinen Lauf gestartet"
    ctx = run_ctx[-1]
    assert ctx.channel == FOREIGN_ORDER_CHANNEL
    assert _call(ctx, tmp_path).error == FOREIGN_HINT and fake_portfolio == []
    assert sessions_db.get(s.id).channel is None


def test_v11_admin_in_eigener_sitzung_unveraendert(client, admin_headers, fake_portfolio, run_ctx, tmp_path):
    """Admin in SEINER Sitzung ist kein fremder Auslöser."""
    from hydrahive.agents import config as agent_config
    from hydrahive.api.middleware import users
    admin_agent = agent_config.get("test-agent-001")
    assert admin_agent["owner"] == "admin"
    s = sessions_db.create(agent_id="test-agent-001", user_id="admin", title="admin")
    agent_config.update("test-agent-001", max_iterations=1, compact_threshold_pct=100, tools=["shell_exec"])
    _post(client, admin_headers, s.id)
    assert run_ctx[-1].channel is None
    del users


def test_v11_ausloeser_kommt_nicht_aus_dem_request(client, auth_headers, admin_headers, unlocked, fake_portfolio, run_ctx, tmp_path):
    """Ein mitgeschickter Wert ändert nichts: Die Besitzerin bleibt Besitzerin, der Admin bleibt fremd."""
    s = _session()
    r = client.post(f"/api/sessions/{s.id}/messages", data={"text": "x", "trigger_user": "admin"}, headers=auth_headers)
    assert r.status_code == 200
    assert run_ctx[-1].channel is None
    r = client.post(f"/api/sessions/{s.id}/messages", data={"text": "y", "trigger_user": "testuser"}, headers=admin_headers)
    assert r.status_code == 200
    assert run_ctx[-1].channel == FOREIGN_ORDER_CHANNEL


# ── Folgeaufträge und echter Kanal ────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def posted(monkeypatch):
    calls: list[State] = []

    async def fake_post_state(state: State) -> State:
        calls.append(state)
        return State(id=f"st-{len(calls)}", agent_id=state.agent_id, task=state.task)

    def fake_register_pending(state_id: str, expected: str = ""):
        fut = asyncio.get_running_loop().create_future()
        fut.set_result(State(agent_id="x", task=TaskBlock(type="feature", description="ok", status="done")))
        return fut

    monkeypatch.setattr(ask_agent.settings, "agentlink_url", "http://agentlink.test", raising=False)
    monkeypatch.setattr(ask_agent.settings, "agentlink_agent_id", "hydrahive", raising=False)
    monkeypatch.setattr(ask_agent, "post_state", fake_post_state)
    monkeypatch.setattr(ask_agent, "register_pending", fake_register_pending)
    return calls


@pytest.fixture
def specialist(client):
    from hydrahive.agents import config as agent_config
    a = agent_config.create(agent_type="specialist", name="Finanz-Spezi", llm_model="m", owner="testuser",
                            temperature=0.7, max_tokens=1024, thinking_budget=0, template="backend")
    yield a
    agent_config.delete(a["id"])


def test_v11_ask_agent_aus_dem_admin_lauf_erbt_die_sperre(client, admin_headers, unlocked, fake_portfolio, run_ctx, posted,
                                                         specialist, tmp_path):
    """Der Admin-Lauf läuft als testuser; sein Spezialist gehört ebenfalls testuser (gleicher Besitzer) – die Sperre
    wird trotzdem vererbt, weil der Lauf selbst schon als fremd markiert ist."""
    s = _session()
    _post(client, admin_headers, s.id)
    ctx = run_ctx[-1]
    ctx.workspace = tmp_path
    r = asyncio.run(ask_agent._execute({"agent_id": specialist["id"], "task": "Portfolio?", "goal": "Stand",
                                        "deliverable": "Zahlen", "wait": True}, ctx))
    assert r.success is True
    reason = posted[0].handoff.reason
    assert f"hh-channel:v1:{FOREIGN_ORDER_CHANNEL}" in reason
    assert channel_from_reason(reason) == FOREIGN_ORDER_CHANNEL


def test_v11_ask_agent_aus_besitzer_lauf_ohne_markierung(client, auth_headers, unlocked, run_ctx, posted, specialist, tmp_path):
    s = _session()
    _post(client, auth_headers, s.id)
    ctx = run_ctx[-1]
    ctx.workspace = tmp_path
    assert asyncio.run(ask_agent._execute({"agent_id": specialist["id"], "task": "Portfolio?", "goal": "Stand",
                                           "deliverable": "Zahlen", "wait": True}, ctx)).success is True
    assert "hh-channel" not in posted[0].handoff.reason


def test_echter_kanal_hat_vorrang_bei_fremdem_ausloeser(client, admin_headers, unlocked, fake_portfolio, run_ctx, tmp_path):
    """Sitzung aus WhatsApp, Admin schreibt hinein: Kanal bleibt whatsapp (Hinweis nennt WhatsApp)."""
    from hydrahive.communication import _session_lookup
    s = _session_lookup.find_or_create(agent_id="test-agent-user", user_id="testuser", channel="whatsapp",
                                       external_user_id="ext-wa")
    _post(client, admin_headers, s.id)
    ctx = run_ctx[-1]
    assert ctx.channel == "whatsapp"
    assert _call(ctx, tmp_path).error == "Diese Daten gibt es nur in HydraHive, nicht über WhatsApp."
    assert sessions_db.get(s.id).channel == "whatsapp"


def test_run_channel_baustein():
    from hydrahive.runner.runner import _run_channel
    assert _run_channel(None, "testuser", None) is None                          # interne Läufe: unverändert
    assert _run_channel("whatsapp", "testuser", None) == "whatsapp"
    assert _run_channel("", "testuser", "testuser") is None                      # Besitzerin selbst
    assert _run_channel(None, "testuser", "admin") == FOREIGN_ORDER_CHANNEL      # fremder Auslöser
    assert _run_channel("whatsapp", "testuser", "admin") == "whatsapp"           # echter Kanal hat Vorrang
    assert _run_channel(None, "testuser", "") == FOREIGN_ORDER_CHANNEL           # Auslöser unbekannt → fremd
