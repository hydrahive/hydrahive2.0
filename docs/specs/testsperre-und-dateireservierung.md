# Testsperre und Dateireservierung

Task e2d5af03 (Retro R1). Stand 02.12.2026, gegen `main` b6f3e6d8. **Nur Spec, kein Code** — Till entscheidet
danach, ob und was gebaut wird.

## 1. Problem und Befunde

**Beobachtung (Ausgangspunkt):** 19 Test-Wiederholungen. Der Zusammenhang mit parallelen Aufträgen ist
**VERMUTET, nicht belegt** — es gibt bisher keine Auswertung, die zeigt, dass diese Wiederholungen zeitlich mit
anderen laufenden Agenten überlappten.

**Beleg: wie Agenten heute Shell/Tests starten.**
- `tools/shell.py:184–225`: jeder `shell_exec`-Aufruf läuft synchron über `_launcher_container.launcher_for(ctx)`
  (`tools/_launcher_container.py:36–55`) — kein Lock, keine Erkennung von `pytest`/`npm test`/`vitest`.
- `tools/_sandbox_select.py:1–58`: Trennung ist **räumlich** (eigener Workspace/Worktree je Lauf), nicht
  zeitlich. Zwei Läufe im selben Repo-Checkout, die geteilte Ressourcen (DB-Dateien, Ports) treffen, werden
  nicht erkannt.
- `core/tests/_isolation.py:1–45`: pytest bekommt je Prozess ein frisches `mkdtemp`-Verzeichnis — schützt vor
  Produktionsdaten, nicht vor Last-Konkurrenz zwischen zwei **gleichzeitigen** `pytest`-Prozessen.
- `docs/specs/pytest-parallel.md`: `pytest-xdist` parallelisiert **innerhalb eines** Laufs, nicht zwischen
  mehreren gleichzeitigen Läufen verschiedener Agenten.
- Frontend-Tests/Build (`npm test`, `npm run build`): keine Sonderbehandlung, laufen wie jeder `shell_exec`.

**Beleg: vorhandene Locks im Kern — keiner ist eine Testsperre** (`grep -rn 'flock|fcntl|Lock(' core/src`):
- `runner/concurrency.py:36–37,71–84`: verhindert zwei parallele Runs **derselben Session**, nicht parallele
  Shell-/Testbefehle verschiedener Sessions.
- `api/middleware/users.py:58,72`, `lessons/store.py:40,44`, `tools/_observations.py:43,46`: `flock` beim
  Schreiben einer **einzelnen** Datei — Dateischutz beim Schreiben, keine Vorab-Reservierung, keine Sichtbarkeit
  für einen zweiten Agenten.
- `projects/preview_port.py:18`: `threading.Lock()` nur für Port-Vergabe.
- **Befund:** Weder Testsperre noch Dateireservierung existieren im Kern — bestätigt die Annahme im Auftrag.

**Beleg: wie `ask_agent` parallele Aufträge vergibt.**
- `tools/_ask_agent_background.py:19` (`MAX_RUNNING_PER_SESSION = 5`): bis zu 5 Hintergrund-Aufträge gleichzeitig
  je Session, kein Check ob sie im selben Repo/Worktree arbeiten. Zeile 20–23: die alte Kettensperre wurde am
  28.11.2026 bewusst entfernt — Bremse ist seitdem nur Budget/Iterationen/Frist, nicht Ressourcen-Konflikte.
- Skill `dispatching-parallel-agents.md:20–25`: „Nein, wenn … beide dieselbe Datei oder denselben Branch
  schreiben würden“ — heute nur eine **Bitte an den koordinierenden Agenten**, keine technische Schranke.
- **Befund:** stützt die Vermutung strukturell (Kollision wäre möglich), beweist aber nicht, dass die 19
  Wiederholungen daraus entstanden.

**Messidee, um die Vermutung zu belegen (noch nicht ausgeführt):** Zählung je Session aus `tool_calls`
(`session_id`, `agent_id`, `created_at`, Befehlstext — `db/migrations/001_initial.sql` +
`012_tool_calls_telemetry.sql`): `shell_exec`-Aufrufe mit `pytest`/`npm test`/`vitest`/`npm run build` je Repo
gruppieren, Wiederholungen (gleicher Testbefehl kurz hintereinander) zählen, für jede Wiederholung prüfen, ob
sich ihr Zeitfenster mit einem Testlauf einer **anderen** Session (`agent_delegations`) im selben Repo
überlappt. Nur bei deutlichem Überlappungs-Anteil wäre die Vermutung bestätigt.

## 2. Zielbild und Nicht-Ziele

**Zielbild:** Parallele Agenten können im selben Kern-Repo arbeiten, ohne sich Tests zu verderben (Last/Ports/
Temp) und ohne unbemerkt dieselbe Datei zu überschreiben.

**Nicht-Ziele:** kein verteiltes Lock über mehrere Maschinen (.2/.4/VPS); keine harte Tool-Policy-Änderung
(siehe `delegation-reliability.md` Kap. 6, eigenes Vorhaben); keine Änderung an `pytest-xdist`/CI-Parallelität
(das ist Parallelität *innerhalb* eines Laufs); kein Bau-Zwang — diese Spec ist nur Entscheidungsgrundlage.

## 3. Zwei Bausteine (getrennt entscheidbar)

### 3a. Testsperre

Lock je Repo-/Worktree-Gruppe für Testbefehle.

| Variante | Vorteil | Nachteil |
|---|---|---|
| A: Mustererkennung in `shell_exec` (wie `_BLOCKED_MMX_SPEECH`, `shell.py:168–181`) | kein neues Tool | nie vollständig, Fehlalarme, Risiko am zentralen Tool |
| B: explizites Werkzeug `test_lock` | genaue Kontrolle, leicht zu testen/erklären | Prompt-Kosten; Agent muss es disziplinert nutzen |
| C: beides | Netz + bewusster Weg | zwei Mechanismen zu pflegen |

**EMPFEHLUNG: B.** A erweitert ein zentrales, viel genutztes Tool mit lückenhafter Erkennung; B ist isoliert
testbar und rückbaubar.

- **Warteschlange/Timeout:** FIFO je Lock-Schlüssel (Repo-Pfad); Wartetimeout 120–300s, danach klare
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
- **Freigabe bei Auftragsende:** automatisch über bestehenden Abschluss-Pfad (`db/delegations.py::
  record_delegation_result()`, vgl. Checkpoint-Mechanismus in `delegation-reliability.md` Kap. 3.2).
- **Worktrees:** eigene Worktrees brauchen **keine** Reservierung — Schutz schon durch getrennte Pfade
  (Konvention `writing-plans.md:113`). Reservierung greift nur, wenn zwei Agenten dieselbe Datei im selben Pfad
  anfassen (z. B. beide im Haupt-Checkout, oder Merge führt Worktree-Änderungen zusammen).

**Aufwandsschätzung:** 3a ≈ 1 neues Modul (~100–150 Zeilen) + Tool-Registrierung + 1 Testdatei, eine Etappe/PR.
3b ≈ Reservierungs-Speicher (in-memory wie `runner/concurrency.py`) + Anbindung an Auftragsende, zwei Etappen/
PRs (größer, da der Freigabe-Pfad mehrere Stellen berührt). Beide unabhängig, einzeln zu beauftragen.

## 4. Rechte und Sicherheit

- Keine Sichtbarkeit über Nutzer/Projekte hinweg — analog `shell.py:161` („nie einen geerbten Port eines anderen
  Projekts weitergeben“) und `_sandbox_select.py:35–47` (nur explizit verknüpfte Projekte sichtbar).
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
   `tool_calls`-Daten fahren (kein neuer Code), danach entscheiden.
2. **Testsperre: Variante A/B/C?** Empfehlung: B (`test_lock`-Werkzeug).
3. **Dateireservierung: Warnung oder harte Sperre?** Empfehlung: Warnung.
4. **Reihenfolge, falls beide gebaut werden?** Empfehlung: erst 3a (kleinerer Zuschnitt, drängenderes Symptom),
   3b danach unabhängig.
5. **Lease-Obergrenzen fest oder per Umgebungsvariable konfigurierbar** (wie `HH_PREVIEW_PORT_MIN/MAX`)?
   Empfehlung: konfigurierbar mit denselben Standardwerten.
6. **`test_lock` auch für Frontend-Builds (`npm run build`) oder nur Tests?** Empfehlung: auch Builds — gleiche
   Last-/Port-Problematik.

## 7. Abnahme-Kriterien / Testidee

- [ ] Beleg und Vermutung in Kap. 1 klar getrennt, mit Datei:Zeile belegt.
- [ ] Beide Bausteine unabhängig entscheidbar, je mit Varianten, Empfehlung, Aufwandsschätzung.
- [ ] Rechte-/Sicherheitsgrenzen (Kap. 4) und Prompt-Cache-Vorgabe (Kap. 5) benannt.
- [ ] Entscheidungsliste (Kap. 6) nummeriert, mit Empfehlung.

**Messidee „vorher/nachher“ für eine spätere Umsetzung** (nicht Teil dieser Spec, Grundlage für 6.1): Vorher-
Basis = Wiederholungsrate + Überlappungs-Anteil aus `tool_calls` (Methode wie Kap. 1) über z. B. zwei Wochen.
Nach Einführung der Testsperre: dieselbe Auswertung über denselben Zeitraum-Typ — Wiederholungsrate und
Überlappungs-Anteil sollten sinken, wenn die Vermutung zutrifft und der Baustein wirkt.
