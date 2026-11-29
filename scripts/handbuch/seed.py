#!/usr/bin/env python3
"""Beispieldaten für das Handbuch über die API einspielen (docs/specs/handbuch-screenshots.md §3.1, Etappe S2).

Füllt eine FRISCH zurückgesetzte Handbuch-Instanz mit Märchen- und Fantasy-Daten aus daten.json: Nutzer, Agenten,
Projekte, Butler-Flow, Credential (Platzhalter) und leere Chat-Sessions. Alles geht über die normale API.
Gedächtnis, Chat-Verläufe und Kristalle haben keine Schreib-API – die füllt seed_local.py auf der Instanz selbst.

Aufruf: Das Backend lauscht nur lokal in der Instanz, deshalb läuft das Skript IM Container (nur
Standardbibliothek nötig). Die Dateien nach /tmp legen, nicht ins Git-Checkout der Instanz (sonst scheitert dort
später `git pull`):

    incus file push scripts/handbuch/seed.py scripts/handbuch/seed_local.py scripts/handbuch/daten.json \\
        handbuch/tmp/handbuch-seed/
    incus exec handbuch --env HH_HANDBUCH_URL=http://localhost:8001 --env HH_HANDBUCH_ADMIN=<admin> \\
        --env HH_HANDBUCH_PW=<passwort> [--env HH_HANDBUCH_SEED_PW=<passwort der Märchen-Nutzer>] \\
        -- python3 /tmp/handbuch-seed/seed.py --url http://localhost:8001

`--url` immer mitgeben (zweite Bremse). HH_HANDBUCH_SEED_PW ist optional: ohne wird das Passwort der Märchen-Nutzer
aus HH_HANDBUCH_PW abgeleitet.

URL und Zugang stehen NIE im Code oder Repo, nur in der Umgebung. Sicherheits-Bremsen (D5):
- `--url` muss mit HH_HANDBUCH_URL übereinstimmen (sonst Abbruch, es wird nicht einmal verbunden).
- Hat die Instanz andere Nutzer als den Admin und die Märchen-Nutzer, bricht das Skript ab, bevor es etwas schreibt.

Wiederholbar (D4): Vor jedem Anlegen wird geprüft, ob es das Objekt schon gibt. Ein zweiter Lauf ändert nichts.
Passwörter der Märchen-Nutzer: aus HH_HANDBUCH_PW abgeleitet (HMAC), also nach `incus snapshot restore` wieder gleich
und nirgends gespeichert. Ausgegeben wird nie ein Passwort.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Protocol

HERE = Path(__file__).resolve().parent
DATEN = HERE / "daten.json"
KEY_NAME = "handbuch-seed-temp"      # kurzlebiger API-Key nur für das Credential (die Zugangsdaten-Seite sperrt Login-Token)

#: Fehlercodes der API, zu denen es einen konkreten Hinweis gibt.
HINWEISE = {
    "template_primary_unavailable": "Auf der Instanz ist kein passendes LLM konfiguriert. Erst unter Einstellungen → "
                                    "LLM ein Modell eintragen (der Seed legt keine Zugangsdaten für KI-Anbieter an).",
    "project_agent_invalid": "Der Projekt-Agent ließ sich nicht anlegen – meist fehlt ein LLM (Einstellungen → LLM).",
    "agent_needs_template": "Dem Agenten fehlt ein Template – auf der Instanz Agenten-Templates prüfen.",
}


class SeedError(Exception):
    """Ein Seed-Schritt ist fehlgeschlagen oder die Sicherheits-Bremse hat angeschlagen."""


class Api(Protocol):
    def request(self, method: str, path: str, body: Any = None, token: str | None = None) -> tuple[int, Any]: ...


def ssl_context(url: str) -> ssl.SSLContext | None:
    """Der Handbuch-Container hat ein selbstsigniertes Zertifikat. Nur für https zu einer Heimnetz-/Loopback-IP
    (RFC 1918) wird die Prüfung abgeschaltet – gegen alle anderen Adressen bleibt sie an (wie shots.py)."""
    p = urllib.parse.urlparse(url)
    if p.scheme != "https" or not p.hostname:
        return None
    try:
        ip = ipaddress.ip_address(p.hostname)
    except ValueError:
        return None
    lan = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")]
    if not any(ip in n for n in lan):
        return None
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class HttpApi:
    """Minimaler HTTP-Client (Standardbibliothek). Gibt (Status, JSON) zurück, wirft nur bei Netzwerkfehlern."""

    def __init__(self, url: str, timeout: int = 60):
        self.base = url.rstrip("/")
        self.timeout = timeout

    def request(self, method: str, path: str, body: Any = None, token: str | None = None) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout,  # noqa: S310 – Schema in main() geprüft
                                        context=ssl_context(self.base)) as r:
                raw = r.read()
                status = r.status
        except urllib.error.HTTPError as e:
            raw, status = e.read(), e.code
        except urllib.error.URLError as e:
            raise SeedError(f"Instanz nicht erreichbar ({self.base}): {e.reason}") from e
        try:
            return status, (json.loads(raw) if raw else None)
        except json.JSONDecodeError:
            return status, {"detail": {"code": "no_json"}}


def derive_pw(admin_pw: str, username: str) -> str:
    """Stabiles Passwort je Märchen-Nutzer aus dem Admin-Passwort – nie im Repo, nie in der Ausgabe."""
    return hmac.new(admin_pw.encode(), f"handbuch-seed:{username}".encode(), hashlib.sha256).hexdigest()[:32]


def _code(body: Any) -> str:
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, dict):
        return str(detail.get("code") or "unbekannt")
    return str(detail or "unbekannt")


def _fail(was: str, status: int, body: Any) -> SeedError:
    code = _code(body)
    hint = HINWEISE.get(code)
    return SeedError(f"{was} fehlgeschlagen: HTTP {status}, Code {code}" + (f". {hint}" if hint else ""))


def _ok(was: str, res: tuple[int, Any], erlaubt: tuple[int, ...] = (200, 201, 204)) -> Any:
    status, body = res
    if status not in erlaubt:
        raise _fail(was, status, body)
    return body


class _Run:
    def __init__(self, api: Api, daten: dict, admin: str, admin_pw: str, seed_pw: str | None):
        self.api, self.d, self.admin, self.admin_pw, self.seed_pw = api, daten, admin, admin_pw, seed_pw
        self.angelegt: list[str] = []
        self.vorhanden: list[str] = []
        self.tokens: dict[str, str] = {}

    # -- Hilfen --------------------------------------------------------------------------------------------------
    def login(self, user: str) -> str:
        if user in self.tokens:
            return self.tokens[user]
        pw = self.admin_pw if user == self.admin else (self.seed_pw or derive_pw(self.admin_pw, user))
        body = _ok(f"Anmeldung als {user}", self.api.request("POST", "/api/auth/login", {"username": user, "password": pw}),
                   (200,))
        self.tokens[user] = body["access_token"]
        return self.tokens[user]

    def mark(self, neu: bool, label: str) -> None:
        (self.angelegt if neu else self.vorhanden).append(label)

    # -- Schritte ------------------------------------------------------------------------------------------------
    def bremse(self) -> list[dict]:
        """D5: fremde Nutzer → Abbruch, bevor irgendetwas geschrieben wird."""
        users = _ok("Nutzerliste", self.api.request("GET", "/api/users", token=self.login(self.admin)))
        erlaubt = {self.admin, "admin", *(u["username"] for u in self.d["nutzer"])}
        fremd = sorted({u["username"] for u in users} - erlaubt)
        if fremd:
            raise SeedError(
                f"Abbruch: Die Instanz hat fremde Nutzer ({len(fremd)}: {', '.join(fremd)}). Der Seed läuft nur auf einer "
                "frisch zurückgesetzten Handbuch-Instanz (incus snapshot restore handbuch leer). Es wurde nichts geschrieben.")
        return users

    def nutzer(self, users: list[dict]) -> None:
        have = {u["username"] for u in users}
        tok = self.login(self.admin)
        for u in self.d["nutzer"]:
            name = u["username"]
            if name in have:
                self.mark(False, f"Nutzer {name}")
                continue
            pw = self.seed_pw or derive_pw(self.admin_pw, name)
            _ok(f"Nutzer {name} anlegen",
                self.api.request("POST", "/api/users", {"username": name, "password": pw, "role": u["rolle"]}, tok), (201,))
            self.mark(True, f"Nutzer {name}")

    def agenten(self) -> dict[tuple[str, str], str]:
        tok = self.login(self.admin)
        have = {(a["owner"], a["name"]): a["id"]
                for a in _ok("Agentenliste", self.api.request("GET", "/api/agents", token=tok))}
        for a in self.d["agenten"]:
            key = (a["besitzer"], a["name"])
            if key in have:
                self.mark(False, f"Agent {a['name']} ({a['besitzer']})")
                continue
            made = _ok(f"Agent {a['name']} anlegen", self.api.request("POST", "/api/agents", {
                "type": a.get("typ", "specialist"), "name": a["name"], "owner": a["besitzer"],
                "description": a.get("beschreibung", "")}, tok), (201,))
            have[key] = made["id"]
            self.mark(True, f"Agent {a['name']} ({a['besitzer']})")
        return have

    def projekte(self) -> dict[str, str]:
        tok = self.login(self.admin)
        have = {p["name"]: p for p in _ok("Projektliste", self.api.request("GET", "/api/projects", token=tok))}
        for p in self.d["projekte"]:
            name = p["name"]
            if name not in have:
                made = _ok(f"Projekt {name} anlegen", self.api.request("POST", "/api/projects", {
                    "name": name, "description": p.get("beschreibung", ""), "members": p["mitglieder"]}, tok), (201,))
                have[name] = made
                self.mark(True, f"Projekt {name}")
                continue
            self.mark(False, f"Projekt {name}")
            present = {m["username"]: m["role"] for m in have[name].get("members", [])}
            for m in p["mitglieder"]:                     # Teilzustand ergänzen, nichts doppelt
                if m["username"] not in present:
                    _ok(f"Mitglied {m['username']} in {name}", self.api.request(
                        "POST", f"/api/projects/{have[name]['id']}/members/{m['username']}", {"role": m["role"]}, tok))
                    self.angelegt.append(f"Mitglied {m['username']} in {name}")
        return {n: p["id"] for n, p in have.items()}

    def llm(self) -> None:
        """LLM-Anbieter mit Platzhalter-Schlüssel – sonst ist die Seite LLM-Konfiguration leer. Nur wenn die Instanz
        noch keinen Anbieter hat: vorhandene Anbieter werden nie überschrieben."""
        mine = self.d.get("llm_anbieter") or []
        if not mine:
            return
        tok = self.login(self.admin)
        cfg = _ok("LLM-Konfiguration", self.api.request("GET", "/api/llm", token=tok))
        label = "LLM-Anbieter " + ", ".join(a["name"] for a in mine)
        if cfg.get("providers"):
            self.mark(False, label)
            return
        providers = [{"id": a["id"], "name": a["name"], "api_key": a["schluessel"], "models": list(a["modelle"])}
                     for a in mine]
        _ok("LLM-Anbieter anlegen", self.api.request("PUT", "/api/llm", {**cfg, "providers": providers}, tok))
        self.mark(True, label)

    def pro_nutzer(self, agents: dict[tuple[str, str], str], projects: dict[str, str]) -> None:
        owners = [u["username"] for u in self.d["nutzer"]]
        for owner in owners:
            tok = self.login(owner)
            self.chats(owner, tok, agents, projects)
            self.butler(owner, tok)
            self.credentials(owner, tok)

    def chats(self, owner: str, tok: str, agents: dict, projects: dict) -> None:
        mine = [c for c in self.d["chats"] if c["besitzer"] == owner]
        if not mine:
            return
        page = _ok(f"Sessions von {owner}", self.api.request("GET", "/api/sessions/page?limit=200", token=tok))
        have = {(s["agent_id"], s["title"]) for s in page["items"]}
        for c in mine:
            aid = agents[(owner, c["agent"])]
            label = f"Chat {c['titel']} ({owner})"
            if (aid, c["titel"]) in have:
                self.mark(False, label)
                continue
            body: dict[str, Any] = {"agent_id": aid, "title": c["titel"]}
            if c.get("projekt"):
                body["project_id"] = projects[c["projekt"]]
            _ok(f"Chat {c['titel']} anlegen", self.api.request("POST", "/api/sessions", body, tok), (201,))
            self.mark(True, label)

    def butler(self, owner: str, tok: str) -> None:
        mine = [b for b in self.d["butler"] if b["besitzer"] == owner]
        if not mine:
            return
        have = {f["flow_id"] for f in _ok("Butler-Flows", self.api.request("GET", "/api/butler/flows", token=tok))}
        for b in mine:
            label = f"Butler-Flow {b['flow_id']} ({owner})"
            if b["flow_id"] in have:
                self.mark(False, label)
                continue
            body = {k: v for k, v in b.items() if k != "besitzer"}
            body.setdefault("scope", "user")
            _ok(f"Butler-Flow {b['flow_id']} anlegen", self.api.request("POST", "/api/butler/flows", body, tok), (201,))
            self.mark(True, label)

    def credentials(self, owner: str, tok: str) -> None:
        mine = [c for c in self.d["credentials"] if c["besitzer"] == owner]
        if not mine:
            return
        # Die Zugangsdaten-Seite verlangt für Login-Token die Vault-PIN (423). Ein API-Key ist Hintergrund-Zugriff –
        # kurzlebig, wird in jedem Fall wieder entfernt.
        self._drop_keys(tok)
        made = _ok("API-Key für Credential", self.api.request("POST", "/api/auth/apikeys", {"name": KEY_NAME}, tok), (201,))
        try:
            key = made["key"]
            have = {c["name"] for c in _ok("Credentials", self.api.request("GET", "/api/credentials", token=key))}
            for c in mine:
                label = f"Credential {c['name']} ({owner})"
                if c["name"] in have:
                    self.mark(False, label)
                    continue
                _ok(f"Credential {c['name']} anlegen", self.api.request("POST", "/api/credentials", {
                    "name": c["name"], "type": c["typ"], "value": c["wert"], "url_pattern": c["url_muster"],
                    "description": c.get("beschreibung", "")}, key), (201,))
                self.mark(True, label)
        finally:
            self._drop_keys(tok)

    def _drop_keys(self, tok: str) -> None:
        status, keys = self.api.request("GET", "/api/auth/apikeys?mine=true", token=tok)
        if status != 200:
            return
        for k in keys or []:
            if k.get("name") == KEY_NAME:
                self.api.request("DELETE", f"/api/auth/apikeys/{k['id']}", token=tok)


def run(api: Api, daten: dict, *, url: str, admin: str, admin_pw: str, seed_pw: str | None = None) -> dict:
    """Spielt daten ein. → {"angelegt": [...], "vorhanden": [...]}. Wirft SeedError (nichts Halbes bei Bremse)."""
    r = _Run(api, daten, admin, admin_pw, seed_pw)
    users = r.bremse()
    r.nutzer(users)
    r.llm()
    agents = r.agenten()
    projects = r.projekte()
    r.pro_nutzer(agents, projects)
    return {"angelegt": r.angelegt, "vorhanden": r.vorhanden, "url": url}


def _norm(url: str) -> str:
    return url.strip().rstrip("/").lower()


def main(argv: list[str], env: dict[str, str] | None = None) -> int:
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description="Handbuch-Beispieldaten über die API einspielen")
    ap.add_argument("--url", help="Ziel – muss mit HH_HANDBUCH_URL übereinstimmen (Sicherheits-Bremse)")
    args = ap.parse_args(argv)

    missing = [k for k in ("HH_HANDBUCH_URL", "HH_HANDBUCH_ADMIN", "HH_HANDBUCH_PW") if not env.get(k)]
    if missing:
        print(f"Fehlt in der Umgebung: {', '.join(missing)} (siehe Kopf von seed.py).", file=sys.stderr)
        return 1
    url = env["HH_HANDBUCH_URL"].strip()
    if not url.lower().startswith(("http://", "https://")):
        print("HH_HANDBUCH_URL muss mit http:// oder https:// beginnen.", file=sys.stderr)
        return 1
    if args.url is not None and _norm(args.url) != _norm(url):
        print("Abbruch: --url weicht von HH_HANDBUCH_URL ab. Der Seed läuft nur gegen den Handbuch-Container.",
              file=sys.stderr)
        return 1
    try:
        daten = json.loads(DATEN.read_text(encoding="utf-8"))
        out = run(HttpApi(url), daten, url=url, admin=env["HH_HANDBUCH_ADMIN"], admin_pw=env["HH_HANDBUCH_PW"],
                  seed_pw=env.get("HH_HANDBUCH_SEED_PW") or None)
    except SeedError as e:
        print(str(e), file=sys.stderr)
        return 2
    print(f"Seed gegen {_norm(url)}: {len(out['angelegt'])} angelegt, {len(out['vorhanden'])} schon vorhanden")
    for line in out["angelegt"]:
        print(f"  + {line}")
    for line in out["vorhanden"]:
        print(f"  = {line}")
    print("Weiter: seed_local.py auf der Instanz (Gedächtnis, Chat-Verläufe, Kristalle).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
