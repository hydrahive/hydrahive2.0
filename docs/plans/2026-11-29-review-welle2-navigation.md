# Umsetzungsplan: Review-Welle 2 – Navigation

**Ziel:** Jeder Bereich hat genau eine Oberfläche (ein Fenster); es öffnet sich aus jedem Cockpit und unter seiner alten Adresse, gesteuert über Freigaben statt Rolle.
**Ansatz:** Das Admin-Fenster-Register wird zu einem gemeinsamen Register mit Freigabe je Fenster; ein Host im `Layout` rendert das aktive Fenster für jede Seite. Die alten Seiten werden zu Einstiegen. Danach Navigation, Hilfe, LLM, Startseite, Dashboard und Begriffe.
**Technik:** React 19, react-router 7, TypeScript, vitest; Freigaben aus `features/access` (`useMyAccess`, `navAccess.ts`).
**Spec:** `docs/specs/review-welle2-navigation.md`, Entscheidungen E1–E10 = jeweils Empfehlung.

## Globale Vorgaben
- Oberfläche Deutsch + Englisch: jeder neue sichtbare Text in `i18n/locales/{de,en}`; keine neuen hart kodierten Strings.
- Module importieren `@/features/cockpit/admin/ui/AdminDialog` und `AdminConfirmDialog` (je 8–10×): diese zwei Dateien bleiben am Ort. Sonst nutzt kein Modul `cockpit/admin/*`.
- Start-Bundle-Budget (CI, 206,5 kB gzip) darf nicht reißen: Fenster werden per `lazy()` geladen, nicht statisch im Host.
- Backend wird nicht geändert, außer wo genannt. Die Rechte im Backend bleiben die Wahrheit; das Frontend blendet nur aus.
- Jede Etappe = ein PR, früh committen/pushen, Draft-PR nach dem ersten Commit.

## Review-Fokus
1. Nutzer OHNE Freigabe ruft `/vms` direkt auf → Hinweis „keine Freigabe“ (kein leeres Fenster, keine 403-Fehlerflut, keine Weiterleitungsschleife).
2. Alte Lesezeichen mit `?tab=` (z. B. `/llm?tab=catalog`, `/modules?tab=verfuegbar`) landen im richtigen Reiter.
3. Fenster offen + Browser-Zurück → Fenster zu, Cockpit bleibt (kein Rücksprung auf die alte Seite, kein Doppel-Eintrag in der History).
4. Mobil (390 px): Fenster bedienbar, Schließen erreichbar.
5. Nicht-Admin auf `/llm` (heute 403-Seite) → Hinweis statt Fehlerseite.

---

## Etappe W2a – Gemeinsames Fenster-Register + Host im Layout (Abnahme N1, N2)

**Dateien:**
- Neu: `frontend/src/features/overlays/registry.ts` – `OverlayId` (die 19 heutigen IDs), `OVERLAYS: Record<OverlayId, OverlayDef>`
- Neu: `frontend/src/features/overlays/OverlayHost.tsx` – rendert das per `?section=` gewählte Fenster (lazy) oder den Hinweis „keine Freigabe“
- Neu: `frontend/src/features/overlays/useOverlay.ts` – `useOverlay(): { overlay: OverlayId | null; open(id, params?); close() }`
- Neu: `frontend/src/features/overlays/OverlayEntry.tsx` – `<OverlayEntry id="vms" />` für alte Adressen
- Ändern: `frontend/src/shared/Layout.tsx` – `<OverlayHost />` einmal einhängen
- Ändern: `frontend/src/features/cockpit/AdminCockpitPage.tsx` – eigenes `<AdminOverlays>` raus, nutzt `useOverlay().open`
- Entfernen: `cockpit/admin/AdminOverlays.tsx`, `adminOverlayRegistry.ts`, `useAdminOverlayNavigation.ts`, `AdminRedirect.tsx` (oder als dünne Re-Exports, falls Tests sie importieren – dann im selben PR die Tests umstellen)
- Test: `frontend/src/features/overlays/registry.test.ts`, `OverlayHost.test.tsx`, `OverlayEntry.test.tsx`

**Schnittstellen:**
- Liefert: `type OverlayDef = { load: () => Promise<{ default: ComponentType<{ onClose: () => void }> }>; access: "admin" | "everyone" | { capability: string }; legacyPaths: string[] }`
- Liefert: `function overlayAllowed(def: OverlayDef, access: MyAccess | null): boolean` (admin → alles; `"everyone"` → jeder Eingeloggte; `{capability}` → `access.capabilities[cap]`, Admin immer)
- Liefert: `useOverlay()` wie oben; `open` setzt `section` (+ übrige Params wie `tab`, `container`) per `setSearchParams(…, { replace: false })`, `close` entfernt `section` und die fensterbezogenen Params (heutiges `overlayParams.ts` übernehmen).
- Nutzt: `useMyAccess()` aus `features/access/useMyAccess.ts`.

**Zugriff je Fenster (aus Spec §3):** users, modules, plugins, extensions, system-settings, nodes, jobs, scheduled-tasks, access, archive, agent-rights, llm = `"admin"` · vms = `{capability:"core.vms"}` · containers = `{capability:"core.containers"}` · federation = `{capability:"core.federation"}` · system = `"everyone"` (heute: Nicht-Admins lesen) · mcp = `"everyone"` (Lesemodus kommt in W2b) · credentials = `"everyone"` (Admin-Teile im Fenster per Rolle) · zahnfee = `"admin"`.

- [ ] Test: `overlayAllowed` – Admin darf alle 19; Nutzer ohne Freigaben darf genau system, mcp, credentials; Nutzer mit `core.vms` zusätzlich vms.
- [ ] Test: `OverlayHost` mit `?section=vms` als Nutzer ohne Freigabe → Text aus `errors`/`access` „keine Freigabe“, kein Fenster-Import (lazy-Loader nicht aufgerufen).
- [ ] Test: `OverlayHost` mit unbekannter `section` → rendert nichts.
- [ ] Test: `OverlayEntry id="vms"` auf `/vms?tab=isos` → navigiert (replace) nach `/dashboard?section=vms&tab=isos`; liegt eine zuletzt genutzte Cockpit-Route in `sessionStorage("hh.lastCockpit")` vor, dorthin statt `/dashboard` (E1 B).
- [ ] Umsetzen; `Layout` setzt `hh.lastCockpit` beim Betreten einer Cockpit-Route.
- [ ] `App.tsx`: Routen `/users`, `/modules`, `/system`, `/system/settings`, `/containers`, `/federation` auf `<OverlayEntry …>` umstellen (bisherige Einstiege ersetzen). `/containers/:id` bleibt Seite.
- [ ] Prüfen: tsc, vitest, build + Budget; Commit, Push, Draft-PR.

## Etappe W2b – Die 7 doppelten Bereiche auf ein Fenster (N1, N3)

**Dateien:** `cockpit/admin/{VMs,Mcp,Llm,Plugins,Extensions,Credentials,Zahnfee}Overlay.tsx`; Seiten `features/{vms/VMsPage,mcp/McpPage,llm/LlmPage,plugins/PluginsPage,extensions/ExtensionsPage,zahnfee/ZahnfeePage}.tsx`; `App.tsx`; `features/settings/registry.ts`.

- [ ] **mcp (E3):** `McpOverlay` bekommt Lesemodus: `readOnly = role !== "admin"` → keine Anlegen-/Löschen-/Verbinden-Knöpfe, `McpServerForm readOnly`. Test: als Nutzer kein „Neu“-Knopf, Formular schreibgeschützt.
- [ ] **zahnfee (E4):** `ZahnfeeOverlay` mit Reitern `auswertung` (Inhalt der heutigen `ZahnfeePage`: Briefings + „Jetzt laufen lassen“) und `einstellungen` (`ZahnfeeConfig`). `?tab=` wählt. Test: beide Reiter rendern, Standard = auswertung.
- [ ] **credentials (E2):** gemeinsame Komponente `features/credentials/CredentialsPanel.tsx` (heutiger Inhalt der Seite); `CredentialsOverlay` = Panel + Admin-Teile; Settings-Hub „Zugangsdaten“ = Panel. `/credentials` → `<OverlayEntry id="credentials">`. Test: Panel identisch in beiden; Admin-Teil nur für Admin.
- [ ] **vms, llm, plugins, extensions:** Inhalte, die nur die Seite hat, ins Fenster übernehmen (vorher je Bereich diffen; heute bekannt: keine fachliche Lücke außer Layout). Seiten löschen, Routen → `OverlayEntry`.
- [ ] **llm-Lücke:** Nicht-Admin auf `/llm` → Hinweis „keine Freigabe“ (kommt aus W2a-Host). Test.
- [ ] `/zahnfee` → `OverlayEntry id="zahnfee" tab="auswertung"`; Adminlink `/zahnfee-config` → `tab=einstellungen`.
- [ ] Je Bereich ein Commit. Abnahme N3: `git grep` zeigt keine `*Page.tsx` mehr für die 7 Bereiche außer Einstiegen ≤ 15 Zeilen.

## Etappe W2c – Navigation, Hilfe, Begriffe (N4, N5)

- [ ] **E5:** `features/settings/registry.ts`: Gruppen `skills`, `butler` entfernen; Links/Weiterleitungen `/settings/skills` → `/skills`, `/settings/butler` → `/butler`. Startseite/Topbar „Arbeiten mit Agenten“ unverändert (enthält beide schon).
- [ ] **N5:** `shared/nav-config.ts` + `features/startdesk/areas.ts`: jeder Pfad genau einmal; Einträge mit Freigabe über `pathAllowed` ausblenden (Fenster-Pfade aus `OVERLAYS[*].legacyPaths` + `access`). Test: keine doppelten Pfade über alle Bereiche (außer bewusst: `/dashboard`).
- [ ] **E6:** Seiten-eigene `HelpButton`s entfernen (26 Dateien) – die Topbar-Hilfe öffnet den passenden Drawer schon (Thema je Route prüfen/ergänzen in der Topbar-Zuordnung). Schwebenden Knopf in `HelpAssistantView` auf „Hilfe-Assistent“ (Text + `MessageCircleQuestion`-Icon) ändern. Test: Topbar-Hilfe auf /vms, /mcp öffnet passendes Thema.
- [ ] **E10:** Texte „Credentials“ → „Zugangsdaten“, „Modell-Catalog“ → „Modellkatalog“ in de-Locales + `adminCockpitLinks.ts`; je Fenster Module/Erweiterungen/Plugins einen Erklärsatz im Kopf (de/en).

## Etappe W2d – LLM-Standardmodell, Startseite, Dashboard (N4)

- [ ] **E7:** `LlmOverlay`: neuer erster Abschnitt „Standardmodell“ (vorhandene `DefaultModelsSection` nach oben, eigene Überschrift; Hinweis `chat_moved` entfällt). Admin-Cockpit: Kachel „Standardmodell“ mit aktuellem Modell, Klick öffnet `section=llm`. Test.
- [ ] **E8:** `/office` in Bereich `agenten`; `OTHER_AREA` nur rendern, wenn `paths.length > 0`. Test: ohne unbekannte Module keine Kachel „Weitere“.
- [ ] **E9:** `_StatsRow.tsx`: Kachel „Tokens heute“ entfernen (Token-Audit behält „Heute Tokens“), Locale-Key bereinigen. Test.

## Etappe W2e – Abnahme im Browser (Buddy selbst)
Sandbox wie Welle 1 (bwrap, frische DB, Admin + Nutzer ohne Freigabe + Nutzer mit `core.vms`): Review-Fokus 1–5, alle 7 alten Adressen, `?section=` aus allen 5 Cockpits, Mobil 390 px, Konsole ohne Fehler. Ergebnis als PR-Kommentar.

## Selbstprüfung
- Abdeckung: E1→W2a, E2/E3/E4→W2b, E5/E6/E10→W2c, E7/E8/E9→W2d, N1–N6 je Etappe benannt; N6 (Modul-CI) gilt als Pflicht-Check automatisch.
- Typen: `OverlayId`, `OverlayDef`, `overlayAllowed`, `useOverlay`, `OverlayEntry` durchgehend gleich benannt.
- Länge: Plan kürzer als die Änderung, keine Code-Abschrift.
