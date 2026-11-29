# Umsetzungsplan: Browser-Erweiterung E1 – Kopplung, Server-Liste, Status

**Ziel:** Danach kann Till in Chrome eine Erweiterung laden, darin eigene HydraHive-Server eintragen, jeden mit einem Einmal-Code aus dem Cockpit koppeln, den Status (erreichbar, Version, Kopplung gültig) sehen und den Server mit einem Klick öffnen. Im Cockpit sieht und entfernt er gekoppelte Browser.
**Ansatz:** Kern bekommt einen eigenen Schlüsseltyp `hhb_` (nicht `hhk_`) mit Kopplungs-Code nach dem Muster von `compute/enrollment.py`. Der Schlüssel gilt nur für Routen mit der Abhängigkeit `require_browser_key`; überall sonst bleibt er ein ungültiges Token (401). Die Erweiterung ist Manifest V3, schlichtes JavaScript ohne Build-Schritt, Server-Liste in `chrome.storage.local` (nicht `sync`, damit Schlüssel nie zu Google wandern).
**Technik:** Python 3.12+/FastAPI/SQLite im Kern (`core/`), React/TypeScript im Cockpit (`frontend/`), JavaScript (ES-Module) und `node --test` in der Erweiterung.
**Spec:** `hydrahive2-modules/ziele/browser-erweiterung.md` (Etappe E1, Abnahme B1–B4, §5.1, §5.4). E2–E5 sind nicht Teil dieses Plans.

## Globale Vorgaben
- Oberfläche und Meldungen Deutsch, Cockpit-Texte zusätzlich Englisch (de/en); Fehler als `coded(status, "code")` mit Eintrag in `frontend/src/i18n/locales/{de,en}/errors.json`.
- Browser-Schlüssel hat **nie** ein Passwort und **nie** eine Rolle; er wird von `require_principal`, `require_auth`, `require_admin*`, `require_session_principal` und `vault/gate.py` abgewiesen (Spec §5.4).
- Kopplungs-Code: einmalig, TTL Standard 600 s, erlaubt 30–3600 s (wie `enrollment.MIN_TTL_SECONDS/MAX_TTL_SECONDS`); Code und Schlüssel werden nur als HMAC-Digest gespeichert, nie im Klartext.
- Schlüsselformat: `hhb_<16 Hex>_<43 Zeichen url-safe>`; Nachschlagen über die 16-Hex-Kennung, Vergleich mit `hmac.compare_digest`.
- Neue Migration ohne eigenes `BEGIN`/`COMMIT`; Nummer = nächste freie nach `core/src/hydrahive/db/migrations/` (Stand 29.11.2026: 070, also `071_…`; vor dem Anlegen prüfen).
- Server-Adresse in der Erweiterung: nur `https://`, außer Rechnername `localhost`, Adressen 127/8, 10/8, 172.16/12, 192.168/16, 100.64/10 (Tailscale) und `*.ts.net`, `*.local` – dort `http://` mit Warnhinweis (Spec §5.2 Verbindung).
- Keine Passwörter und kein Vollzugriffs-Schlüssel in der Erweiterung. Der Schlüssel liegt im Klartext in `chrome.storage.local` (bewusst, Chrome gibt keinen besseren Ort; im Hilfe-Text benennen).
- Lokal nur gezielte Tests; „grün“ = CI des PR komplett grün. Jeder Fix-Test mit Gegenprobe.

## Review-Fokus
1. Derselbe Kopplungs-Code wird zweimal gleichzeitig eingelöst → genau einer bekommt einen Schlüssel, der andere 401 (Test in Aufgabe 1).
2. Nutzer wird gelöscht oder umbenannt, nachdem gekoppelt wurde → Schlüssel liefert 401 (Aufgabe 2).
3. Adresse mit Pfad, Port, Großschreibung, Leerzeichen oder doppelt eingetragen → wird auf `origin` normalisiert, Duplikat abgewiesen (Aufgabe 5).
4. Server ist ein älterer Kern ohne `/api/browser` (404) oder nicht erreichbar → Status „Server zu alt“ bzw. „nicht erreichbar“, nicht „Kopplung widerrufen“ (Aufgabe 6).
5. Kopplungs-Code mit Leerzeichen oder Zeilenumbruch vom Einfügen; Dauerbeschuss von `/api/browser/pair` → Code wird getrimmt; Rate-Limit je IP (Aufgabe 3 und 6).

## Dateistruktur
- Neu `core/src/hydrahive/db/migrations/071_browser_pairing.sql` – Tabellen `browser_pairing_codes` und `browser_keys` (beide in Aufgabe 1 angelegt).
- Neu `core/src/hydrahive/browser/__init__.py`, `pairing.py` (Codes), `keys.py` (Schlüssel prüfen/listen/entziehen), `auth.py` (`require_browser_key`).
- Neu `core/src/hydrahive/api/routes/browser.py` – Router `/api/browser`.
- Ändern `core/src/hydrahive/api/main.py` (Router einhängen), `api/middleware/_resolve.py` (`hhb_` ausdrücklich abweisen), `api/auth_guard.py` (`CORE_AUTH_CALLS` + `require_browser_key`), `api/open_routes.py` (Eintrag `POST /api/browser/pair`).
- Neu `core/tests/test_browser_pairing.py`, `test_browser_keys.py`, `test_browser_routes.py`.
- Neu `frontend/src/features/browser/` (`api.ts`, `BrowserPairingSection.tsx`, Test), Ändern `frontend/src/features/profile/ProfilePage.tsx`, `locales/{de,en}/profile.json`, `errors.json`, Hilfe `frontend/src/i18n/help/{de,en}/users.md`.
- Neu `browser-extension/` (Manifest, `src/servers.js`, `src/address.js`, `src/api.js`, `src/storage.js`, `popup.*`, `options.*`, `tests/*.test.mjs`, `README.md`), Ändern `.github/workflows/pytest.yml` (neuer Job für `node --test`).

## Aufgabe 1: Kopplungs-Codes

**Dateien:** Neu `071_browser_pairing.sql` (legt beide Tabellen an, auch `browser_keys` für Aufgabe 2), `browser/pairing.py`; Test `core/tests/test_browser_pairing.py`.
**Schnittstellen:**
- Nutzt: `hydrahive.db.connection.db(immediate=True)`, `hydrahive.db._utils.uuid7/now_iso`, `settings.secret_key`, Muster `compute/enrollment.py` (`token_digest`, `lookup_token`, `mark_consumed`).
- Liefert: `create_code(*, user_id: str, ttl_seconds: int = 600) -> CreatedCode` (`code_id: str, code: str, expires_at: str`; `ValueError` außerhalb 30–3600 s); `redeem_code(code: str, *, device_name: str) -> RedeemedCode` (`user_id: str, device_name: str`; wirft `PairingError` mit `code == "pairing_code_invalid"` bei unbekannt, abgelaufen, verbraucht, zu kurz/lang, nicht ASCII; Code wird vorher mit `.strip()` bereinigt; `device_name` 1–64 druckbare Zeichen, sonst `ValueError`). `redeem_code` markiert den Code im selben `BEGIN IMMEDIATE` als verbraucht. Tabellenspalten: `browser_pairing_codes(code_id PK, code_hmac UNIQUE, user_id, expires_at, consumed_at, created_at)`; HMAC-Kontext `b"hydrahive-browser-pairing-v1\0"`. Abgelaufene Codes werden beim Anlegen nach 7 Tagen gelöscht (wie `TOKEN_RETENTION_DAYS`).

- [ ] **Schritt 1: Tests schreiben**: `test_code_einmal_einloesbar` (zweites `redeem_code` → `PairingError`), `test_abgelaufen_abgelehnt` (ttl 30, Zeit per `monkeypatch` von `pairing.now_iso`/Uhr vorstellen), `test_ttl_grenzen` (29 und 3601 → `ValueError`), `test_code_nicht_im_klartext` (Spalte enthält nicht `code`), `test_leerzeichen_und_zeilenumbruch_getrimmt`, `test_zwei_gleichzeitig_nur_einer` (zwei Threads, genau ein Erfolg). Aufräumen nur mit `tests._own_rows.only_own_rows("browser_pairing_codes")`.
- [ ] **Schritt 2: rot** – `cd core && PYTHONPATH=src pytest tests/test_browser_pairing.py -q` → FAIL (Modul fehlt).
- [ ] **Schritt 3: Migration und `pairing.py` umsetzen** wie in den Schnittstellen.
- [ ] **Schritt 4: grün** – gleicher Befehl → PASS.
- [ ] **Schritt 5: Commit und Push** `feat(browser): Kopplungs-Codes für die Browser-Erweiterung (E1)`.

## Aufgabe 2: Browser-Schlüssel und Prüfung

**Dateien:** Neu `browser/keys.py`, `browser/auth.py`; Ändern `api/middleware/_resolve.py`, `api/auth_guard.py`; Test `core/tests/test_browser_keys.py`.
**Schnittstellen:**
- Nutzt: `pairing.redeem_code` (Aufgabe 1), `api.middleware.users.get_by_id(user_id) -> dict | None`, `api.middleware.errors.coded`.
- Liefert: `keys.issue_key(*, user_id: str, device_name: str) -> IssuedKey` (`key_id: str` 16 Hex, `key: str` Klartext nur hier, `device_name`); `keys.verify_key(plain: str) -> BrowserIdentity | None` (`user_id, username, key_id, device_name`; `None` bei falsch, widerrufen, Nutzer fehlt oder anderer Name als beim Koppeln; aktualisiert `last_seen_at` höchstens alle 60 s); `keys.list_keys(user_id: str) -> list[dict]` (`key_id, device_name, created_at, last_seen_at`, nie Digest); `keys.revoke_key(*, user_id: str, key_id: str) -> bool` (nur eigene; `False` wenn nicht eigen/unbekannt); `auth.require_browser_key(creds) -> BrowserIdentity` (FastAPI-Abhängigkeit, 401 `invalid_token` bei jedem Fehler); `auth.BROWSER_KEY_PREFIX = "hhb_"`. Tabelle `browser_keys` (Migration aus Aufgabe 1: `key_id PK, user_id, username, device_name, key_hmac, created_at, last_seen_at, revoked_at`); HMAC-Kontext `b"hydrahive-browser-key-v1\0"`.
- `_resolve.resolve_credential` weist Token mit Präfix `hhb_` vor jeder Weiterverarbeitung mit `invalid_token` (401) ab. `auth_guard.CORE_AUTH_CALLS` enthält zusätzlich `require_browser_key`.

- [ ] **Schritt 1: Tests schreiben**: `test_roundtrip_issue_verify`, `test_widerrufen_401`, `test_falscher_oder_veraenderter_key_none`, `test_nutzer_geloescht_dann_none`, `test_nutzer_umbenannt_dann_none`, `test_revoke_nur_eigene` (anderer Nutzer → `False`, Key bleibt gültig), `test_hhb_an_normalen_routen_401` (parametrisiert: `GET /api/auth/me`, `GET /api/access/me`, `GET /api/users`, `PATCH /api/users/me/password`, `POST /api/auth/apikeys` – jeweils 401 bzw. 403 mit `hhb_`-Bearer), `test_hhb_an_vault_route_nie_ohne_pin` (eine Route mit `require_vault_unlocked`, erwartet 401, nicht 200), `test_nur_browser_routen_nutzen_require_browser_key` (alle App-Routen mit dem Aufruf in der Abhängigkeitskette liegen in der festen Menge aus Aufgabe 3).
- [ ] **Schritt 2: rot** – `PYTHONPATH=src pytest tests/test_browser_keys.py -q` → FAIL.
- [ ] **Schritt 3: `keys.py`, `auth.py` und die zwei Änderungen umsetzen.**
- [ ] **Schritt 4: grün**; zusätzlich `pytest tests/test_auth_guard.py tests/test_api_keys_verify.py -q` bleibt grün.
- [ ] **Schritt 5: Commit und Push** `feat(browser): Browser-Schlüssel hhb_ mit eigener Prüfung (E1)`.

## Aufgabe 3: Routen und Wächter-Ausnahme

**Dateien:** Neu `api/routes/browser.py`; Ändern `api/main.py` (Router einhängen), `api/open_routes.py`, `frontend/src/i18n/locales/{de,en}/errors.json`; Test `core/tests/test_browser_routes.py`, Ergänzung `core/tests/test_auth_guard_exceptions.py` (Ausnahme-Fall für `POST /api/browser/pair`, wie bei den vorhandenen Einträgen).
**Schnittstellen:**
- Nutzt: `pairing.create_code/redeem_code`, `keys.issue_key/list_keys/revoke_key`, `auth.require_browser_key`, `require_session_principal` (nur Login-Sitzung, nie API-Key), `inbound_ratelimit.check_rate`, `client_ip.client_ip`.
- Liefert (alle unter `/api/browser`):
  - `POST /pairing-codes` (Login-Sitzung) Body `{ttl_seconds?: int}` → 201 `{code, expires_at}`.
  - `POST /pair` (offen, mit Ausnahme-Begründung) Body `{code: str, device_name: str}` → 200 `{key, key_id, username}`; jeder Fehler 401 `pairing_code_invalid`; Rate-Limit `check_rate(f"browser-pair:{ip}", limit=10, window=60)` → 429 `too_many_pairing_attempts`.
  - `GET /keys` (Login-Sitzung) → Liste eigener Browser. `DELETE /keys/{key_id}` (Login-Sitzung) → 204; fremd/unbekannt 404 `browser_key_not_found`.
  - `GET /status` (`require_browser_key`) → `{ok: true, username, device_name, version, commit}` (Version und Commit wie `GET /api/health`).
  - Feste Menge der Browser-Schlüssel-Routen: `{("GET","/api/browser/status")}`.

- [ ] **Schritt 1: Tests schreiben**: `test_pairing_ablauf_ende_zu_ende` (Code erzeugen → pair → `GET /status` 200 mit dem Schlüssel), `test_pair_falscher_code_401_gleiche_antwort` (unbekannt, abgelaufen, verbraucht liefern gleichen Body), `test_pair_ratelimit_429` (11. Versuch), `test_widerruf_dann_status_401` (B3), `test_widerruf_fremder_key_404`, `test_code_erzeugen_nicht_mit_api_key_und_nicht_mit_hhb` (403 bzw. 401), `test_liste_zeigt_nur_eigene_ohne_digest`, `test_status_mit_jwt_401` (nur `hhb_` gilt dort).
- [ ] **Schritt 2: rot** → FAIL (Routen fehlen; `test_auth_guard.py` meldet die offene Route erst nach Schritt 3).
- [ ] **Schritt 3: Router umsetzen, in `main.py` einhängen, `OpenRoute("POST", "/api/browser/pair", "<Begründung: prüft selbst den Einmal-Code, Rate-Limit je IP, einheitlicher Fehler>")` eintragen, Fehlercodes in `errors.json` de/en ergänzen.**
- [ ] **Schritt 4: grün**; `pytest tests/test_auth_guard.py tests/test_auth_guard_exceptions.py tests/test_browser_*.py -q` (gezielt, `-n 4`).
- [ ] **Schritt 5: Commit und Push** `feat(browser): API /api/browser (Koppeln, Liste, Entfernen, Status) (E1)`.

## Aufgabe 4: Cockpit – „Browser koppeln“ im Profil

**Dateien:** Neu `frontend/src/features/browser/api.ts`, `BrowserPairingSection.tsx`, `BrowserPairingSection.test.tsx`; Ändern `frontend/src/features/profile/ProfilePage.tsx` (Abschnitt unter `<ApiKeysSection own />`), `frontend/src/i18n/locales/{de,en}/profile.json` (Block `browser`), Hilfe `frontend/src/i18n/help/{de,en}/users.md` (neuer Abschnitt „Browser-Erweiterung koppeln“, Aufbau nach `ziele/hilfe-aktuell.md` §2, keine IPs/Rechnernamen).
**Schnittstellen:**
- Nutzt: `/api/browser/pairing-codes`, `/api/browser/keys` (Aufgabe 3); UI-Bausteine aus `@/features/cockpit/admin/ui` wie `ApiKeysSection.tsx` (`AdminPanel`, `AdminAction`, `AdminCodeBlock`, `AdminConfirmDialog`, `AdminFeedback`).
- Liefert: `browserApi.createCode(ttlSeconds?: number): Promise<{code: string; expires_at: string}>`, `browserApi.listKeys(): Promise<BrowserKey[]>`, `browserApi.removeKey(keyId: string): Promise<void>`; `BrowserKey = {key_id: string; device_name: string; created_at: string; last_seen_at: string | null}`; Komponente `BrowserPairingSection()` ohne Props.

- [ ] **Schritt 1: Tests** (vitest, Muster `ApiKeysSection.test.tsx`): `zeigt Titel und Hinweis`, `zeigt gekoppelte Browser mit Name und „zuletzt gesehen“` (Mock `listKeys`), `Entfernen fragt vorher nach` (`AdminConfirmDialog` im Markup), `Code wird nur einmal gezeigt und mit Ablaufzeit` (nach `createCode` steht der Code im Markup, nach Schließen nicht mehr), `Leerliste zeigt Hinweis`.
- [ ] **Schritt 2: rot** – `cd frontend && node node_modules/vitest/vitest.mjs run src/features/browser` → FAIL.
- [ ] **Schritt 3: Komponente, API, de/en-Texte und Hilfe-Abschnitt umsetzen; in `ProfilePage.tsx` einhängen.** Hilfe-Text sagt wörtlich: Der Schlüssel liegt im Browser, Entfernen im Profil sperrt ihn sofort.
- [ ] **Schritt 4: grün; Frontend-Prüfung vollständig:** node_modules-Symlink, `node scripts/gen-emotes.mjs`, `node scripts/gen-modules.mjs`, `tsc -b --noEmit`, eslint, vitest (nur gezielt), `vite build` (Memory `hh.frontend_lokal_pruefen`; macht der Buddy, nicht der Agent).
- [ ] **Schritt 5: Commit und Push** `feat(browser): Browser koppeln im Profil (E1)`.

## Aufgabe 5: Erweiterung – Gerüst, Adressen, Server-Liste

**Dateien:** Neu `browser-extension/manifest.json`, `src/address.js`, `src/servers.js`, `src/storage.js`, `tests/address.test.mjs`, `tests/servers.test.mjs`, `README.md`.
**Schnittstellen:**
- Nutzt: nichts aus dem Kern.
- Liefert: `address.normalize(input: string): {ok: true, origin: string, insecure: boolean} | {ok: false, reason: "empty"|"invalid"|"scheme"|"plain_http_public"}` (trimmt, kleinschreibt, schneidet Pfad/Query/Fragment ab, ergänzt `https://` bei fehlendem Schema; `insecure` = `http` zu erlaubter privater Adresse nach den Globalen Vorgaben; bei `http` zu öffentlicher Adresse `plain_http_public`); `servers.createStore(storage: {get, set})` mit `list(): Promise<Server[]>`, `add({name, description, address}): Promise<Server>` (Fehler `duplicate` bei gleichem `origin`, `invalid` bei `normalize`-Fehler; `Server = {id: string, name: string, description: string, origin: string, insecure: boolean, key: string | null, keyId: string | null, order: number}`), `update(id, patch)`, `remove(id)`, `move(id, direction: "up"|"down")`, `setKey(id, {key, keyId} | null)`. `storage.js` kapselt `chrome.storage.local` (Schlüssel `servers`), `createStore` bekommt für Tests einen Speicher im Arbeitsspeicher. Manifest V3: `name` „HydraHive“, `permissions: ["storage"]`, **keine** festen `host_permissions`, stattdessen `optional_host_permissions: ["https://*/*", "http://*/*"]` (Berechtigung je Server wird beim Hinzufügen angefordert), `action.default_popup: "popup.html"`, `options_ui.page: "options.html"`, `key` im Manifest für feste Erweiterungs-ID (Spec F8).

- [ ] **Schritt 1: Tests** (`node --test browser-extension/tests/`): `address`: `"  HTTPS://Beispiel.Local:8443/pfad?x=1 "` → `https://beispiel.local:8443`; `"meinserver.ts.net"` → `https://meinserver.ts.net`; `"http://192.168.1.4:8000"` → ok, `insecure: true`; `"http://beispiel.de"` → `plain_http_public`; `"ftp://x"` → `scheme`; `""` → `empty`; `"http://100.64.0.1"` und `"http://172.20.1.1"` ok, `"http://172.32.1.1"` → `plain_http_public`. `servers`: Duplikat (`https://A.de` und `https://a.de/x`) → `duplicate`; Reihenfolge `move` stabil; `remove` löscht auch `key`; Liste überlebt neues `createStore` auf demselben Speicher (B1, Neustart).
- [ ] **Schritt 2: rot** → FAIL (Module fehlen).
- [ ] **Schritt 3: `address.js`, `servers.js`, `storage.js`, `manifest.json` umsetzen.**
- [ ] **Schritt 4: grün** – `node --test browser-extension/tests/` → alle PASS.
- [ ] **Schritt 5: Commit und Push** `feat(browser-extension): Gerüst, Adress-Prüfung, Server-Liste (E1)`.

## Aufgabe 6: Erweiterung – Koppeln, Status, Oberfläche

**Dateien:** Neu `browser-extension/src/api.js`, `src/status.js`, `popup.html/.js`, `options.html/.js`, `styles.css`, `tests/api.test.mjs`, `tests/status.test.mjs`.
**Schnittstellen:**
- Nutzt: `servers.createStore` (Aufgabe 5), Kern-Routen `POST /api/browser/pair`, `GET /api/browser/status`, `GET /api/health`.
- Liefert: `api.pair(origin: string, code: string, deviceName: string, fetchImpl = fetch): Promise<{key, keyId, username}>` (Code getrimmt; 401 → Fehler `code_invalid`; 429 → `rate_limited`; 404 → `server_too_old`; Netzfehler → `unreachable`); `status.check(server: Server, fetchImpl = fetch): Promise<{state: "online"|"unreachable"|"too_old"|"unpaired"|"revoked", version?: string, username?: string}>` — ohne Schlüssel `online` nur über `/api/health` (Version), `unpaired`; mit Schlüssel `GET /api/browser/status`: 200 `online`, 401 `revoked`, 404 `too_old`, Netzfehler/Zeitüberschreitung (5 s) `unreachable`. Wichtig: nur 401 heißt „widerrufen“, nie Netzfehler (Review-Fokus 4). Popup: Liste mit Name, Beschreibung, Status-Punkt, Version, Knopf „Öffnen“ (`chrome.tabs.create({url: origin})`); Optionen: hinzufügen (fordert `chrome.permissions.request({origins: [origin + "/*"]})`), bearbeiten, sortieren, entfernen (entzieht die Berechtigung), „Koppeln“ (Code einfügen), „Kopplung lösen“ (lokal; Hinweis, dass im Cockpit entfernt werden muss). `deviceName` = vom Nutzer eingegebener Name, Vorschlag „Chrome auf <Plattform>“.

- [ ] **Schritt 1: Tests** mit simuliertem `fetchImpl`: `api.pair` Statuscodes 200/401/404/429/Netzfehler → jeweils richtiges Ergebnis; Code mit Leerzeichen/Zeilenumbruch wird vor dem Senden getrimmt; Schlüssel steht nie in einer URL (nur Header `Authorization: Bearer`). `status.check`: ohne Schlüssel → `unpaired`; 200 → `online` mit Version; 401 → `revoked`; 404 → `too_old`; Netzfehler → `unreachable` (nicht `revoked`).
- [ ] **Schritt 2: rot** → FAIL.
- [ ] **Schritt 3: `api.js`, `status.js`, Popup und Optionen umsetzen** (schlichtes HTML/JS, Farben an HydraHive angelehnt; Texte Deutsch; Schlüssel nie anzeigen oder loggen).
- [ ] **Schritt 4: grün** – `node --test browser-extension/tests/`; dazu **Handprobe durch Till** (Aufgabe 8), da Chrome-Oberfläche nicht automatisch geprüft wird.
- [ ] **Schritt 5: Commit und Push** `feat(browser-extension): Koppeln, Status, Popup und Optionen (E1)`.

## Aufgabe 7: CI für die Erweiterung und Doku

**Dateien:** Ändern `.github/workflows/pytest.yml` (neuer Job „Browser-Erweiterung (node)“ mit Node 20, `node --test browser-extension/tests/`; Job-Namen der bestehenden Pflicht-Checks nicht ändern), `browser-extension/README.md` (Laden als „entpackte Erweiterung“, Koppeln in drei Schritten, Sicherheit: Schlüssel liegt in `chrome.storage.local`, `http` nur im privaten Netz, Updates von Hand).
**Schnittstellen:** Nutzt Aufgabe 5/6-Tests. Liefert: grüner CI-Job, der bei Test-Fehler rot wird.

- [ ] **Schritt 1:** Job eintragen. **Schritt 2:** PR öffnen, Job muss laufen und grün sein; Gegenprobe: einen Test lokal kaputt machen → Job rot (nicht pushen, nur lokal mit `node --test`). **Schritt 3: Commit und Push** `ci(browser-extension): node-Tests im CI (E1)`.

## Aufgabe 8: Prüfung und echte Probe

**Dateien:** keine neuen.
- [ ] **Schritt 1:** Reviewer: `hydrahive-reviewer` **und** `hydrahive-security-reviewer` (Auth, neue Schlüsselart, offene Route) über den ganzen Branch; „muss/sollte“ umsetzen, „kann“ als Task.
- [ ] **Schritt 2:** Abnahme B1–B4 einzeln mit Beleg abhaken (B1 `servers.test.mjs`, B2 `test_browser_pairing.py` + `test_browser_keys.py`, B3 `test_browser_routes.py::test_widerruf_dann_status_401`, B4 `status.test.mjs` + Handprobe).
- [ ] **Schritt 3: Echte Probe (nur nach Tills OK):** erst auf `hydratest`, nicht auf dem Hauptserver; Till lädt die Erweiterung, koppelt, sieht Status, öffnet Server, entfernt den Browser im Profil, Status wird „widerrufen“. Updates und Neustarts der Server macht Till.
- [ ] **Schritt 4:** CI grün (alle Pflicht-Checks), Merge nur mit `gh pr merge N --merge --delete-branch --match-head-commit <sha>`.

## Umsetzung (Vorschlag)
Aufgaben 1–3 (Kern, zusammenhängend) → ein Auftrag an den Projekt-Agenten, ggf. in zwei Aufträgen (1+2, dann 3). Aufgabe 4 (Frontend) bleibt beim Buddy bzw. eigener Auftrag, da Frontend-Prüfung der Buddy macht. Aufgaben 5–7 (Erweiterung) → ein Auftrag. Aufgabe 8 Buddy.
