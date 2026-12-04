"""Etappe 1 (docs/specs/instance-identity.md): instance_name — Setting, Default aus Hostname,
Validierung, Systemprompt-Satz, Kopplungscode-Vorschlag."""
from __future__ import annotations


def test_normalize_instance_name_senkt_und_ersetzt_sonderzeichen():
    from hydrahive.settings._services import normalize_instance_name

    assert normalize_instance_name("HydrahiveHome") == "hydrahivehome"
    assert normalize_instance_name("My Cool Server!! 2026") == "my-cool-server-2026"
    assert normalize_instance_name("srv2034108") == "srv2034108"


def test_normalize_instance_name_leer_oder_nur_sonderzeichen_faellt_zurueck():
    from hydrahive.settings._services import normalize_instance_name

    assert normalize_instance_name("") == "hydrahive"
    assert normalize_instance_name("---") == "hydrahive"
    assert normalize_instance_name("@@@") == "hydrahive"


def test_normalize_instance_name_kuerzt_auf_32_zeichen():
    from hydrahive.settings._services import normalize_instance_name

    result = normalize_instance_name("a" * 50)
    assert len(result) == 32
    assert result == "a" * 32


def test_instance_name_default_ist_normalisierter_hostname(monkeypatch):
    from hydrahive.settings import settings

    monkeypatch.setattr(type(settings), "hostname", property(lambda self: "Weird Host Name!"))
    monkeypatch.delenv("HH_INSTANCE_NAME", raising=False)
    assert settings.instance_name == "weird-host-name"


def test_instance_name_env_var_wird_validiert_und_uebernommen(monkeypatch):
    from hydrahive.settings import settings

    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    assert settings.instance_name == "hydrahome"


def test_instance_name_ungueltige_env_var_faellt_auf_hostname_zurueck(monkeypatch):
    """Eine ENV mit verbotenen Zeichen wird NICHT direkt übernommen (Spec-Pattern [a-z0-9-]{1,32}),
    sondern normalisiert (konsistent mit dem Default-Pfad, kein kaputter Instanzname im Prompt)."""
    from hydrahive.settings import settings

    monkeypatch.setattr(type(settings), "hostname", property(lambda self: "fallback-host"))
    monkeypatch.setenv("HH_INSTANCE_NAME", "Not Valid!!")
    assert settings.instance_name == "not-valid"


def test_instance_name_override_gewinnt_ueber_env(monkeypatch, tmp_path):
    from hydrahive.settings import overrides, settings

    monkeypatch.setenv("HH_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("HH_INSTANCE_NAME", "from-env")
    overrides.set_override("instance_name", "from-gui")
    assert settings.instance_name == "from-gui"


def test_editable_settings_registriert_instance_name_mit_pattern():
    from hydrahive.settings.editable import BY_KEY

    s = BY_KEY["instance_name"]
    assert s.env_var == "HH_INSTANCE_NAME"
    assert s.group == "System"
    assert s.pattern == "[a-z0-9-]{1,32}"


# ---------- Admin-API: PUT validiert gegen pattern ----------

def test_put_instance_name_gueltig_wird_uebernommen(client, admin_headers, monkeypatch, tmp_path):
    monkeypatch.setenv("HH_CONFIG_DIR", str(tmp_path))
    r = client.put("/api/system/settings/instance_name", headers=admin_headers, json={"value": "hydrahome"})
    assert r.status_code == 200
    assert r.json()["value"] == "hydrahome"
    assert r.json()["overridden"] is True


def test_put_instance_name_ungueltig_wird_abgelehnt(client, admin_headers, monkeypatch, tmp_path):
    monkeypatch.setenv("HH_CONFIG_DIR", str(tmp_path))
    r = client.put("/api/system/settings/instance_name", headers=admin_headers, json={"value": "Not Valid!!"})
    assert r.status_code == 400
    # kein halb gesetzter Override
    from hydrahive.settings import overrides
    assert "instance_name" not in overrides.get_overrides()


def test_put_instance_name_leer_setzt_auf_hostname_default_zurueck(client, admin_headers, monkeypatch, tmp_path):
    monkeypatch.setenv("HH_CONFIG_DIR", str(tmp_path))
    client.put("/api/system/settings/instance_name", headers=admin_headers, json={"value": "hydrahome"})
    r = client.put("/api/system/settings/instance_name", headers=admin_headers, json={"value": ""})
    assert r.status_code == 200
    assert r.json()["overridden"] is False


def test_get_settings_listet_instance_name(client, admin_headers):
    r = client.get("/api/system/settings", headers=admin_headers)
    assert r.status_code == 200
    keys = {s["key"] for s in r.json()["settings"]}
    assert "instance_name" in keys


# ---------- Systemprompt-Satz ----------
# Der Satz sitzt zentral in `system_prompt.compose` (stable section) — gilt damit für JEDEN Lauf
# (Agent-Workspace wie Projekt-Workspace), nicht nur in `_run_workspace.project_layout_hint`.

def test_compose_stable_section_enthaelt_instanzsatz(monkeypatch, tmp_path):
    from hydrahive.runner import system_prompt

    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    stable, _volatile, _summary = system_prompt.compose(
        "Basisprompt", extra_system=None, workspace=tmp_path, summary=None, skills=None,
        longterm_memory=False, tool_schemas=[], allowed_tools=[],
    )
    assert "hydrahome" in stable
    assert "HydraHive-Server" in stable
    assert "Du läufst auf dem HydraHive-Server `hydrahome`" in stable


def test_compose_instanzsatz_nennt_auch_den_hostnamen(monkeypatch, tmp_path):
    from hydrahive.runner import system_prompt
    from hydrahive.settings import settings

    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    monkeypatch.setattr(type(settings), "hostname", property(lambda self: "srv2034108"))
    stable, _volatile, _summary = system_prompt.compose(
        "Basisprompt", extra_system=None, workspace=tmp_path, summary=None, skills=None,
        longterm_memory=False, tool_schemas=[], allowed_tools=[],
    )
    assert "srv2034108" in stable


# ---------- Kopplungscode schlägt instance_name vor ----------

def test_suggest_from_tailscale_nutzt_instance_name_statt_hostname(monkeypatch):
    from hydrahive.federation import peer_suggest

    monkeypatch.setenv("HH_INSTANCE_NAME", "hydrahome")
    status = {"connected": True, "ip": "100.64.1.2", "hostname": "srv2034108"}
    suggestion = peer_suggest.suggest_from_tailscale(status)
    assert suggestion == {"name": "hydrahome", "url": "https://100.64.1.2"}


def test_suggest_from_tailscale_ohne_instance_name_env_faellt_auf_hostname_zurueck(monkeypatch):
    """Ohne HH_INSTANCE_NAME greift `settings.instance_name` selbst (= normalisierter echter Hostname
    dieser Maschine) — der Vorschlag bleibt deshalb nicht auf dem (ggf. ungültigen) Tailscale-Hostnamen
    stehen, sondern nutzt konsistent dieselbe Quelle wie der Systemprompt-Satz."""
    from hydrahive.federation import peer_suggest
    from hydrahive.settings import settings

    monkeypatch.delenv("HH_INSTANCE_NAME", raising=False)
    monkeypatch.setattr(type(settings), "hostname", property(lambda self: "Weird Host!!"))
    status = {"connected": True, "ip": "100.64.1.2", "hostname": "irrelevant-tailscale-hostname"}
    suggestion = peer_suggest.suggest_from_tailscale(status)
    assert suggestion == {"name": "weird-host", "url": "https://100.64.1.2"}
