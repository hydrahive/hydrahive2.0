# Testsperre und Dateireservierung

**Status:** offen (Till entscheidet)

Task e2d5af03 (Retro R1). Stand 02.12.2026, gegen `main` b6f3e6d8, überarbeitet nach Review und Security-Review
(PR #860). **Nur Spec, kein Code** — Till entscheidet danach, ob und was gebaut wird.

## 1. Problem und Befunde

**Beobachtung (Ausgangspunkt):** 19 Test-Wiederholungen. Quelle: Auftragstext der Retro R1 — eine eigene
Zählung wurde für diese Spec nicht nachvollzogen, die Zahl stammt nicht aus einer hier geprüften Auswertung.
Der Zusammenhang mit parallelen Aufträgen ist **VERMUTET, nicht belegt**.

**Beleg: wie Agenten heute Shell/Tests starten.** `tools/shell.py:184–225`: jeder `shell_exec`-Aufruf blockiert
den aufrufenden Tool-Zug (`await launcher.run(...)`) über `_launcher_container.launcher_for(ctx)` (`tools/
_launcher_container.py:40–58`) — kein Lock, keine Erkennung von `pytest`/`npm test`/`vitest`. Die Sandbox
(`_sandbox_select.py`) ist standardmäßig **aus** (`HH_AGENT_SANDBOX`, Zeilen 3–4, Prüfung Zeile 24–25); eigene
Worktrees sind, solange sie aus ist, nur eine **Konvention** (`writing-plans.md:113`), keine technische
Schranke. `core/tests/_isolation.py:27` (`mkdtemp`) schützt pytest vor Produktionsdaten, nicht vor
Last-Konkurrenz zwischen zwei **gleichzeitigen** Prozessen. `pytest-parallel.md`: `pytest-xdist` parallelisiert
nur **innerhalb eines** Laufs. Frontend-Tests/Build (`npm test`, `npm run build`): keine Sonderbehandlung.

**Beleg: vorhandene Locks im Kern — keiner ist eine Testsperre** (`grep -rn 'flock|fcntl|Lock(' core/src`):
`runner/concurrency.py:36–37,71–84` verhindert zwei parallele Runs **derselben Session**, nicht parallele
Shell-/Testbefehle verschiedener Sessions. `api/middleware/users.py:58,72`, `lessons/store.py:40,44`,
`tools/_observations.py:46,50`, `compute/_identity_store.py:65`, `compute/job_signing.py:29`,
`agents/templates/_store.py:82`, `oauth/_llm_config_rmw.py:48`: `flock` jeweils beim Schreiben einer
**einzelnen** Datei — Dateischutz beim Schreiben, keine Vorab-Reservierung. `projects/preview_port.py:18`:
`threading.Lock()` nur für Port-Vergabe. **Befund:** Weder Testsperre noch Dateireservierung existieren im
Kern — bestätigt die Annahme im Auftrag.

**Beleg: wie `ask_agent` parallele Aufträge vergibt.** `tools/_ask_agent_background.py:17`
(`MAX_RUNNING_PER_SESSION = 5`): bis zu 5 Hintergrund-Aufträge gleichzeitig je Session, kein Check ob sie im
selben Repo/Worktree arbeiten; Zeile 18–21: Kettensperre am 28.11.2026 bewusst entfernt — Bremse ist seitdem
nur Budget/Iterationen/Frist, nicht Ressourcen-Konflikte. Skill `core/src/hydrahive/skills/system_defaults/
dispatching-parallel-agents.md:26,29`: „Nein, wenn … beide dieselbe Datei oder denselben Branch schreiben
würden“ — heute nur eine **Bitte**, keine technische Schranke. **Befund:** stützt die Vermutung strukturell,
beweist aber nicht, dass die 19 Wiederholungen daraus entstanden.

**Messidee, um die Vermutung zu belegen (noch nicht ausgeführt):** Zählung je Session aus `tool_calls`
(`session_id`, `agent_id`, `created_at`, Befehlstext in `arguments` — `db/migrations/001_initial.sql:30–39` +
`012_tool_calls_telemetry.sql`): `shell_exec`-Aufrufe mit `pytest`/`npm test`/`vitest`/`npm run build` filtern,
je Projekt gruppieren, Wiederholungen zählen, Zeitfenster-Überlappung mit anderen Sessions im selben Projekt
prüfen. **Grenzen:** keine Spalte für Arbeitsverzeichnis/Repo (nur Projekt oder grob `cd …`); `session_id`/
`agent_id` erst nachträglich per `ALTER TABLE` ergänzt (`012_tool_calls_telemetry.sql:6`) — ältere Zeilen `NULL`.
**(N3)** `arguments` kann Geheimnisse enthalten (z. B. `TOKEN=… pytest`) — die Auswertung gibt nur Zählwerte
und Zeitfenster aus, nie den Befehlstext.

## 2. Zielbild und Nicht-Ziele

**Zielbild:** Parallele Agenten können im selben Kern-Repo arbeiten, ohne sich Tests zu verderben (Last/Ports/
Temp) und ohne unbemerkt dieselbe Datei zu überschreiben.

**Nicht-Ziele:** kein verteiltes Lock über mehrere Maschinen; keine harte Tool-Policy-Änderung (siehe
`delegation-reliability.md` Kap. 6); keine Änderung an `pytest-xdist`/CI-Parallelität (Parallelität
*innerhalb* eines Laufs); kein Bau-Zwang — diese Spec ist nur Entscheidungsgrundlage.

## 3. Zwei Bausteine (getrennt entscheidbar)

### 3a. Testsperre

Lock für Testbefehle. **Was genau gesperrt wird (Sperr-Schlüssel) ist offen — siehe Kap. 6 Punkt 2.**

| Variante | Vorteil | Nachteil |
|---|---|---|
| A: Mustererkennung in `shell_exec` (wie `_BLOCKED_MMX_SPEECH`, Regex `shell.py:174`, Prüfung `shell.py:188–192`) | kein neues Tool | nie vollständig, Fehlalarme, Risiko am zentralen Tool |
| B: explizites Werkzeug `test_lock` | genaue Kontrolle, leicht zu testen/erklären | Prompt-Kosten; Agent muss es diszipliniert nutzen |
| C: beides | Netz + bewusster Weg | zwei Mechanismen zu pflegen |

**EMPFEHLUNG: B.** A erweitert ein zentrales, viel genutztes Tool mit lückenhafter Erkennung; B ist isoliert
testbar und rückbaubar.

- **Warteschlange/Timeout:** FIFO je Lock-Schlüssel (siehe Kap. 6 Punkt 2); Wartetimeout 120–300s, danach klare
  Fehlermeldung statt endlosem Hängen. **(M2)** Ein Wartender, der in die Zeitgrenze läuft oder dessen Lauf
  abgebrochen wird (`concurrency.cancel`), wird im `finally` aus der Schlange entfernt — sonst bekäme er die
  Sperre später, obwohl niemand mehr testet, und hielte sie bis zum Lease-Ende ohne Nutzen.
- **Freigabe nur durch den Halter (M2):** `acquire` liefert ein zufälliges Halter-Token, an die haltende
  `session_id` gebunden; `release` nur mit diesem Token aus derselben Session — sonst könnte Agent B die Sperre
  von Agent A lösen. Prüfen/Vergabe/Lease-Ablauf atomar unter einem `asyncio.Lock` (wie `runner/concurrency.py:37`).
  Endet der Lauf der haltenden Session (Abschluss, Abbruch, Pause), gibt der Runner ihre Sperren sofort frei,
  nicht erst zum Lease-Ende.
- **Absturz des Halters, keine Verlängerung (M3):** feste Lease-Obergrenze (z. B. 10–15 Min, orientiert an
  `pytest-parallel.md`: 8:20 min volle Reihe) statt Heartbeat. Lease abgelaufen → automatisch frei. **Keine
  Verlängerung:** nach `release` reiht sich ein erneuter `acquire` derselben Session hinten ein, statt Wartende
  zu überholen — sonst höhlt sofortiges Neu-Anmelden die Obergrenze aus.
- **Status-Inhalt (N1):** nur Agent-Name, seit wann, Lease-Ende, Pfad relativ zum Workspace — **keine**
  `session_id`, **kein** Befehlstext (kann Geheimnisse enthalten), keine absoluten Pfade; gleich für die
  Fehlermeldung an Wartende. Lesefunktion analog `runner/concurrency.py:87–97` (`is_running`, read-only).

### 3b. Dateireservierung

Agent meldet vor dem Editieren Dateien (Glob) an; Konflikte werden **gemeldet, nicht blockiert**.

| Variante | Vorteil | Nachteil |
|---|---|---|
| Warnung | kein Deadlock-Risiko, kein Blockieren bei Absturz | schützt nicht technisch, Warnung ignorierbar |
| Harte Sperre | technisch garantiert | Risiko blockierter Agenten bei Absturz/Vergessen |

**EMPFEHLUNG: Warnung.** Bearbeitung dauert Minuten bis Stunden — harte Sperre wäre riskanter als bei der
kurzen Testsperre; passt zum Prinzip „Agent entscheidet selbst“ (`dispatching-parallel-agents.md`).

- **Lease mit Obergrenze (M3):** länger als Testsperre (Richtwert 30–60 Min), verlängerbar durch erneutes
  Anmelden, aber **höchstens bis zu einer festen Gesamtdauer** (z. B. 4 h) je Session und Datei-Muster — sonst
  macht ständiges Neu-Anmelden die Pflicht-Obergrenze aus Kap. 4 wirkungslos. Zusätzlich höchstens N Einträge
  je Session (Richtwert: 1 Testsperre, 20 Reservierungen) — 5 gleichzeitige Hintergrund-Aufträge je Session
  (`_ask_agent_background.py:17`) könnten sonst viele Einträge erzeugen.
- **Datei-Muster eingegrenzt (N2):** Muster relativ zum Workspace normalisiert; Muster mit `..` oder absolutem
  Pfad außerhalb von `safe_path` (`tools/_path.py:10–32`, folgt Symlinks per `resolve()`) abgelehnt; reines
  `**`/`*` an der Wurzel abgelehnt — sonst Warnungsflut oder Pfade außerhalb des Workspace.
- **Freigabe bei Auftragsende:** automatisch über den bestehenden Abschluss-Pfad
  (`runner/_delegation_record.py:21::record_delegation_result()`, aufgerufen aus `runner/handoff_receiver.py:286`
  bei Pause und `:335` beim Abschluss). Das deckt nur Delegationen ab — Reservierungen aus Chat-/Buddy-Läufen
  **ohne** Delegation enden nur über das Ablaufen der Lease, es gibt dort keinen vergleichbaren Abschluss-Haken.
- **Worktrees:** eigene Worktrees brauchen **keine** Reservierung — Schutz schon durch getrennte Pfade
  (Konvention `writing-plans.md:113`). Reservierung greift nur, wenn zwei Agenten dieselbe Datei im selben Pfad
  anfassen (z. B. beide im Haupt-Checkout, oder Merge führt Worktree-Änderungen zusammen).

**Aufwandsschätzung:** 3a ≈ 1 neues Modul (~100–150 Zeilen) + Tool-Registrierung + 1 Testdatei, eine Etappe/PR.
3b ≈ Reservierungs-Speicher (in-memory wie `runner/concurrency.py`) + Anbindung an Auftragsende + eine
Status-/Force-Release-Oberfläche (existiert heute für keinen der beiden Bausteine als API/UI, muss für beide
neu entstehen) — zwei Etappen/PRs. Beide unabhängig, einzeln zu beauftragen.

## 4. Rechte und Sicherheit

- **Die Projektgrenze gilt für den Schlüssel, nicht nur für die Anzeige (M1).** Keine Sichtbarkeit über
  Nutzer/Projekte hinweg — analog `shell.py:161` und `_sandbox_select.py:40–52` (`_linked_read_only`: nur
  verknüpfte Projekte sichtbar, unter `linked/<Name>` im Workspace). Das reicht nicht, wenn der Sperr-Schlüssel
  selbst projektlos ist (Kap. 6 Punkt 2): dann könnte ein Agent aus Projekt A sich in die Warteschlange von
  Projekt B einreihen oder dessen Sperre halten, unabhängig von der Status-Anzeige.
- **Lease-Maximum ist Pflicht**, kein optionales Feature — ohne feste Obergrenze wird eine Sperre zum
  Dauerzustand (DoS gegen alle, die denselben Lock-Schlüssel brauchen) — auch ohne böse Absicht, allein durch
  einen hängenden Lauf.
- Statusabfragen filtern serverseitig nach `project_id` des Aufrufers, nie global — fail-closed wie
  `_launcher_container.py:52–55`.
- **Force-Release (M4):** heute gibt es dafür **keinen Aufrufer** — `concurrency.force_release` (`:104–110`)
  wird nur in Tests verwendet (`grep force_release` bestätigt), nicht von Route/Werkzeug, und prüft selbst keine
  Rechte. Deshalb **zu bauender Bestandteil**, kein vorhandenes Vorbild: nur als HTTP-Route mit `require_admin`
  (System-Admin) bzw. Projekt-Admin des Schlüssel-Projekts, **nie** als Agenten-Werkzeug — sonst könnte ein für
  einen Admin laufender Agent (z. B. der Buddy) sich selbst entsperren. Jede Freigabe wird protokolliert
  (Nutzer, Schlüssel, bisheriger Halter).
- **Neustart des Dienstes:** Sperre liegt im Prozessspeicher (ein uvicorn-Prozess, `federation/
  catalog_origin.py:39`), nach Neustart komplett weg — alles offen, nichts bleibt blockiert. Bewusst so gewollt,
  nicht Zufall.

## 5. Prompt-Cache

Keine Änderung am System-Prompt/Tool-Liste mitten im Lauf. Ein neues Tool (`test_lock`,
Dateireservierungs-Anmeldung) gehört nur **beim Start** einer Session in die feste Tool-Liste, nicht als
dynamisches Ein-/Ausblenden während eines laufenden Zugs.

## 6. Offene Entscheidungen für Till

1. **Erst messen (Kap. 1, Messidee) oder direkt bauen?** Empfehlung: zuerst Messung über bestehende
   `tool_calls`-Daten fahren (kein neuer Code, aber mit den dort genannten Grenzen), danach entscheiden.
2. **Sperr-Schlüssel der Testsperre — Empfehlung geändert nach Security-Review (M1).** Ursprünglich empfohlen:
   (b) `git rev-parse --git-common-dir` als Schlüssel. **Das ist nicht mehr die beste Empfehlung**: Der
   common-dir ist vom Agenten manipulierbar (in einem Worktree ist `.git` eine Textdatei `gitdir: …`,
   `commondir` zeigt dort hin, vom Agenten beschreibbar) und hängt an keinem Projekt — ein Agent könnte im
   verknüpften Ordner `linked/<B>/…` (`projects/_linked.py:97`) einen Lauf starten, dessen common-dir auf das
   `.git` von Projekt B zeigt, und sich so in dessen Warteschlange einreihen oder dessen Sperre bis zum
   Lease-Ende halten — eine Blockade über Projektgrenzen hinweg; bei Container-Projekten (`_launcher_
   container.py:57`) gibt es den Host-Pfad dafür ohnehin nicht. Einordnung: Solange die Sandbox standardmäßig
   aus ist (`_sandbox_select.py:24–25`), kann ein Agent ohnehin mehr — die Lücke zählt vor allem bei aktiver
   Sandbox/Containern.
   **Neue Empfehlung:** Schlüssel = (`project_id` des Aufrufers, kanonischer common-dir). Der common-dir wird
   **ohne Aufruf von `git`** serverseitig bestimmt (`.git`-Datei/`commondir` in Python lesen) und mit
   `safe_path(ctx.workspace, …)` (`tools/_path.py:10–32`) geprüft; liegt er außerhalb des **eigenen** Workspace
   (auch über `linked/` oder Symlinks), fällt der Schlüssel auf (`project_id`, `"*"`) zurück statt mit Fehler
   abzubrechen. Zwei Projekte teilen sich dadurch nie einen Schlüssel. Container-Projekte: Schlüssel =
   (`project_id`, `"container"`). Variante (a) (ganze Maschine) bleibt Alternative, erlaubt aber grundsätzlich
   Blockade über Projekte hinweg — bewusste Rechte-Entscheidung bei Till, nicht automatisch Standard. Variante
   (c) (reiner Pfad) bleibt verworfen: Worktrees haben eigene Pfade, die Sperre würde nie greifen.
3. **Testsperre: Variante A/B/C (3a)?** Empfehlung: B (`test_lock`-Werkzeug).
4. **Dateireservierung: Warnung oder harte Sperre (3b)?** Empfehlung: Warnung.
5. **Reihenfolge, falls beide gebaut werden?** Empfehlung: erst 3a (kleinerer Zuschnitt, drängenderes Symptom),
   3b danach unabhängig.
6. **Lease-Obergrenzen fest oder per Umgebungsvariable konfigurierbar** (wie `HH_PREVIEW_PORT_MIN/MAX`)?
   Empfehlung: konfigurierbar mit denselben Standardwerten.
7. **`test_lock` auch für Frontend-Builds (`npm run build`) oder nur Tests?** Empfehlung: auch Builds — gleiche
   Last-/Port-Problematik.

## 7. Abnahme-Kriterien / Testidee

- [ ] Beleg und Vermutung in Kap. 1 klar getrennt, mit Datei:Zeile belegt, Quelle der 19 Wiederholungen ehrlich
      benannt.
- [ ] Beide Bausteine unabhängig entscheidbar, je mit Varianten, Empfehlung, Aufwandsschätzung.
- [ ] Rechte-/Sicherheitsgrenzen (Kap. 4) und Prompt-Cache-Vorgabe (Kap. 5) benannt.
- [ ] Entscheidungsliste (Kap. 6) nummeriert, mit Empfehlung, inkl. Sperr-Schlüssel-Entscheidung.

**Messidee „vorher/nachher“** (nicht Teil dieser Spec, Grundlage für Punkt 1): Vorher-Basis = Wiederholungsrate
+ Überlappungs-Anteil aus `tool_calls` (Methode wie Kap. 1, mit den dort genannten Grenzen) über z. B. zwei
Wochen. Nach Einführung der Testsperre: gleiche Auswertung — beide Werte sollten sinken, wenn die Vermutung
zutrifft.
