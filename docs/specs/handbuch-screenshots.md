# Handbuch mit Screenshots – Testserver mit Beispieldaten

> **Status:** FREIGEGEBEN (Till, 28.11.2026: eigener Container „handbuch“, Beispieldaten aus Fantasy und Märchen,
> Bilder auch in der In-App-Hilfe).
> **Anlass:** Till, 28.11.2026: „Könnten wir Screenshots mit einbauen? Dann könnte man das komplette Handbuch mit
> Screenshots versehen, dazu den Testserver mit Dummy-Daten füllen.“ Vorher: Viele Kern-Hilfeseiten passen nicht mehr
> zur Oberfläche (Prüfung 28.11.: 20 Kern-Seiten 2–7 Monate älter als der Code).

## 1. Ziel

1. Jede Hilfe-Seite (Kern und Module) zeigt die **echte Oberfläche** mit 1–3 Screenshots – in der In-App-Hilfe, im
   Wiki und im PDF.
2. Die Bilder entstehen **automatisch** aus einem Skript gegen einen Testserver mit **erfundenen Beispieldaten** –
   wiederholbar nach jedem größeren Umbau, keine Handarbeit pro Bild.
3. Auf den Bildern stehen **keine echten Daten** (keine Namen, Adressen, Tokens, Gesundheits- oder Finanzdaten).

## 2. Was heute schon geht (geprüft 28.11.2026)

- **In-App-Hilfe:** `HelpDrawer` rendert Markdown mit `features/chat/Markdown.tsx`; Bilder werden angezeigt
  (`img`-Komponente). CSP erlaubt `img-src 'self' data: blob:` (`installer/modules/60-nginx.sh:148`).
- **Modul-Assets:** Module bündeln Bilder schon heute über Vite-Import (z. B. `ai-security/frontend/assets/leer.webp`).
- **Wiki/PDF:** Der Wiki-Bau (`scripts/wiki/build.py`) kopiert bisher **nur Markdown**, keine Bilder; das PDF rendert
  über die GitHub-Markdown-API (`pdf_html.py`), relative Bildpfade lösen dort nicht auf.
- **Testserver:** `hydratest` (Container auf dem Entwicklungsrechner) läuft, 16 GiB, Stand 25.11. (hinter `main`),
  28 Module installiert, 16 Agenten, 13 Projekte – Daten aus früheren Tests gemischt, nicht für Bilder geeignet.
- **Werkzeug:** Playwright mit Chromium ist lokal vorhanden; Anmeldung per Token in `sessionStorage` („hh-auth“)
  funktioniert (genutzt bei den Live-Tests am 28.11.).

## 3. Ablauf

### 3.1 Beispieldaten (Seed)
- Skript `scripts/handbuch/seed.py` füllt eine **frisch zurückgesetzte** Testinstanz über die normale API (kein
  DB-Hack). **Alle Daten stammen aus Märchen und Fantasy** (Till, 28.11.): z. B. Nutzer „Schneewittchen“ (Admin) und
  „Rumpelstilzchen“, Projekte „Lebkuchenhaus renovieren“ und „Zauberbohnen-Ernte“, Gedächtnis „Das Spinnrad steht im
  Turmzimmer“, Haushaltsbuch „Goldtaler für Spinnrad-Reparatur“, Tickets aus dem Märchenwald. Keine echten Personen,
  Firmen oder Orte. Credentials nur mit Platzhalter-Werten.
- Module: je Modul eine kleine Datei `<modul>/handbuch/seed.json` (im Modul-Repo, wird mit dem Modul gepflegt), die
  das Seed-Skript über die Modul-API einspielt (z. B. Haushaltsbuch: 20 erfundene Buchungen; Tickets: 5 Tickets).
  Fehlt die Datei, bleibt das Modul leer (Leer-Ansicht ist auch ein gültiges Bild).
- Chats: vorgefertigte Verläufe statt echter KI-Antworten – keine Kosten, immer gleiches Bild.
- **Zurücksetzen** vor jedem Lauf (Snapshot des Testcontainers „handbuch-leer“), damit die Bilder reproduzierbar sind.

### 3.2 Aufnahme
- Skript `scripts/handbuch/shots.py` (Playwright, 1440×900, Deutsch, helles und dunkles Theme nur einmal: Standard).
- Welche Bilder: **im Hilfe-Artikel selbst** steht die Anweisung, z. B.
  `<!-- shot: /memory | klick "Kristalle" | name=gedaechtnis-kristalle -->`. Das Skript liest alle Artikel, führt die
  Schritte aus und legt das Bild ab; der Artikel bindet es per `![Kristalle](bilder/gedaechtnis-kristalle.webp)` ein.
  So stehen Text und Bild am selben Ort und veralten zusammen.
- Format WebP, max. 1440 px breit, Ziel < 150 KB pro Bild.
- Ablage: Kern `frontend/src/i18n/help/de/bilder/`, Modul `<modul>/frontend/help/de/bilder/`.

### 3.3 Einbau in Wiki und PDF
- `build.py` kopiert die `bilder/`-Ordner ins Wiki (`_wiki/bilder/…`) und schreibt die Pfade passend um.
- `pdf_html.py` bettet die Bilder als `data:`-URL ein (unabhängig von der GitHub-API).
- `check_public` prüft weiter alle Texte; für Bilder zusätzlich: Dateiname aus der Shot-Liste, keine fremden Bilder.

### 3.4 Datenschutz
- Nur die Seed-Daten liegen auf dem Testserver; vor der Aufnahme prüft das Skript, dass kein Nutzer außer den
  Beispiel-Nutzern existiert und keine echten Credentials hinterlegt sind (Abbruch sonst).
- Kein Screenshot vom Haupt- oder Entwicklungsserver.

## 4. Reihenfolge (Etappen)

| Etappe | Inhalt |
|---|---|
| S1 | Wiki/PDF können Bilder (Kopieren, Pfade, data:-URL im PDF) + In-App-Hilfe mit Testbild – mit Tests |
| S2 | Testinstanz „handbuch“ (frischer Container, Snapshot „leer“), Seed-Skript für den Kern (Nutzer, Buddy, Projekte, Chats, Gedächtnis) |
| S3 | Shot-Skript mit Anweisungen im Artikel; erste Seite komplett: **Gedächtnis** (Text neu nach `ziele/hilfe-aktuell.md` + Bilder) |
| S4 | Kern-Seiten in Paketen à 3–4, schlimmste zuerst (Werkstatt & Chat, System, LLM, Butler, Buddy, …) – Text neu + Bilder |
| S5 | Module: Seed-Dateien + Bilder, ein Modul-PR je Paket |

S3/S4 erledigen zugleich die Überarbeitung der veralteten Kern-Texte (Rückmeldung 28.11.) – Text und Bild entstehen
am selben Stand.

## 5. Nicht-Ziele
- Keine Videos/GIFs, keine englischen Bilder (Hilfe ist zuerst Deutsch).
- Keine Bilder in README (bleibt kurz).
- Kein Screenshot-Vergleich als Test der Oberfläche (eigenes Thema).

## 6. Entscheidungen (Till, 28.11.2026)
1. Eigener frischer Container **„handbuch“** auf dem Entwicklungsrechner, `hydratest` bleibt unberührt.
2. Beispieldaten aus **Märchen und Fantasy**.
3. Bilder auch **in der In-App-Hilfe** (~10 MB im Repo sind in Ordnung).

## 6a. Ursprüngliche Fragen
1. Eigener frischer Container „handbuch“ (empfohlen) oder den bestehenden `hydratest` dafür zurücksetzen?
2. Namen der Beispiel-Personen und -Projekte so ok, oder Vorschläge?
3. Sollen die Bilder auch in der In-App-Hilfe erscheinen (größere App) oder nur in Wiki/PDF? (Vorschlag: überall,
   ~100 Bilder × ~100 KB ≈ 10 MB im Repo.)

## 7. Abnahme
| # | Prüfung |
|---|---|
| SC1 | Ein Bild im Hilfe-Artikel erscheint in In-App-Hilfe, Wiki und PDF (Test für build.py/pdf_html.py, Sichtprüfung) |
| SC2 | Seed-Skript füllt eine frische Instanz reproduzierbar; zweiter Lauf auf Snapshot ergibt dieselben Daten |
| SC3 | Shot-Skript erzeugt alle im Artikel angekündigten Bilder; fehlende Ziele brechen mit klarer Meldung ab |
| SC4 | Datenschutz: Abbruch, wenn fremde Nutzer/echte Credentials auf der Instanz sind (Test); keine internen Daten auf Bildern (Stichprobe) |
| SC5 | Seite Gedächtnis komplett neu (Text nach hilfe-aktuell.md + Bilder) als Muster |
