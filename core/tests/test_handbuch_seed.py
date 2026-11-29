"""Handbuch-Beispieldaten (docs/specs/handbuch-screenshots.md §3.1, Etappe S2: D1–D5).

seed.py läuft gegen eine Fake-API (kein Netz, keine echte Instanz); seed_local.py gegen die echten Speicher des Kerns
in der Test-Umgebung (tmp-Verzeichnisse aus conftest). Keine echte KI, kein echter Server.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
import uuid
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
HB = REPO / "scripts" / "handbuch"
WIKI = REPO / "scripts" / "wiki"

URL = "http://handbuch.invalid:8000"
ENV = {"HH_HANDBUCH_URL": URL, "HH_HANDBUCH_ADMIN": "admin", "HH_HANDBUCH_PW": "geheim-nur-im-test"}


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(path.parent))
    return mod


@pytest.fixture
def seed():
    return _load(HB / "seed.py", "hb_seed")


@pytest.fixture
def seed_local():
    return _load(HB / "seed_local.py", "hb_seed_local")


@pytest.fixture
def daten():
    return json.loads((HB / "daten.json").read_text(encoding="utf-8"))


# --- Fake-API: bildet nur ab, was seed.py benutzt (Antwortformen wie die echten Routen) ----------------------------

class FakeApi:
    def __init__(self, extra_users=()):
        self.users = {"admin": {"pw": ENV["HH_HANDBUCH_PW"], "role": "admin"}}
        for u in extra_users:   # vorhandene Märchen-Nutzer haben das Passwort, das seed.py beim Anlegen vergibt
            self.users[u] = {"pw": "maerchen-test", "role": "user"}
        self.projects, self.agents, self.sessions, self.flows, self.creds, self.keys = [], [], [], [], {}, {}
        self.tokens: dict[str, str] = {}
        self.llm = {"providers": [], "default_model": ""}
        self.calls: list[tuple[str, str]] = []
        self.n = 0

    def _id(self, prefix):
        self.n += 1
        return f"{prefix}-{self.n}"

    def _who(self, token):
        return self.tokens.get(token or "")

    def request(self, method, path, body=None, token=None):
        self.calls.append((method, path))
        who = self._who(token)
        if (method, path) == ("POST", "/api/auth/login"):
            u = self.users.get(body["username"])
            if not u or u["pw"] != body["password"]:
                return 401, {"detail": {"code": "invalid_credentials"}}
            tok = f"tok-{body['username']}-{self._id('t')}"
            self.tokens[tok] = body["username"]
            return 200, {"access_token": tok, "username": body["username"], "role": u["role"]}
        if who is None:
            return 401, {"detail": {"code": "not_authenticated"}}
        is_key = token.startswith("hhk_")
        role = self.users[who]["role"]
        if path.startswith("/api/credentials") and not is_key:
            return 423, {"detail": {"code": "vault_locked"}}          # Login-Token braucht die Vault-PIN
        if path == "/api/users":
            if role != "admin":
                return 403, {"detail": {"code": "admin_required"}}
            if method == "GET":
                return 200, [{"user_id": f"id-{n}", "username": n, "role": u["role"]} for n, u in self.users.items()]
            if body["username"] in self.users:
                return 409, {"detail": {"code": "username_exists"}}
            self.users[body["username"]] = {"pw": body["password"], "role": body.get("role", "user")}
            return 201, {"username": body["username"], "role": body.get("role", "user")}
        if path == "/api/projects":
            if method == "GET":
                return 200, copy.deepcopy(self.projects)
            if body["name"] in {p["name"] for p in self.projects}:
                return 409, {"detail": {"code": "exists"}}
            members = [m if isinstance(m, dict) else {"username": m, "role": "write"} for m in body.get("members", [])]
            p = {"id": self._id("proj"), "name": body["name"], "description": body.get("description", ""),
                 "members": members, "created_by": who}
            self.projects.append(p)
            return 201, {**p, "warnings": []}
        m = re.fullmatch(r"/api/projects/([^/]+)/members/([^/]+)", path)
        if m and method == "POST":
            p = next(x for x in self.projects if x["id"] == m.group(1))
            if m.group(2) not in self.users:
                return 400, {"detail": {"code": "validation_error"}}
            p["members"] = [x for x in p["members"] if x["username"] != m.group(2)]
            p["members"].append({"username": m.group(2), "role": (body or {}).get("role", "write")})
            return 200, p
        if path == "/api/agents":
            if method == "GET":
                return 200, copy.deepcopy(self.agents)
            a = {"id": self._id("agent"), "name": body["name"], "type": body["type"],
                 "owner": body.get("owner") or who, "description": body.get("description", "")}
            self.agents.append(a)
            return 201, a
        if path.startswith("/api/sessions/page"):
            mine = [s for s in self.sessions if s["user_id"] == who]
            return 200, {"items": copy.deepcopy(mine), "total": len(mine), "limit": 200, "offset": 0, "has_more": False}
        if path == "/api/sessions" and method == "POST":
            s = {"id": self._id("sess"), "agent_id": body["agent_id"], "user_id": who,
                 "project_id": body.get("project_id"), "title": body.get("title")}
            self.sessions.append(s)
            return 201, s
        if path == "/api/llm":
            if self.users.get(who, {}).get("role") != "admin":
                return 403, {"detail": {"code": "admin_required"}}
            if method == "GET":
                return 200, json.loads(json.dumps(self.llm))
            self.llm = json.loads(json.dumps(body))
            return 200, self.llm
        if path == "/api/butler/flows":
            if method == "GET":
                return 200, [f for f in self.flows if f["owner"] == who]
            if any(f["flow_id"] == body["flow_id"] and f["owner"] == who for f in self.flows):
                return 409, {"detail": {"code": "butler_flow_id_taken"}}
            self.flows.append({**body, "owner": who})
            return 201, {**body, "owner": who}
        if path == "/api/credentials":
            if method == "GET":
                return 200, [{"name": n, "value": "", "value_set": True} for (o, n) in self.creds if o == who]
            self.creds[(who, body["name"])] = body
            return 201, {"name": body["name"], "value": ""}
        if path == "/api/auth/apikeys" and method == "POST":
            if is_key:
                return 403, {"detail": {"code": "session_required"}}
            kid, plain = self._id("key"), f"hhk_{uuid.uuid4().hex}"
            self.keys[kid] = {"name": body["name"], "username": who}
            self.tokens[plain] = who
            return 201, {"key": plain, "name": body["name"], "username": who}
        if path.startswith("/api/auth/apikeys"):
            if method == "GET":
                return 200, [{"id": k, **v} for k, v in self.keys.items() if v["username"] == who]
            kid = path.rsplit("/", 1)[1]
            self.keys.pop(kid, None)
            return 204, None
        return 404, {"detail": {"code": "not_found", "path": path}}

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and c[1] != "/api/auth/login"]

    def state(self):
        """Zustand ohne laufende Nummern – vergleichbar zwischen Läufen auf verschiedenen Instanzen."""
        strip = lambda items, drop: sorted(  # noqa: E731
            ({k: v for k, v in i.items() if k not in drop} for i in items), key=lambda d: json.dumps(d, sort_keys=True))
        agent_name = {a["id"]: a["name"] for a in self.agents}
        proj_name = {p["id"]: p["name"] for p in self.projects}
        return {
            "users": {n: u["role"] for n, u in self.users.items()},
            "projects": strip(self.projects, {"id"}),
            "agents": strip(self.agents, {"id"}),
            "sessions": sorted((s["user_id"], agent_name[s["agent_id"]], s["title"], proj_name.get(s["project_id"]))
                               for s in self.sessions),
            "flows": strip(self.flows, set()),
            "creds": {f"{o}/{n}": c["value"] for (o, n), c in self.creds.items()},
            "keys": len(self.keys),
        }


def _run(seed, api, daten, **kw):
    return seed.run(api, daten, url=URL, admin=ENV["HH_HANDBUCH_ADMIN"], admin_pw=ENV["HH_HANDBUCH_PW"],
                    seed_pw=kw.pop("seed_pw", "maerchen-test"), **kw)


# --- D1/D3: alles über die API, Märchen-Inhalt aus daten.json -----------------------------------------------------

def test_d1_legt_nutzer_projekte_agenten_butler_credential_sessions_ueber_die_api_an(seed, daten):
    api = FakeApi()
    _run(seed, api, daten)
    st = api.state()
    assert st["users"] == {"admin": "admin", "schneewittchen": "admin", "rumpelstilzchen": "user"}
    assert {p["name"] for p in st["projects"]} == {"Lebkuchenhaus renovieren", "Zauberbohnen-Ernte"}
    for p in st["projects"]:
        assert {"username": "rumpelstilzchen", "role": "write"} in p["members"]
        assert {"username": "schneewittchen", "role": "admin"} in p["members"]
    assert len(st["agents"]) == len(daten["agenten"]) and all(a["owner"] in ("schneewittchen", "rumpelstilzchen")
                                                              for a in st["agents"])
    assert [f["flow_id"] for f in st["flows"]] == [d["flow_id"] for d in daten["butler"]]
    assert all(f["enabled"] is False for f in st["flows"])            # Beispiel-Flow darf nichts auslösen
    assert len(st["sessions"]) == len(daten["chats"])
    (cred,) = daten["credentials"]
    assert st["creds"] == {f"{cred['besitzer']}/{cred['name']}": cred["wert"]}
    assert "PLATZHALTER" in cred["wert"]


def test_d1_credential_nur_ueber_einen_kurzlebigen_api_key_und_der_key_bleibt_nicht_liegen(seed, daten):
    api = FakeApi()
    _run(seed, api, daten)
    assert api.state()["keys"] == 0 and api.creds                    # Vault sperrt Login-Token (423) – Key war nötig
    assert ("POST", "/api/auth/apikeys") in api.calls


def test_d1_raeumt_den_api_key_auch_bei_fehler_weg(seed, daten):
    api = FakeApi()
    orig = api.request

    def boom(method, path, body=None, token=None):
        if method == "POST" and path == "/api/credentials":
            return 500, {"detail": {"code": "kaputt"}}
        return orig(method, path, body, token)

    api.request = boom
    with pytest.raises(seed.SeedError):
        _run(seed, api, daten)
    assert api.state()["keys"] == 0


def test_d1_projektfehler_nennt_den_code_und_hinweis(seed, daten):
    api = FakeApi()
    orig = api.request

    def no_llm(method, path, body=None, token=None):
        if method == "POST" and path == "/api/projects":
            return 400, {"detail": {"code": "template_primary_unavailable", "params": {"template": "projekt-master"}}}
        return orig(method, path, body, token)

    api.request = no_llm
    with pytest.raises(seed.SeedError) as e:
        _run(seed, api, daten)
    assert "template_primary_unavailable" in str(e.value) and "LLM" in str(e.value)


def test_d3_inhalte_aus_dem_maerchen(daten):
    names = {u["username"] for u in daten["nutzer"]}
    assert names == {"schneewittchen", "rumpelstilzchen"}
    assert next(u for u in daten["nutzer"] if u["username"] == "schneewittchen")["rolle"] == "admin"
    assert {p["name"] for p in daten["projekte"]} == {"Lebkuchenhaus renovieren", "Zauberbohnen-Ernte"}
    assert any("Spinnrad steht im Turmzimmer" in g["inhalt"] for g in daten["gedaechtnis"])
    assert daten["chats"] and all(len(c["nachrichten"]) >= 4 for c in daten["chats"])
    assert daten["kristalle"]


def test_d3_daten_verweise_sind_stimmig(daten):
    users = {u["username"] for u in daten["nutzer"]}
    agents = {(a["besitzer"], a["name"]) for a in daten["agenten"]}
    projects = {p["name"] for p in daten["projekte"]}
    chats = {(c["besitzer"], c["titel"]) for c in daten["chats"]}
    assert {a["besitzer"] for a in daten["agenten"]} <= users
    for c in daten["chats"]:
        assert (c["besitzer"], c["agent"]) in agents and c.get("projekt") in (None, *projects)
        assert {n["von"] for n in c["nachrichten"]} <= {"nutzer", "assistent"}
        assert c["nachrichten"][0]["von"] == "nutzer" and c["nachrichten"][-1]["von"] == "assistent"
    for g in daten["gedaechtnis"]:
        assert (g["besitzer"], g["agent"]) in agents and g.get("projekt") in (None, *projects)
    for k in daten["kristalle"]:
        assert (k["besitzer"], k["chat"]) in chats
    for b in daten["butler"]:
        assert b["besitzer"] in users
    assert {c["besitzer"] for c in daten["credentials"]} <= users


# --- D4: wiederholbar, Datenschutz ------------------------------------------------------------------------------

def test_d4_zweiter_lauf_legt_nichts_doppelt_an(seed, daten):
    api = FakeApi()
    first = _run(seed, api, daten)
    after_first = api.state()
    writes_first = len(api.writes())
    second = _run(seed, api, daten)
    assert api.state() == after_first
    assert second["angelegt"] == [] and len(second["vorhanden"]) == len(first["angelegt"])
    assert [c for c in api.writes()[writes_first:] if c[1] not in ("/api/auth/apikeys",) and
            not c[1].startswith("/api/auth/apikeys/")] == []


def test_d4_nach_snapshot_restore_gleicher_stand(seed, daten):
    a, b = FakeApi(), FakeApi()                                       # zweite, frisch zurückgesetzte Instanz
    _run(seed, a, daten)
    _run(seed, b, daten)
    assert a.state() == b.state()


def test_d4_teilweise_vorhandene_daten_werden_ergaenzt(seed, daten):
    api = FakeApi(extra_users=["rumpelstilzchen"])
    _run(seed, api, daten)
    assert api.state()["users"]["rumpelstilzchen"] == "user" and "schneewittchen" in api.state()["users"]
    assert len(api.projects) == 2


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def test_d4_kein_text_trifft_die_datenschutz_muster(daten):
    build = _load(WIKI / "build.py", "wiki_build_fuer_seed")
    text = "\n".join(_strings(daten))
    assert build.check_public("daten", text) == []
    for s in _strings(daten):
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", s), f"E-Mail-Adresse: {s}"
        assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", s), f"IP-Adresse: {s}"
        for url in re.findall(r"https?://[^\s/]+", s):
            assert url.split("//")[1].endswith(".example"), f"echte Adresse: {url}"


def test_d1_keine_zugangsdaten_im_repo():
    for f in ("seed.py", "seed_local.py", "daten.json"):
        t = (HB / f).read_text(encoding="utf-8")
        assert not re.search(r"""(?i)["']?(pw|passwort|password)["']?\s*[:=]\s*["'][^"']{4,}""", t), f
        assert not re.search(r"https?://(?!\S*\.example)\S*(\d{1,3}\.){3}\d{1,3}", t), f


# --- D5: Sicherheits-Bremse -------------------------------------------------------------------------------------

@pytest.mark.parametrize("fremd", ["max.mustermann", "bibi", "tochter"])
def test_d5_fremde_nutzer_stoppen_vor_dem_ersten_schreiben(seed, daten, fremd):
    api = FakeApi(extra_users=[fremd])
    with pytest.raises(seed.SeedError) as e:
        _run(seed, api, daten)
    assert "fremde Nutzer" in str(e.value) and api.writes() == []
    assert set(api.users) == {"admin", fremd}


def test_d5_admin_und_maerchen_nutzer_sind_erlaubt(seed, daten):
    api = FakeApi(extra_users=["schneewittchen", "rumpelstilzchen"])
    _run(seed, api, daten)                                            # kein Abbruch


def test_d5_url_muss_zur_umgebungsvariable_passen(seed, monkeypatch, capsys):
    made = []
    monkeypatch.setattr(seed, "HttpApi", lambda url: made.append(url) or FakeApi())
    rc = seed.main(["--url", "http://anderer-server.invalid:8000"], dict(ENV))
    assert rc != 0 and made == []                                     # nicht einmal verbunden
    assert "HH_HANDBUCH_URL" in capsys.readouterr().err


def test_d5_url_vergleich_ignoriert_schreibweise_und_schraegstrich(seed, monkeypatch):
    api = FakeApi()
    monkeypatch.setattr(seed, "HttpApi", lambda url: api)
    assert seed.main(["--url", URL.upper().replace("HTTP", "http") + "/"], dict(ENV)) == 0
    assert "schneewittchen" in api.users


@pytest.mark.parametrize("missing", ["HH_HANDBUCH_URL", "HH_HANDBUCH_ADMIN", "HH_HANDBUCH_PW"])
def test_d1_ohne_umgebungsvariable_kein_lauf(seed, monkeypatch, missing, capsys):
    monkeypatch.setattr(seed, "HttpApi", lambda url: pytest.fail("darf nicht verbinden"))
    env = {k: v for k, v in ENV.items() if k != missing}
    assert seed.main([], env) != 0 and missing in capsys.readouterr().err


def test_d5_fremde_nutzer_ergeben_exit_code_und_meldung(seed, monkeypatch, capsys):
    api = FakeApi(extra_users=["fremder"])
    monkeypatch.setattr(seed, "HttpApi", lambda url: api)
    assert seed.main([], dict(ENV)) == 2
    assert "fremde Nutzer" in capsys.readouterr().err and api.writes() == []


def test_d5_url_ohne_http_wird_abgelehnt(seed, monkeypatch):
    monkeypatch.setattr(seed, "HttpApi", lambda url: pytest.fail("darf nicht verbinden"))
    assert seed.main([], {**ENV, "HH_HANDBUCH_URL": "file:///etc/passwd"}) != 0


def test_ausgabe_enthaelt_kein_passwort(seed, monkeypatch, capsys):
    api = FakeApi()
    monkeypatch.setattr(seed, "HttpApi", lambda url: api)
    seed.main([], dict(ENV))
    out = capsys.readouterr()
    assert ENV["HH_HANDBUCH_PW"] not in out.out + out.err and "hhk_" not in out.out + out.err


# --- D2: seed_local.py – echte Speicher des Kerns in der Test-Umgebung --------------------------------------------

@pytest.fixture
def instanz(setup_test_env):
    """Agenten, Projekte und Sessions so, wie seed.py sie über die API angelegt hätte – mit eigenen Namen je Test."""
    from hydrahive.db import init_db, sessions as sessions_db
    from hydrahive.settings import settings
    init_db()
    tag = uuid.uuid4().hex[:8]
    own = f"sw{tag}"
    agent_id, project_id = f"agent-{tag}", f"proj-{tag}"
    (settings.agents_dir / agent_id).mkdir(parents=True)
    (settings.agents_dir / agent_id / "config.json").write_text(json.dumps(
        {"id": agent_id, "name": "Märchenerzähler", "type": "specialist", "owner": own, "llm_model": "x",
         "created_at": "2026-01-01T00:00:00Z"}))
    (settings.projects_dir / project_id).mkdir(parents=True)
    (settings.projects_dir / project_id / "config.json").write_text(json.dumps(
        {"id": project_id, "name": f"Zauberbohnen-Ernte {tag}", "members": [], "created_at": "2026-01-01T00:00:00Z"}))
    s = sessions_db.create(agent_id=agent_id, user_id=own, project_id=project_id, title=f"Spiegel {tag}")
    daten = {
        "gedaechtnis": [
            {"besitzer": own, "agent": "Märchenerzähler", "key": "turmzimmer.spinnrad",
             "inhalt": "Das Spinnrad steht im Turmzimmer.", "projekt": None},
            {"besitzer": own, "agent": "Märchenerzähler", "key": "bohnen.giessen",
             "inhalt": "Zauberbohnen werden bei Vollmond gegossen.", "projekt": f"Zauberbohnen-Ernte {tag}"}],
        "chats": [{"besitzer": own, "agent": "Märchenerzähler", "titel": f"Spiegel {tag}", "projekt": None,
                   "start": "2026-11-20T09:00:00.000+00:00",
                   "nachrichten": [{"von": "nutzer", "text": "Wer ist die Schönste?"},
                                   {"von": "assistent", "text": "Das weiß nur der Spiegel."},
                                   {"von": "nutzer", "text": "Und im Turmzimmer?"},
                                   {"von": "assistent", "text": "Dort steht das Spinnrad."}]}],
        "kristalle": [{"besitzer": own, "chat": f"Spiegel {tag}", "narrative": "Ein Gespräch über den Spiegel.",
                       "ergebnisse": ["Das Spinnrad wurde gefunden."], "lehren": ["Der Spiegel sagt die Wahrheit."]}],
    }
    return {"daten": daten, "own": own, "agent_id": agent_id, "project_id": project_id, "session": s, "tag": tag}


def test_d2_schreibt_gedaechtnis_chat_und_kristall_ueber_die_speicher_des_kerns(seed_local, instanz):
    from hydrahive.db import messages as messages_db
    from hydrahive.tools import _crystallize_storage, _memory_store
    out = seed_local.run(instanz["daten"])
    aid, s = instanz["agent_id"], instanz["session"]
    assert _memory_store.read_key(aid, "turmzimmer.spinnrad") == "Das Spinnrad steht im Turmzimmer."
    assert _memory_store.read_entry(aid, "bohnen.giessen")["project"] == instanz["project_id"]
    msgs = messages_db.list_for_session(s.id)
    assert [m.role for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert msgs[0].content == "Wer ist die Schönste?"
    assert msgs[1].content == [{"type": "text", "text": "Das weiß nur der Spiegel."}]
    cry = _crystallize_storage.get_crystal(aid, s.id)
    assert cry["narrative"].startswith("Ein Gespräch") and cry["lessons"] == ["Der Spiegel sagt die Wahrheit."]
    assert cry["project"] == instanz["project_id"] and cry["agent_id"] == aid
    assert out["angelegt"] and out["vorhanden"] == []


def test_d4_local_zweiter_lauf_aendert_nichts(seed_local, instanz):
    from hydrahive.db import messages as messages_db
    from hydrahive.tools import _crystallize_storage, _memory_store
    seed_local.run(instanz["daten"])
    aid, sid = instanz["agent_id"], instanz["session"].id
    before = (_memory_store.load(aid), [m.id for m in messages_db.list_for_session(sid)],
              _crystallize_storage._crystals_file(aid).read_text())
    out = seed_local.run(instanz["daten"])
    after = (_memory_store.load(aid), [m.id for m in messages_db.list_for_session(sid)],
             _crystallize_storage._crystals_file(aid).read_text())
    assert before == after and out["angelegt"] == [] and len(out["vorhanden"]) == 4   # 2 Gedächtnis, 1 Chat, 1 Kristall


def test_d4_local_nachrichten_sind_deterministisch(seed_local, instanz):
    """Nach „snapshot restore“ ergibt derselbe Lauf dieselben Nachrichten (IDs und Zeiten ändern sich nicht)."""
    from hydrahive.db import messages as messages_db
    seed_local.run(instanz["daten"])
    msgs = messages_db.list_for_session(instanz["session"].id)
    own, titel = instanz["own"], instanz["daten"]["chats"][0]["titel"]
    assert [m.id for m in msgs] == [seed_local.message_id(own, titel, n) for n in range(4)]
    assert [m.created_at for m in msgs] == ["2026-11-20T09:00:00.000+00:00", "2026-11-20T09:00:45.000+00:00",
                                            "2026-11-20T09:01:30.000+00:00", "2026-11-20T09:02:15.000+00:00"]


def test_d2_fehlende_session_bricht_ab_bevor_etwas_geschrieben_wird(seed_local, instanz):
    from hydrahive.tools import _memory_store
    daten = copy.deepcopy(instanz["daten"])
    daten["chats"][0]["titel"] = "gibt es nicht"
    daten["kristalle"][0]["chat"] = "gibt es nicht"
    with pytest.raises(seed_local.SeedLocalError) as e:
        seed_local.run(daten)
    assert "seed.py" in str(e.value) and "gibt es nicht" in str(e.value)
    assert _memory_store.load(instanz["agent_id"]) == {}


def test_d2_fehlender_agent_bricht_ab(seed_local, instanz):
    daten = copy.deepcopy(instanz["daten"])
    daten["gedaechtnis"][0]["agent"] = "Unbekannter Geist"
    with pytest.raises(seed_local.SeedLocalError) as e:
        seed_local.run(daten)
    assert "Unbekannter Geist" in str(e.value)


def test_d2_ruft_keine_ki_und_loescht_nichts():
    src = (HB / "seed_local.py").read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    assert not re.search(r"hydrahive\.(llm|runner)|import (anthropic|openai)|crystallize_session|run_session", code)
    assert not re.search(r"(?i)\bDELETE\b|\.execute\(|sqlite3|shutil\.rmtree|os\.remove|unlink\(", code)
    for needed in ("_memory_store", "messages", "sessions", "_crystallize_storage"):
        assert needed in code


def test_d2_als_root_im_dienstordner_wird_abgelehnt(seed_local, instanz, monkeypatch, capsys):
    monkeypatch.setattr(seed_local.os, "geteuid", lambda: 0)
    monkeypatch.setattr(seed_local, "_owner_uid", lambda p: 1001)
    assert seed_local.main([]) == 2
    assert "sudo -u" in capsys.readouterr().err


def test_d2_main_mit_echter_daten_json_findet_fehlende_agenten(seed_local, instanz, capsys):
    """Die echte daten.json passt nicht zur Test-Umgebung (kein Märchen-Agent) → saubere Meldung, kein Traceback."""
    assert seed_local.main([]) == 2
    assert "seed.py" in capsys.readouterr().err



def test_d2_chats_stehen_in_der_sitzungsliste_des_agenten(seed_local, instanz):
    """Probelauf 29.11.: Ohne Eintrag in tools/_sessions blieb der Reiter Sessions auf der Seite Gedächtnis leer."""
    from hydrahive.tools import _sessions
    seed_local.run(instanz["daten"])
    s = instanz["session"]
    eintrag = _sessions.session_get(s.agent_id, s.id)
    assert eintrag is not None and eintrag["first_prompt"]
    assert eintrag["project"] == instanz["project_id"]
    seed_local.run(instanz["daten"])                               # zweiter Lauf: bleibt ein Eintrag
    assert len([x for x in _sessions.session_list(s.agent_id, limit=100) if x["id"] == s.id]) == 1



def test_d1_llm_anbieter_mit_platzhalter_nur_wenn_noch_keiner_da_ist(seed, daten):
    """Bilder LLM-Seite 29.11.: Ohne Anbieter ist die Seite leer. Vorhandene Anbieter werden nie überschrieben."""
    api = FakeApi()
    api.llm["default_model"] = "bleibt"
    _run(seed, api, daten)
    assert [p["id"] for p in api.llm["providers"]] == [a["id"] for a in daten["llm_anbieter"]]
    assert all("PLATZHALTER" in p["api_key"] for p in api.llm["providers"])
    assert api.llm["default_model"] == "bleibt"                    # Rest der Konfiguration bleibt erhalten
    echt = FakeApi()
    echt.llm["providers"] = [{"id": "anthropic", "name": "Anthropic", "api_key": "echt", "models": []}]
    _run(seed, echt, daten)
    assert echt.llm["providers"] == [{"id": "anthropic", "name": "Anthropic", "api_key": "echt", "models": []}]
    assert ("PUT", "/api/llm") not in echt.calls



@pytest.mark.parametrize("url,lax", [
    ("https://192.168.1.5", True), ("https://10.0.0.2:8443", True), ("https://127.0.0.1", True),
    ("http://192.168.1.5", False), ("https://8.8.8.8", False), ("https://hydrahive.example", False),
    ("https://192.0.2.1", False),
])
def test_d5_zertifikat_nur_bei_heimnetz_ip_nicht_geprueft(seed, url, lax):
    """Echter Lauf 29.11.: seed.py scheiterte am selbstsignierten Zertifikat des Handbuch-Containers."""
    import ssl
    ctx = seed.ssl_context(url)
    assert (ctx is not None and ctx.verify_mode == ssl.CERT_NONE) is lax
