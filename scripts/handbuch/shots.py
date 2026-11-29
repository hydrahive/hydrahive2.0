#!/usr/bin/env python3
"""Screenshots für das Handbuch aus Anweisungen in den Hilfe-Artikeln (docs/specs/handbuch-screenshots.md §3.2, S3a).

Im Artikel steht, wo das Bild herkommt – Text und Bild veralten zusammen. Eine Anweisung ist ein HTML-Kommentar in EINER Zeile:

    <!-- shot: <app-pfad> [| klick "<Text>"] [| warte <ms>] [| breite <px>] ... | name=<datei> -->

- `<app-pfad>`   Seite der Oberfläche, z. B. `/memory` (nur Buchstaben, Ziffern, `-`, `_`, `/`).
- `klick "<Text>"`  klickt den SICHTBAREN Knopf oder Reiter mit genau diesem Text (Text darf `|` enthalten).
- `klick-enthaelt "<Text>"`  klickt den ersten sichtbaren Knopf, dessen Text diesen Text enthält (z. B. einen
  Listeneintrag mit Name und Untertitel).
- `warte <ms>`   wartet (0–10000 ms), z. B. auf nachladende Listen.
- `breite <px>`  Fensterbreite statt 1440 (320–3000), höchstens einmal.
- `name=<datei>` Dateiname ohne Endung (a–z, 0–9, `-`); das Bild heißt `bilder/<datei>.webp` neben dem Artikel.

Beispiele:

    <!-- shot: /memory | name=gedaechtnis-start -->
    <!-- shot: /memory | klick "Kristalle" | warte 800 | name=gedaechtnis-kristalle -->

Der Artikel bindet das Bild per `![Kristalle](bilder/gedaechtnis-kristalle.webp)` ein (Wiki, PDF und In-App-Hilfe lösen den
Pfad auf). Ablage: Kern `frontend/src/i18n/help/de/bilder/`, Modul `<modul>/frontend/help/de/bilder/`.

Aufruf (Entwicklungsrechner, mit dem Python der Installation, in dem Playwright + Chromium + Pillow liegen):

    HH_HANDBUCH_URL=http://<container>:<port> HH_HANDBUCH_SHOT_USER=<märchen-admin> HH_HANDBUCH_SHOT_PW=<passwort> \\
        /opt/hydrahive2/.venv/bin/python scripts/handbuch/shots.py [--nur <artikel>]... [--module <modul-checkout>]
    ... shots.py --trocken      # listet nur die Anweisungen, braucht weder Zugang noch Browser

Der Zugang kommt nur aus der Umgebung und steht nie in Ausgabe oder Repo. Seiten werden über `hydrahive.local` aufgerufen
(Chromium `--host-resolver-rules`), weil die Kopfzeile `window.location.host` zeigt – die Container-IP käme sonst aufs Bild.
Vor jedem Foto wird der sichtbare Seitentext auf Datenschutz-Muster geprüft (Abbruch ohne Bild), und das Skript bricht ab,
wenn die Instanz andere Nutzer als admin und die Märchen-Nutzer aus daten.json hat.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import os
import re
import ipaddress
import socket
import ssl
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DATEN = HERE / "daten.json"

WIDTH, HEIGHT = 1440, 900
WARN_BYTES = 150 * 1024          # Ziel (Spec §3.2); darüber nur Hinweis
MAX_BYTES = 300 * 1024           # Obergrenze – der Wiki-Bau lässt größere Bilder nicht zu
NEUTRAL_HOST = "hydrahive.local"
SETTLE_MS = 1500                 # Seiten mit SSE: kein networkidle, feste Wartezeit
MAX_WAIT_MS = 10_000

_ANWEISUNG = re.compile(r"<!--\s*shot:(.*?)-->")
_PFAD = re.compile(r"^(/|/[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*/?)$")
_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,59}$")


class ShotError(Exception):
    """Anweisung fehlerhaft, Datenschutz-Treffer, Bremse oder Aufnahme fehlgeschlagen (Meldung nennt Artikel, Zeile, Schritt)."""


class StepError(Exception):
    """Ein Schritt ließ sich auf der Seite nicht ausführen (z. B. Knopf nicht gefunden)."""

    def __init__(self, step: tuple, reason: str):
        super().__init__(reason)
        self.step, self.reason = step, reason


@dataclass(frozen=True)
class Instruction:
    artikel: Path
    label: str
    zeile: int
    pfad: str
    name: str
    schritte: tuple
    bilder: Path


# ── F1: Anweisungen lesen ────────────────────────────────────────────────────────────────────────────────────────────

def _split(inner: str) -> list[str]:
    """Teilt an `|`, aber nicht innerhalb von "…"."""
    parts, cur, quoted = [], [], False
    for ch in inner:
        if ch == '"':
            quoted = not quoted
        if ch == "|" and not quoted:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if quoted:
        raise ValueError("Anführungszeichen nicht geschlossen")
    parts.append("".join(cur).strip())
    return parts


def fmt_step(step: tuple) -> str:
    verb, arg = step
    return f'{verb} "{arg}"' if verb in ("klick", "klick-enthaelt") else f"{verb} {arg}"


def _parse_one(inner: str) -> tuple[str, str, tuple]:
    """→ (pfad, name, schritte). Wirft (ValueError(grund), schritt) als ValueError mit Schritt im Text."""
    try:
        parts = _split(inner)
    except ValueError as e:
        raise _Bad(str(e), inner.strip()) from None
    pfad = parts[0]
    if not _PFAD.match(pfad):
        raise _Bad("Pfad muss ein Pfad der Oberfläche sein, z. B. /memory", pfad or "(leer)")
    name, schritte = None, []
    for tok in parts[1:]:
        verb = tok.split(None, 1)[0] if tok else ""
        if tok.startswith("name="):
            if name is not None:
                raise _Bad("name= steht mehrfach", tok)
            if not _NAME.match(tok[5:]):
                raise _Bad("name= erlaubt nur a–z, 0–9 und - (höchstens 60 Zeichen)", tok)
            name = tok[5:]
        elif verb in ("klick", "klick-enthaelt"):
            m = re.fullmatch(verb + r'\s+"(.+)"', tok)
            if not m:
                raise _Bad(f'{verb} braucht den Text in Anführungszeichen, z. B. {verb} "Kristalle"', tok)
            schritte.append((verb, m.group(1)))
        elif verb == "warte":
            m = re.fullmatch(r"warte\s+(\d+)", tok)
            if not m or int(m.group(1)) > MAX_WAIT_MS:
                raise _Bad(f"warte braucht Millisekunden von 0 bis {MAX_WAIT_MS}", tok)
            schritte.append(("warte", int(m.group(1))))
        elif verb == "breite":
            m = re.fullmatch(r"breite\s+(\d+)", tok)
            if not m or not 320 <= int(m.group(1)) <= 3000:
                raise _Bad("breite braucht Pixel von 320 bis 3000", tok)
            if any(s[0] == "breite" for s in schritte):
                raise _Bad("breite steht mehrfach", tok)
            schritte.append(("breite", int(m.group(1))))
        else:
            raise _Bad("unbekannter Schritt (erlaubt: klick \"…\", klick-enthaelt \"…\", warte <ms>, breite <px>, name=<datei>)", tok or "(leer)")
    if name is None:
        raise _Bad("name=<datei> fehlt", inner.strip())
    return pfad, name, tuple(schritte)


class _Bad(Exception):
    def __init__(self, reason: str, step: str):
        super().__init__(reason)
        self.reason, self.step = reason, step


def parse_article(path: Path, label: str, bilder: Path) -> list[Instruction]:
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        m = _ANWEISUNG.search(line)
        if not m:
            continue
        try:
            pfad, name, schritte = _parse_one(m.group(1))
        except _Bad as e:
            raise ShotError(f"{path.name}, Zeile {n}: {e.reason} → Schritt: {e.step}") from None
        out.append(Instruction(path, label, n, pfad, name, schritte, bilder))
    return out


def collect(core: Path, mods: Path | None, nur: list[str] | None = None) -> list[Instruction]:
    """Alle Anweisungen aus Kern- und Modul-Artikeln, Kern zuerst, je Ordner nach Dateiname."""
    found: list[Instruction] = []
    cdir = core / "frontend" / "src" / "i18n" / "help" / "de"
    sources = [(cdir, "core", cdir / "bilder")] if cdir.is_dir() else []
    if mods is not None and mods.is_dir():
        for m in sorted(p for p in mods.iterdir() if p.is_dir()):
            d = m / "frontend" / "help" / "de"
            if d.is_dir():
                sources.append((d, m.name, d / "bilder"))
    stems: set[str] = set()
    for d, owner, bilder in sources:
        for md in sorted(d.glob("*.md")):
            stems.add(md.stem)
            found += parse_article(md, f"{owner}:{md.stem}", bilder)
    seen: dict[tuple[Path, str], Instruction] = {}
    for i in found:
        key = (i.bilder, i.name)
        if key in seen:
            raise ShotError(f"{i.artikel.name}, Zeile {i.zeile}: Bildname „{i.name}“ steht mehrfach "
                            f"({seen[key].artikel.name} Zeile {seen[key].zeile}) → Schritt: name={i.name}")
        seen[key] = i
    if nur:
        unknown = [n for n in nur if n not in stems]
        if unknown:
            raise ShotError(f"--nur: kein Artikel namens {', '.join(unknown)}")
        found = [i for i in found if i.artikel.stem in nur]
    return found


def target(ins: Instruction) -> Path:
    return ins.bilder / f"{ins.name}.webp"


# ── F2/F3: Zugang und neutraler Hostname ──────────────────────────────────────────────────────────────────────────────

def _ssl_context(url: str) -> ssl.SSLContext | None:
    """Der Handbuch-Container hat ein selbstsigniertes Zertifikat (wie der Browser mit ignore_https_errors).

    Nur für https zu einer privaten IP wird die Prüfung abgeschaltet – gegen öffentliche Adressen bleibt sie an.
    """
    p = urlparse(url)
    if p.scheme != "https" or not p.hostname:
        return None
    try:
        ip = ipaddress.ip_address(p.hostname)
    except ValueError:
        return None
    lan = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")]
    if not any(ip in n for n in lan):               # nur Heimnetz/Loopback (RFC 1918), keine Doku- oder Sondernetze
        return None
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _http(method: str, url: str, body: Any = None, token: str | None = None, timeout: int = 30) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context(url)) as r:  # noqa: S310
            raw, status = r.read(), r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(), e.code
    except urllib.error.URLError as e:
        raise ShotError(f"Instanz nicht erreichbar (HH_HANDBUCH_URL prüfen): {e.reason}") from None
    try:
        return status, (json.loads(raw) if raw else None)
    except json.JSONDecodeError:
        return status, {"detail": {"code": "no_json"}}


def _code(body: Any) -> str:
    d = body.get("detail") if isinstance(body, dict) else None
    return str(d.get("code") if isinstance(d, dict) else d or "unbekannt")


def login(url: str, user: str, pw: str, post: Callable[[str, Any], tuple[int, Any]] | None = None) -> dict:
    post = post or (lambda u, b: _http("POST", u, b))
    status, body = post(url.rstrip("/") + "/api/auth/login", {"username": user, "password": pw})
    if status != 200 or not isinstance(body, dict) or "access_token" not in body:
        raise ShotError(f"Anmeldung als {user} fehlgeschlagen: HTTP {status}, Code {_code(body)}")
    return {"token": body["access_token"], "username": body["username"], "role": body["role"]}


def list_users(url: str, token: str, get: Callable[[str, str], tuple[int, Any]] | None = None) -> list[dict]:
    get = get or (lambda u, t: _http("GET", u, None, t))
    status, body = get(url.rstrip("/") + "/api/users", token)
    if status != 200 or not isinstance(body, list):
        raise ShotError(f"Nutzerliste nicht lesbar: HTTP {status}, Code {_code(body)} (der Aufnahme-Nutzer muss Admin sein)")
    return body


def neutral_target(url: str, resolver: Callable[[str], str] | None = None) -> tuple[str, str]:
    """→ (neutrale Basis-URL, Chromium-Regel). Die Seiten laufen über hydrahive.local, nie über die echte Adresse."""
    p = urlparse((url or "").strip())
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ShotError("HH_HANDBUCH_URL muss mit http:// oder https:// beginnen und einen Host enthalten")
    host = p.hostname
    if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
        try:
            host = (resolver or socket.gethostbyname)(host)
        except OSError:
            raise ShotError("Host aus HH_HANDBUCH_URL lässt sich nicht auflösen") from None
    port = f":{p.port}" if p.port else ""
    return f"{p.scheme}://{NEUTRAL_HOST}{port}", f"MAP {NEUTRAL_HOST} {host}"


def auth_script(token: str, username: str, role: str) -> str:
    """Init-Skript: Anmeldung im zustand-Format (features/auth/useAuthStore.ts), als JSON-Literale eingebettet."""
    state = {"state": {"token": token, "username": username, "role": role}, "version": 0}
    return f"sessionStorage.setItem({json.dumps('hh-auth')}, {json.dumps(json.dumps(state))})"


# ── F4: Datenschutz ───────────────────────────────────────────────────────────────────────────────────────────────────

def _forbidden() -> list[tuple[str, str]]:
    """Muster des Wiki-Baus (importiert statt kopiert) plus 192.168."""
    spec = importlib.util.spec_from_file_location("wiki_build_fuer_shots", REPO / "scripts" / "wiki" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(REPO / "scripts" / "wiki"))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(REPO / "scripts" / "wiki"))
    return [*mod.FORBIDDEN, (r"192\.168\.", "192.168.")]


def check_privacy(text: str) -> list[str]:
    """Treffer als „Zeile N: <Art>“ – der Treffer selbst steht nie in der Meldung."""
    hits = []
    for pat, label in _forbidden():
        for m in re.finditer(pat, text):
            hits.append(f"Zeile {text[:m.start()].count(chr(10)) + 1}: {label}")
    return sorted(set(hits))


def foreign_users(users: list[dict], daten: dict) -> list[str]:
    allowed = {"admin", *(u["username"] for u in daten["nutzer"])}
    return sorted({u["username"] for u in users} - allowed)


# ── F5: Bild ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def encode_webp(png: bytes, dest: Path) -> int:
    """PNG → WebP (Pillow). Qualität sinkt, bis das Bild unter WARN_BYTES liegt; über MAX_BYTES wird abgelehnt."""
    from PIL import Image

    if dest.parent.is_symlink():
        raise ShotError(f"{dest.parent.name}/ ist eine Verknüpfung – es wird nicht hineingeschrieben")
    if dest.is_symlink():
        raise ShotError(f"{dest.name} ist eine Verknüpfung – wird nicht überschrieben")
    img = Image.open(io.BytesIO(png)).convert("RGB")
    data = b""
    for q in (85, 75, 65, 55, 45, 35):
        buf = io.BytesIO()
        img.save(buf, "WEBP", quality=q, method=6)
        data = buf.getvalue()
        if len(data) < WARN_BYTES:
            break
    if len(data) > MAX_BYTES:
        raise ShotError(f"{dest.name}: {len(data) // 1024} KB sind zu groß (höchstens {MAX_BYTES // 1024} KB) – "
                        "Seite ruhiger wählen oder breite verkleinern")
    if len(data) >= WARN_BYTES:
        print(f"Hinweis: {dest.name} hat {len(data) // 1024} KB (Ziel unter {WARN_BYTES // 1024} KB)", file=sys.stderr)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    return len(data)


def execute(instructions: list[Instruction], shooter) -> list[Path]:
    """Je Anweisung: aufnehmen, Seitentext prüfen, erst dann das Bild schreiben."""
    written = []
    for ins in instructions:
        where = f"{ins.artikel.name}, Zeile {ins.zeile}"
        try:
            text, png = shooter.shoot(ins)
        except StepError as e:
            raise ShotError(f"{where}: Schritt {fmt_step(e.step)} – {e.reason}") from None
        except ShotError:
            raise
        except Exception as e:  # noqa: BLE001 – Browserfehler: nur Art und erste Zeile, IPs maskiert
            msg = re.sub(r"\d{1,3}(\.\d{1,3}){3}", "<ip>", str(e).splitlines()[0] if str(e) else "")[:200]
            raise ShotError(f"{where}: Aufnahme fehlgeschlagen ({type(e).__name__}: {msg})") from None
        hits = check_privacy(text)
        if hits:
            raise ShotError(f"{where}: Datenschutz-Treffer im Seitentext ({'; '.join(hits)}) – kein Bild geschrieben")
        written.append(target(ins))
        encode_webp(png, target(ins))
        print(f"  ok  {ins.label}  {ins.pfad}  → {ins.name}.webp")
    return written


# ── Playwright (dünn, erst beim echten Lauf geladen) ──────────────────────────────────────────────────────────────────

class _PlaywrightShooter:
    def __init__(self, base: str, rule: str, auth: dict):
        from playwright.sync_api import sync_playwright

        self.base = base
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(args=[f"--host-resolver-rules={rule}"])
        self._ctx = self._browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, locale="de-DE",
                                              ignore_https_errors=True)
        self._ctx.add_init_script(auth_script(auth["token"], auth["username"], auth["role"]))

    def shoot(self, ins: Instruction) -> tuple[str, bytes]:
        page = self._ctx.new_page()
        try:
            breite = next((s[1] for s in ins.schritte if s[0] == "breite"), WIDTH)
            page.set_viewport_size({"width": breite, "height": HEIGHT})
            page.goto(self.base + ins.pfad, wait_until="domcontentloaded")
            page.wait_for_timeout(SETTLE_MS)
            for step in ins.schritte:
                if step[0] == "klick":
                    self._klick(page, step, exact=True)
                elif step[0] == "klick-enthaelt":
                    self._klick(page, step, exact=False)
                elif step[0] == "warte":
                    page.wait_for_timeout(step[1])
            return page.inner_text("body"), page.screenshot(type="png")
        finally:
            page.close()

    @staticmethod
    def _klick(page, step: tuple, exact: bool = True) -> None:
        for el in page.locator("button, [role='tab'], [role='button']").all():
            # Leerraum zusammenfassen: Reiter wie „Projekte (1)“ rendern Name und Zähler mit Zeilenumbruch.
            text = " ".join(el.inner_text().split()) if el.is_visible() else None
            if text is not None and (text == step[1] if exact else step[1] in text):
                el.click(timeout=5000)
                page.wait_for_timeout(600)
                return
        raise StepError(step, "kein sichtbarer Knopf oder Reiter mit genau diesem Text")

    def close(self) -> None:
        self._browser.close()
        self._pw.stop()


def _playwright_shooter(base: str, rule: str, auth: dict):
    return _PlaywrightShooter(base, rule, auth)


# ── Aufruf ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def main(argv: list[str], env: dict[str, str] | None = None, shooter_factory=None) -> int:
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description="Handbuch-Screenshots aus Anweisungen in den Hilfe-Artikeln")
    ap.add_argument("--nur", action="append", metavar="ARTIKEL", help="nur diesen Artikel (Dateiname ohne .md), mehrfach möglich")
    ap.add_argument("--trocken", action="store_true", help="nur die Anweisungen auflisten")
    ap.add_argument("--repo", type=Path, default=REPO, help="Kern-Checkout (Standard: dieses Repo)")
    ap.add_argument("--module", type=Path, default=None, help="Modul-Checkout (hydrahive2-modules), Standard: HH_HANDBUCH_MODULES")
    args = ap.parse_args(argv)
    mods = args.module or (Path(env["HH_HANDBUCH_MODULES"]) if env.get("HH_HANDBUCH_MODULES") else None)
    try:
        todo = collect(args.repo, mods, args.nur)
        if args.trocken:
            for i in todo:
                steps = "".join(f" | {fmt_step(s)}" for s in i.schritte)
                print(f"{i.artikel.name}:{i.zeile}  {i.pfad}{steps}  → {i.name}.webp")
            print(f"{len(todo)} Anweisung(en)" if todo else "keine Anweisungen gefunden")
            return 0
        missing = [k for k in ("HH_HANDBUCH_URL", "HH_HANDBUCH_SHOT_USER", "HH_HANDBUCH_SHOT_PW") if not env.get(k)]
        if missing:
            print(f"Fehlt in der Umgebung: {', '.join(missing)} (siehe Kopf von shots.py).", file=sys.stderr)
            return 1
        if not todo:
            print("keine Anweisungen gefunden")
            return 0
        url = env["HH_HANDBUCH_URL"].strip()
        base, rule = neutral_target(url)
        auth = login(url, env["HH_HANDBUCH_SHOT_USER"], env["HH_HANDBUCH_SHOT_PW"])
        fremd = foreign_users(list_users(url, auth["token"]), json.loads(DATEN.read_text(encoding="utf-8")))
        if fremd:
            raise ShotError(f"Abbruch: Die Instanz hat fremde Nutzer ({len(fremd)}: {', '.join(fremd)}). Screenshots nur von "
                            "der frisch zurückgesetzten Handbuch-Instanz. Es wurde kein Bild geschrieben.")
        shooter = (shooter_factory or _playwright_shooter)(base, rule, auth)
        try:
            written = execute(todo, shooter)
        finally:
            if hasattr(shooter, "close"):
                shooter.close()
    except ShotError as e:
        print(str(e), file=sys.stderr)
        return 2
    print(f"{len(written)} Bild(er) geschrieben")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
