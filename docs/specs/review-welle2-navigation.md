# Spec (Entwurf): Review-Welle 2 – Navigation: eine Wahrheit pro Bereich

Stand: 29.11.2026, Buddy. Basis: hydrahive2.0 main 8467a856 (nach Welle 1). Review-Punkte #2, #9, danach #3.
Status: **FREIGEGEBEN** – Till 29.11.2026: „alles wie empfohlen“. Gilt für E1–E10 jeweils die mit „← Empfehlung“ markierte Variante (E9/E10 wie beschrieben).

## 1. Ziel (Tills Leitlinie, 29.11.)
- Ob ein Bereichsfenster (Overlay) öffnet, entscheidet die **Freigabe**, nicht die Rolle.
- **Jedes Cockpit** kann jedes erlaubte Fenster per `?section=` öffnen – nicht nur das Admin-Cockpit.
- Alte Seiten (`/vms`, `/mcp`, …) werden **dünne Einstiege**, die das Fenster öffnen – keine zweite Oberfläche.
- Overlays bleiben die eine Oberfläche.

## 2. Entscheidungen (entschieden: jeweils die Empfehlung)

**E1 – Wo öffnet ein Fenster, wenn man eine alte Adresse aufruft (z. B. `/vms`)?**
- A) Immer im Admin-Cockpit (`/admin?section=vms`), Nicht-Admins mit Freigabe dürfen das Admin-Cockpit dafür betreten (nur dieses Fenster, Kacheln ausgeblendet).
- B) Auf einer neutralen Hülle (`/vms` zeigt das Fenster über dem zuletzt genutzten Cockpit bzw. dem Dashboard), Admins wie Nutzer gleich. **← Empfehlung:** kein Sonderfall für Admins, Adresse bleibt teilbar.

**E2 – `/credentials` (Zugangsdaten jedes Nutzers, Backend nur Login):**
- A) Bleibt im Settings-Hub „Meine Einstellungen → Zugangsdaten“ als Zuhause; das Admin-Fenster „Credentials“ zeigt dieselbe Komponente plus Admin-Teile (System-Zugangsdaten). Nur ein Code, zwei Einstiege. **← Empfehlung**
- B) Nur noch Fenster, Settings-Hub verlinkt dorthin.

**E3 – `/mcp`: heute für ALLE lesbar (Server + Tools), schreiben nur Admin.** Das Fenster kennt keinen Lesemodus.
- A) Fenster bekommt Lesemodus (wie die alte Seite `readOnly={!isAdmin}`), für alle erreichbar. **← Empfehlung** (sonst verlieren Nutzer eine Funktion)
- B) MCP wird admin-only (Nutzer sehen nicht mehr, welche MCP-Server es gibt).

**E4 – `/zahnfee`: Fenster hat nur die Einstellungen; die Auswertung (Briefings, „Jetzt laufen lassen“) ist nur auf der Seite.**
- A) Fenster bekommt Reiter „Auswertung“ + „Einstellungen“, Seite wird Einstieg. **← Empfehlung**
- B) Auswertung bleibt eigene Seite unter „Arbeiten mit Agenten“, nur die Einstellungen wandern ins Fenster.

**E5 – Butler und Skills (Review #9: doppelt in Topbar „Arbeiten mit Agenten“ UND „Meine Einstellungen“):**
- A) Nur noch unter „Arbeiten mit Agenten“ (Arbeitswerkzeuge); aus „Meine Einstellungen“ raus. **← Empfehlung** (Review: „Butler-Editor ist ein Arbeitswerkzeug“)
- B) Skills bleibt in Einstellungen, nur Butler wandert.

**E6 – Hilfe dreifach (Topbar „Hilfe“, schwebender „?“-Knopf = Hilfe-Assistent, Seiten-„Hilfe“-Knöpfe in 26 Dateien):**
- A) Topbar „Hilfe“ öffnet den Drawer passend zur Seite (gibt es schon); Seiten-Knöpfe entfallen; schwebender Knopf bleibt nur als Hilfe-*Assistent* (Chat), umbenannt/anderes Icon. **← Empfehlung**
- B) Nur die Topbar, Assistent ebenfalls dorthin.

**E7 – Standardmodell (heute versteckt im LLM-Fenster, Reiter „Agenten-Templates“):**
- A) Eigener erster Bereich „Standardmodell“ oben im LLM-Fenster + Kachel auf dem Admin-Cockpit. **← Empfehlung**
- B) Nur Umbenennen des Reiters.

**E8 – Startseiten-Kachel „Weitere – Noch nicht einsortiert“ (enthält nur „Büro“):**
- A) „Büro“ in „Arbeiten mit Agenten“ einsortieren; Kachel „Weitere“ nur anzeigen, wenn wirklich ein unbekanntes Modul ohne Bereich da ist. **← Empfehlung**
- B) Büro entfernen.

**E9 – Dashboard „Tokens heute“ / „Heute Tokens“ doppelt + Admin-Zustand ähnlich:** Doppelte Kachel in der oberen Reihe streichen (Token-Audit behält sie). Kein Entscheid nötig, außer du willst anders.

**E10 – Begriffe:** Überall „Zugangsdaten“ statt „Credentials“; „Modellkatalog“ statt „Modell-Catalog“. Die fünf Erweiterungsbegriffe (Module/Extensions/Plugins/Skills/Themes) **nicht** in dieser Welle umbenennen, nur je ein Satz Erklärung im Fenster-Kopf. OK?

## 3. Befunde am Code (Grundlage)
- Fenster-Register heißt `AdminOverlayId` (19 IDs) und wird nur in `AdminCockpitPage` über `AdminOverlays` gerendert; Navigation über `useAdminOverlayNavigation` (`?section=`). → Muss zu einem **gemeinsamen Register mit Freigabe je Fenster** werden, gerendert in einem Host, den jedes Cockpit/Layout einbindet.
- Freigaben gibt es schon: `features/access/navAccess.ts` (`/vms`→core.vms, `/containers`→core.containers, `/federation`→core.federation), Backend `require_capability`.
- Schon migriert (Seite = Einstieg): users, modules, system, containers, federation (die letzten drei mit Sonderweg „Admin → Redirect, Nutzer → Fenster auf Seite“ – genau das Muster, das E1 vereinheitlicht).
- Noch doppelt (Seite + Fenster): vms (Seite 145 / Fenster 123 Z.), mcp (78/89), llm (155/139), plugins (97/104), extensions (208/125), credentials (124/98), zahnfee (109/14). Komponenten großteils geteilt.
- Rechte je Bereich (Backend): vms = Freigabe core.vms · mcp = lesen alle, schreiben admin · llm = admin (Picker-Endpunkte alle) · plugins, extensions = admin · credentials = alle (eigene) · zahnfee = admin + 2 Endpunkte alle.
- **Lücke heute:** `/llm` hat im Frontend keinen AdminGuard → Nicht-Admins landen auf einer Seite, deren API 403 liefert.

## 4. Abnahme (Entwurf, Till kann X)
- N1 Jede der 7 alten Adressen öffnet genau das passende Fenster (inkl. `?tab=`), für Admin **und** für Nutzer mit passender Freigabe; Nutzer ohne Freigabe sehen den Hinweis „keine Freigabe“ statt leerer Seite oder 403-Fehler.
- N2 Aus Projekt-, Buddy-, Media-, Vault- und Admin-Cockpit lässt sich `?section=<id>` öffnen; Schließen kehrt ins jeweilige Cockpit zurück.
- N3 Die 7 alten Seiten-Komponenten sind gelöscht bzw. nur noch Einstiege (≤ 15 Zeilen); kein Bereich hat zwei Oberflächen.
- N4 Butler/Skills, Hilfe, Standardmodell, Startseite, Dashboard und Begriffe wie in E5–E10 entschieden; Browser-Durchklick Desktop + Mobil ohne Konsolenfehler.
- N5 Sidebar/Bereichsleiste/Startseite zeigen jeden Bereich genau einmal; Einträge ohne Freigabe sind ausgeblendet.
- N6 Modul-CI grün (Module importieren `AdminDialog`, `CockpitShell` u. a. – Umbenennungen nur mit Alias).

## 5. Danach (eigene Etappe): Erststart-Assistent (Review #3)
Provider → Key → Testnachricht; Standardmodell setzen. Eigene Spec, wenn N1–N6 durch sind.

## 6. Nicht in Welle 2
Module-SDK, i18n-Lint der Cockpits, Umbenennung Module/Extensions/Plugins (Welle 4).
