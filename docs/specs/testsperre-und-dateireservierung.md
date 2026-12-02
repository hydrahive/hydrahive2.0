# Testsperre und Dateireservierung

**Status:** offen (Till entscheidet)

Task e2d5af03 (Retro R1). Stand 02.12.2026, gegen `main` b6f3e6d8, überarbeitet nach Review (PR #860). **Nur
Spec, kein Code** — Till entscheidet danach, ob und was gebaut wird.

## 1. Problem und Befunde

**Beobachtung (Ausgangspunkt):** 19 Test-Wiederholungen. Quelle: Auftragstext der Retro R1 — eine eigene
Zählung wurde für diese Spec nicht nachvollzogen, die Zahl stammt nicht aus einer hier geprüften Auswertung.
Der Zusammenhang mit parallelen Aufträgen ist **VERMUTET, nicht belegt**.

**Beleg: wie Agenten heute Shell/Tests starten.**
- `tools/shell.py:184–225`: jeder `shell_exec`-Aufruf blockiert den aufrufenden Tool-Zug (`await launcher.run(...)`)
  über `_launcher_container.launcher_for(ctx)` (`tools/_launcher_container.py:40–58`) — kein Lock, keine
  Erkennung von `pytest`/`npm test`/`vitest`.
- `tools/_sandbox_select.py`: Die Sandbox ist standardmäßig **aus** (`HH_AGENT_SANDBOX`, Zeilen 3–4, Prüfung
  Zeile 24–25) und gilt nur je Projekt. Räumliche Trennung über eigene Worktrees ist, solange die Sandbox aus
  ist, nur eine **Konvention** (`writing-plans.md:113`), keine technische Schranke. Zwei Läufe im selben
  Repo-Checkout, die geteilte Ressourcen (DB-Dateien, Ports) treffen, werden nicht erkannt.
- `core/tests/_isolation.py:27` (`mkdtemp`): pytest bekommt je Prozess ein frisches Verzeichnis — schützt vor
  Produktionsdaten, nicht vor Last-Konkurrenz zwischen zwei **gleichzeitigen** `pytest`-Prozessen.
- `docs/specs/pytest-parallel.md`: `pytest-xdist` parallelisiert **innerhalb eines** Laufs, nicht zwischen
  mehreren gleichzeitigen Läufen verschiedener Agenten.
- Frontend-Tests/Build (`npm test`, `npm run build`): keine Sonderbehandlung, laufen wie jeder `shell_exec`.

**Beleg: vorhandene Locks im Kern — keiner ist eine Testsperre** (`grep -rn 'flock|fcntl|Lock(' core/src`):
- `runner/concurrency.py:36–37,71–84`: verhindert zwei parallele Runs **derselben Session**, nicht parallele
  Shell-/Testbefehle verschiedener Sessions.
- `api/middleware/users.py:58,72`, `lessons/store.py:40,44`, `tools/_observations.py:46,50`,
  `compute/_identity_store.py:65`, `compute/job_signing.py:29`, `agents/templates/_store.py:82`,
  `oauth/_llm_config_rmw.py:48`: `flock` jeweils beim Schreiben einer **einzelnen** Datei — Dateischutz beim
  Schreiben, keine Vorab-Reservierung, keine Sichtbarkeit für einen zweiten Agenten.
- `projects/preview_port.py:18`: `threading.Lock()` nur für Port-Vergabe.
- **Befund:** Weder Testsperre noch Dateireservierung existieren im Kern — bestätigt die Annahme im Auftrag.

**Beleg: wie `ask_agent` parallele Aufträge vergibt.**
`tools/_ask_agent_background.py:17` (`MAX_RUNNING_PER_SESSION = 5`): bis zu 5 Hintergrund-Aufträge gleichzeitig
je Session, kein Check ob sie im selben Repo/Worktree arbeiten. Zeile 18–21: die alte Kettensperre wurde am
28.11.2026 bewusst entfernt — Bremse ist seitdem nur Budget/Iterationen/Frist, nicht Ressourcen-Konflikte. Skill
`core/src/hydrahive/skills/system_defaults/dispatching-parallel-agents.md:26,29`: „Nein, wenn“ (Z. 26) „… beide
dieselbe Datei oder denselben Branch schreiben würden“ (Z. 29) — heute nur eine **Bitte an den koordinierenden
Agenten**, keine technische Schranke. **Befund:** stützt die Vermutung strukturell (Kollision wäre möglich),
beweist aber nicht, dass die 19 Wiederholungen daraus entstanden.

**Messidee, um die Vermutung zu belegen (noch nicht ausgeführt):** Zählung je Session aus `tool_calls`
(`session_id`, `agent_id`, `created_at`, Befehlstext in `arguments` — `db/migrations/001_initial.sql:30–39` +
`012_tool_calls_telemetry.sql`): `shell_exec`-Aufrufe mit `pytest`/`npm test`/`vitest`/`npm run build` im
Befehlstext filtern, über `sessions.project_id` je Projekt gruppieren, Wiederholungen zählen, Zeitfenster-
Überlappung mit anderen Sessions (`agent_delegations`) im selben Projekt prüfen. **Grenzen der Messung:**
`tool_calls` hat keine Spalte für Arbeitsverzeichnis/Repo — Gruppierung geht nur über das Projekt oder grob über
`cd …` im Befehlstext, nicht exakt je Worktree. `session_id`/`agent_id` kamen erst nachträglich per `ALTER TABLE`
dazu (`012_tool_calls_telemetry.sql:6`) — ältere Zeilen haben dort `NULL` und sind nicht auswertbar.

## 2. Zielbild und Nicht-Ziele

**Zielbild:** Parallele Agenten können im selben Kern-Repo arbeiten, ohne sich Tests zu verderben (Last/Ports/
Temp) und ohne unbemerkt dieselbe Datei zu überschreiben.

**Nicht-Ziele:** kein verteiltes Lock über mehrere Maschinen (.2/.4/VPS); keine harte Tool-Policy-Änderung
(siehe `delegation-reliability.md` Kap. 6, eigenes Vorhaben); keine Änderung an `pytest-xdist`/CI-Parallelität
(das ist Parallelität *innerhalb* eines Laufs); kein Bau-Zwang — diese Spec ist nur Entscheidungsgrundlage.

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
  Fehlermeldung statt endlosem Hängen (Agenten-Budget ist knapp, Skill `dispatching-parallel-agents.md`).
- **Absturz des Halters:** feste Lease-Obergrenze (z. B. 10–15 Min, orientiert an `pytest-parallel.md`: 8:20 min
  volle Reihe) statt Heartbeat — Testläufe haben bekannte, begrenzte Dauer. Lease abgelaufen → automatisch frei.
- **Sichtbarkeit:** wer hält, seit wann, geschätztes Lease-Ende — Lesefunktion analog `runner/concurrency.py:87–97`
  (`is_running`, read-only).

### 3b. Dateireservierung

Agent meldet vor dem Editieren Dateien (Glob) an; Konflikte werden **gemeldet, nicht blockiert**.

| Variante | Vorteil | Nachteil |
|---|---|---|
| Warnung | kein Deadlock-Risiko, kein Blockieren bei Absturz | schützt nicht technisch, Warnung ignorierbar |
| Harte Sperre | technisch garantiert | Risiko blockierter Agenten bei Absturz/Vergessen |

**EMPFEHLUNG: Warnung.** Bearbeitung dauert Minuten bis Stunden — harte Sperre wäre riskanter als bei der
kurzen Testsperre; passt zum Prinzip „Agent entscheidet selbst“ (`dispatching-parallel-agents.md`).

- **Lease:** länger als Testsperre (Richtwert 30–60 Min, verlängerbar durch erneutes Anmelden).
- **Freigabe bei Auftragsende:** automatisch über den bestehenden Abschluss-Pfad
  (`runner/_delegation_record.py:21::record_delegation_result()`, aufgerufen aus `runner/handoff_receiver.py:286`
  bei Pause und `:335` beim Abschluss). Das deckt nur Delegationen ab — Reservierungen aus Chat-/Buddy-Läufen
  **ohne** Delegation enden nur über das Ablaufen der Lease, es gibt dort keinen vergleichbaren Abschluss-Haken.
- **Worktrees:** eigene Worktrees brauchen **keine** Reservierung — Schutz schon durch getrennte Pfade
  (Konvention `writing-plans.md:113`). Reservierung greift nur, wenn zwei Agenten dieselbe Datei im selben Pfad
  anfassen (z. B. beide im Haupt-Checkout, oder Merge führt Worktree-Änderungen zusammen).

**Aufwandsschätzung:** 3a ≈ 1 neues Modul (~100–150 Zeilen) + Tool-Registrierung + 1 Testdatei, eine Etappe/PR.
3b ≈ Reservierungs-Speicher (in-memory wie `runner/concurrency.py`) + Anbindung an Auftragsende + eine
Status-/Force-Release-Oberfläche (heute existiert dafür weder API noch UI, müsste neu entstehen) — zwei
Etappen/PRs, da der Freigabe-Pfad mehrere Stellen berührt. Beide unabhängig, einzeln zu beauftragen.

## 4. Rechte und Sicherheit

- Keine Sichtbarkeit über Nutzer/Projekte hinweg — analog `shell.py:161` („nie einen geerbten Port eines anderen
  Projekts weitergeben“) und `_sandbox_select.py:40–52` (`_linked_read_only`: nur explizit verknüpfte Projekte
  sichtbar). Bei Sperr-Schlüssel-Variante (a) aus Kap. 6 Punkt 2 (ganze Maschine) passt diese Projekt-Grenze
  nicht mehr automatisch — der Lock selbst wäre projektübergreifend, die Status-**Anzeige** müsste trotzdem
  weiter nach `project_id` filtern.
- **Lease-Maximum ist Pflicht**, kein optionales Feature — ohne feste Obergrenze wird eine Sperre zum
  Dauerzustand (DoS gegen alle, die denselben Lock-Schlüssel brauchen) — auch ohne böse Absicht, allein durch
  einen hängenden Lauf.
- Statusabfragen filtern serverseitig nach `project_id` des Aufrufers, nie global — fail-closed wie
  `_launcher_container.py:52–55`.
- Force-Release (Notfall, analog `runner/concurrency.py:104–110`) nur für Admin/Till, nicht für den haltenden
  Agenten selbst — sonst umgeht ein Agent die Lease-Grenze durch Selbst-Entsperren.

## 5. Prompt-Cache

Keine Änderung am System-Prompt/Tool-Liste mitten im Lauf (Memory `till.prompt_cache_heilig`). Ein neues Tool
(`test_lock`, Dateireservierungs-Anmeldung) gehört wie jedes andere nur **beim Start** einer Session in die feste
Tool-Liste des Agenten/Agent-Typs, nicht als dynamisches Ein-/Ausblenden während eines laufenden Zugs.

## 6. Offene Entscheidungen für Till

1. **Erst messen (Kap. 1, Messidee) oder direkt bauen?** Empfehlung: zuerst Messung über bestehende
   `tool_calls`-Daten fahren (kein neuer Code, aber mit den dort genannten Grenzen), danach entscheiden.
2. **Sperr-Schlüssel der Testsperre:** (a) ganze Maschine/Server-Prozess, (b) gemeinsames git-Verzeichnis
   (`git rev-parse --git-common-dir`, zeigt bei allen Worktrees eines Repos auf dasselbe `.git`), (c) Pfad.
   Jeder Agent arbeitet laut Konvention in einem eigenen Worktree (`writing-plans.md:113`) mit eigenem Pfad —
   bei (c) würde die Sperre deshalb **nie greifen**, obwohl gerade Last auf derselben Maschine das vermutete
   Problem ist (Kap. 1). (a) sperrt auch Projekte gegeneinander, die nichts miteinander zu tun haben, und
   bräuchte die Sichtbarkeits-Anpassung aus Kap. 4. **Empfehlung: (b)** — trifft den vermuteten Fall (ein Repo,
   mehrere Worktrees, gemeinsame Last) genau, ohne Kap. 4 aufzuweichen, solange ein Repo nicht von mehreren
   Projekten/Nutzern geteilt wird; trifft das sonst zu, zusätzlich Sichtbarkeits-Prüfung wie bei (a) nötig.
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

**Messidee „vorher/nachher“ für eine spätere Umsetzung** (nicht Teil dieser Spec, Grundlage für Punkt 1 oben):
Vorher-Basis = Wiederholungsrate + Überlappungs-Anteil aus `tool_calls` (Methode wie Kap. 1, mit den dort
genannten Grenzen) über z. B. zwei Wochen. Nach Einführung der Testsperre: dieselbe Auswertung über denselben
Zeitraum-Typ — Wiederholungsrate und Überlappungs-Anteil sollten sinken, wenn die Vermutung zutrifft.
