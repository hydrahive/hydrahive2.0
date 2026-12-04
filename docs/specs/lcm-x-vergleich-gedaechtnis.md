# Gedächtnis und Compaction: was wir von lcm-x lernen können

Dach-Task c6e37529 · Stand 04.12.2026 · Anlass: Till, Vergleich mit github.com/electricsheephq/lcm-x

## 0. Quellenlage und Grenzen

- **lcm-x** (Hermes-Plugin, v0.29.2, von electricsheephq): nur das **README** wurde gelesen. Der Quellcode wurde **nicht**
  geprüft. Alle Aussagen zu lcm-x stehen unter dem Vorbehalt „laut README“.
- Die Benchmark-Zahlen von lcm-x (BEAM, LongMemEval u. a.) sind Eigenangaben und wurden **nicht** nachgeprüft. Sie sind
  keine Begründung für einen Umbau bei uns.
- Es wird nichts kopiert. lcm-x ist Vorbild für Ideen; jede Idee wird bei uns erst gemessen.
- Entscheidung Till 11.11.2026 (Task 84d7f01d): Eine Werkzeug-/Skill-Datenbank mit semantischer Suche wird nicht gebaut.
  Das ist hier ausdrücklich **nicht** Teil der Spec.

## 1. Ist-Stand bei uns (hydrahive2, 4dabf72a)

| Bereich | Stand | Fundstelle |
|---|---|---|
| Zusammenfassung | Eine flache Zusammenfassung. Jede Compaction fasst `previous_summary` plus neuen Teil neu zusammen. | `compaction/compactor.py`, `compaction/summarize.py` |
| Metadaten der Compaction-Nachricht | Nur `firstKeptEntryId`, `tokensBefore`, `isSplitTurn`, `source`, Dateilisten. Keine Quell-Spanne. | `compaction/_storage.py::persist_compaction` |
| Zurück zu den Originalen | Rohnachrichten bleiben in `messages`; nur die Sicht (`resolve_through_compaction`) verkürzt sie. Der Agent findet sie nur über `datamining_search`. | `compaction/_storage.py`, `tools/datamining.py` |
| Große Tool-Ausgaben | Hartkürzung auf `tool_result_max_chars` (Default 12.000). Angehängt wird nur ein Zeichenzähler. Der Rest steht in `sessions.db → tool_calls.result` und im Volltextindex. | `runner/dispatcher.py:152`, `agents/_defaults.py:96`, `db/_mirror_fulltext.py` |
| Dauer | Erfolgreiche Läufe p50 302,9 s, p90 661,5 s, max 1.025,4 s (Messung 09.11.2026, 64 Events in 30 Tagen). Läuft synchron im Runner. | `docs/specs/compaction-reliability.md`, `runner/_runner_iter.py` |
| Zeitrückblick | `datamining_timeline`/`datamining_today` liefern Sessions und Ereignisse je Tag, keine verdichteten Rollups. | `tools/datamining.py` |
| Zuverlässigkeit | Fallback-Modelle, 5-min-Cooldown, Chunking mit Größenprüfung, Secret-Schwärzung. Bereits stark. | `compaction/_llm.py`, `compaction/redact.py` |

## 2. Gegenüberstellung (laut README von lcm-x)

| Idee in lcm-x | Entsprechung bei uns | Bewertung |
|---|---|---|
| Rohnachrichten bleiben, Zusammenfassungen kennen ihre Quellen (`lcm_expand`, `lcm_describe`) | Rohdaten bleiben, Zusammenfassung kennt Quellen nicht | **Lücke, klein zu schließen** → A |
| Große Tool-Ausgaben werden ausgelagert, im Prompt steht ein Platzhalter mit Verweis | Hartkürzung, Verweis fehlt | **Lücke** → B |
| Recall-Policy: Zusammenfassungen sind Hinweise, keine Belege | nichts Entsprechendes | **billig** → C |
| Zusammenfassungs-DAG (Blätter, verdichtete Knoten, Tiefe 3) | flach | **offen, erst messen** → D |
| Hintergrund-Vorbereitung der Compaction (bei lcm-x Roadmap, noch nicht fertig) | synchron | **offen, erst messen** → E |
| Rollups Tag/Woche/Monat (`lcm_recent`) | nur Roh-Zeitstrahl | **offen** → F |
| Lokale semantische Suche, Fusion mit Volltext | Hybrid-Suche (Volltext + pgvector) existiert, Abdeckung teils lückenhaft | gehört zu Dach d4b86c9f, nicht hier |
| Assertions mit exaktem Zitat, Rechenwerkzeuge (`lcm_compute`) | Lehren/Cards ohne Beleg-Zitat | **nicht verfolgt** (zu groß, Nutzen unbelegt) |
| `lcm_doctor`/`lcm_status` | `harness_doctor`, `compaction_events` | bereits abgedeckt |

## 3. Teil A – Quell-Spanne und `expand`

Task 4081eef4 · Prio 1

**Ziel:** Nach einer Compaction kann der Agent die zusammengefassten Originale gezielt zurückholen, ohne neu zu suchen.

**Änderung (Vorschlag):**
1. `persist_compaction` ergänzt die Metadaten um `summarizedFromId`, `summarizedToId`, `summarizedCount`. Bei Folge-Compaction
   bleibt die Kette der früheren Spannen erhalten (`previousSpans`).
2. Neues Agent-Werkzeug (Arbeitsname `session_expand`): liefert die Nachrichten einer Spanne oder einer Compaction-ID
   seitenweise. Parameter: `compaction_id` oder `from_id`/`to_id`, `cursor`, `max_chars`.
3. Berechtigung wie die Datamining-Sicht (`_mirror_scope`): nur eigene Sessions bzw. eigene Sicht.
4. Ausgabe läuft durch `credentials/redaction`; Binär-/Base64-Blöcke werden wie in `compaction/serialize.py` ersetzt.

**Vorher messen:** Wie oft sucht ein Agent nach einer Compaction per `datamining_search` im eigenen Verlauf (Events, 30 Tage)?
Ohne Zahl kein Bau.

**Abnahme:**
1. Spanne stimmt, auch nach der zweiten und dritten Compaction.
2. `expand` liefert die Originale exakt, paginiert, mit Zeichen-Limit pro Aufruf.
3. Kein Zugriff auf fremde Sessions.
4. Alte Compaction-Nachrichten ohne Spanne führen zu einer klaren Meldung, nicht zu einem Fehler.
5. Der Zusammenfassungstext bleibt unverändert (kein Prompt-Cache-Bruch bei bestehenden Chats).

## 4. Teil B – Verweis statt stummer Hartkürzung

Task b285fb71 · Prio 2

**Ziel:** Ein gekürztes Tool-Ergebnis nennt, wie man den Rest holt.

**Änderung (Vorschlag):**
1. Der Kürzungshinweis in `runner/dispatcher.py` nennt zusätzlich die Referenz (`record_id`/`tool_use_id`) und den
   Nachlade-Aufruf.
2. Nachlade-Werkzeug (kann mit `session_expand` aus A zusammenfallen): Ausschnitt per `offset`/`limit` aus
   `tool_calls.result`, mit hartem Zeichen-Limit pro Aufruf.
3. **Spätere, optionale Stufe:** ältere große Ergebnisse außerhalb des frischen Teils beim Compact durch Verweis ersetzen.
   Nur nach Messung, denn das verändert bereits gesendete Verläufe.

**Vorher messen:** Anteil gekürzter Ergebnisse je Werkzeug (`tools_db.truncated`); wie oft folgt danach ein engerer Aufruf
desselben Werkzeugs?

**Risiko:** Prompt-Cache. Der Hinweistext muss deterministisch sein, bestehende Nachrichten werden nicht umgeschrieben.
Siehe Task fc0620e2 (Kostenoptimierung).

**Abnahme:** Verweis steht im Ergebnis; Nachladen liefert exakt den Ausschnitt; Secrets bleiben geschwärzt; Tests für exakte
Grenze, Unicode und mehrfach gekürzte Ergebnisse.

## 5. Teil C – Recall-Hinweis

Task ded1f5cb · billig

Kurzer Skill (Projekt-Bibliothek), **nicht** in den festen Systemprompt, damit die Grundlast klein bleibt (Task 84d7f01d):
1. Zusammenfassungen und Memory sind Hinweise. Bei exakten Details im Original nachsehen.
2. Bei Widerspruch gilt die neuere, belegte Quelle.
3. Schmale Suchbegriffe statt ganzer Sätze (eigene Messung: bei 4+ Wörtern 59 % ohne Treffer, `datamining-gesamtindex.md`).
4. Nicht erzwingen: Reicht der Kontext, kein Werkzeugaufruf.

Wirkung danach mit derselben Messung wie in A prüfen.

## 6. Teil D – Messung: flach gegen Baum

Task 25750501 · reine Untersuchung

**Hypothese (unbelegt):** Durch das wiederholte Neu-Zusammenfassen verwässern frühe Details.

**Aufbau:**
1. Sessions mit mindestens drei aufeinanderfolgenden Compactions aus `compaction_events`/`messages` wählen, nur lesend.
2. Je Session Testfragen zu Fakten aus der frühen Phase (Pfade, Entscheidungen, Zahlen). Ground Truth aus den Originalen.
3. Varianten: (a) heute flach, (b) flach plus Spanne/`expand` (Teil A), (c) Baum als Skript-Prototyp außerhalb des Kerns.
4. Metriken: Fakt-Erhalt in %, Zusammenfassungs-Tokens, Modellkosten und Laufzeit je Compaction.

**Entscheidungsregel:** Der Baum wird nur gebaut, wenn (b) deutlich schlechter ist als (c) bei vertretbaren Kosten.
Sonst bleibt es bei A.

## 7. Teil E – Messung und Entwurf: Hintergrund-Vorbereitung

Task a743a0e3

lcm-x plant das selbst erst (Roadmap #787) und hat es laut README noch nicht ausgeliefert. Wir übernehmen es nicht blind.

**Schritte:**
1. Messen: tatsächliche Wartezeit auf automatische Compaction (`compaction_events.duration_ms`, `triggered_by='auto'`),
   Summe und Verteilung.
2. Entwurf mit Kostenmodell: Vorab-Zusammenfassungen können verworfen werden, wenn sich der Verlauf ändert (Zusatzkosten).
3. Randbedingungen aus `compaction-reliability.md` bleiben: Fallback nur über `fallback_models`, Cooldown, keine zusätzliche
   Parallelität bei Subagenten, Persist erst nach fertiger Summary.
4. Entscheidung Till. Erst danach Prototyp hinter Feature-Flag.

## 8. Teil F – Zeit-Rollups

Task 0512ef44 · Prio niedrig

Zuerst prüfen, ob Dach d4b86c9f oder `cards/consolidate.py` das schon abdeckt. Falls nicht: Zahnfee verdichtet nachts je
Nutzer/Projekt aus bereits vorhandenen Zusammenfassungen (günstig, kein Neu-Lesen der Rohdaten) zu Tages- und Wochenrollups.
Abfrage über Erweiterung von `datamining_timeline`. Scope wie `_mirror_scope`, Secrets nie in Rollups.

**Vorher messen:** Häufigkeit zeitbezogener Fragen und deren Trefferquote heute; Modellkosten pro Nacht.

## 9. Reihenfolge und Abhängigkeiten

```
C (sofort, ohne Code)
A ──► B (gemeinsames Nachlade-Werkzeug möglich)
A ──► D (Variante b braucht A)
D, E, F: erst Messung, dann Entscheidung Till
```

## 10. Nicht-Ziele

- Keine Werkzeug-/Skill-Datenbank (Entscheidung 11.11.2026).
- Kein Übernehmen von lcm-x-Code oder -Benchmarkwerten.
- Keine Assertions-/Rechenwerkzeug-Schicht.
- Kein Umbau der Compaction-Zuverlässigkeit (bleibt wie in `compaction-reliability.md`).
