# Spec: Erststart-Assistent

Status: FREIGEGEBEN (Till, 29.11.2026, Review Punkt #3)
Zieldokument: `.hydrahive/ziele/erststart-assistent.md` (Projekt-Workspace). Etappe E1 = Backend, E2 = Frontend.

## Was

Solange kein Sprachmodell eingerichtet ist, führt ein Overlay auf der Startseite Admins in drei Schritten durch die
Einrichtung: Anbieter wählen → Key bzw. OAuth → Testchat. Nicht-Admins sehen nur den Hinweis „Ein Admin muss zuerst
ein Sprachmodell einrichten“. Überspringen ist erlaubt und wird pro Admin gemerkt.

## API (Etappe E1)

### `GET /api/setup/status` – jede angemeldete Person

```json
{"llm_ready": false, "reason": "llm_no_config", "is_admin": true, "skipped": false}
```

- `llm_ready`: Ergebnis von `api/routes/_system_checks.check_llm_configured()` (einzige Stelle mit dieser Logik).
- `reason`: `"llm_no_config"` (keine bzw. unlesbare `llm.json`), `"llm_no_model"` (kein Standardmodell),
  `"llm_no_provider"` (kein Anbieter) oder `null`, wenn bereit. Reihenfolge der Prüfung wie im Check.
- `is_admin`: Rolle der anfragenden Person.
- `skipped`: hat diese Person den Assistenten übersprungen.

Öffnungslogik für das Frontend: automatisch öffnen, wenn `is_admin && !llm_ready && !skipped`. Hinweis auf der
Startseite, solange `!llm_ready`; Knopf „Jetzt einrichten“ nur bei `is_admin`.

### `PUT /api/setup/skip` – nur Admins

Body `{"skipped": true}` (Standard) setzt, `{"skipped": false}` setzt zurück. Antwort: derselbe Status wie oben.
Gespeichert in `user_preferences` (Schlüssel `setup_skipped`, nur echtes `true` zählt), keine eigene Tabelle.
Nicht-Admins: `403 admin_only`.

### `GET /api/llm/catalog/recommended?provider_id=<id>` – nur Admins

```json
{"provider_id": "anthropic", "model": "claude-sonnet-5",
 "tiers": {"recommended": "claude-sonnet-5", "budget": "claude-haiku-4-5", "strong": "claude-opus-5-5"},
 "candidates": ["claude-opus-5-5", "claude-sonnet-5", "claude-haiku-4-5"]}
```

Grundlage ist allein der Katalog (`catalog.catalog_for_providers`: Live-Liste, sonst `STATIC_MODELS`, angereichert
mit `METADATA`). Die Stufen (Zieldokument erststart-modellstufen, S1–S3) stehen an **einer** Stelle,
`llm/model_tiers.py`: je Anbieter `recommended` (ausgewogen, vorausgewählt), `budget` (günstig), `strong` (stark,
teuer), jeweils eine geordnete Liste von IDs oder Familien-Präfixen (`…*`); der erste verfügbare Eintrag gewinnt.
Anthropic und ChatGPT/Codex nutzen `agents/templates/_defaults._FAMILY`. Keine ID ist erfunden (Test).

- `tiers`: fehlende Stufen sind `null` (die Karte erscheint dann nicht). `budget`/`strong` sind `null`, wenn sie dasselbe
  Modell wie `recommended` wären.
- `model` = `tiers.recommended`. Ohne gepflegte oder verfügbare Vorauswahl: erstes in `METADATA` gepflegtes Modell, das
  kein Variantenname ist und nicht die starke Stufe, in Katalog-Reihenfolge. Das Kontextfenster zählt nicht mehr.
  `null`, wenn nichts passt.
- `candidates` (für „Alle Modelle“): nur Textmodelle mit Werkzeugen (`tool_use` nicht `false`); Varianten (`:batch`,
  `multi-agent`, `auto`/`auto-*`, `pareto-*`, Router `free`) hinten, gepflegte vor unbekannten, belegte Werkzeuge vor
  unklaren, sonst Katalog-Reihenfolge.

Der Anbieter muss in der `llm.json` stehen (der Assistent speichert ihn vorher mit `PUT /api/llm`), sonst
`404 llm_provider_not_configured`.

### Standardmodell und Master

- `agents/bootstrap.ensure_master(username)` nimmt das Standardmodell (Zweck `chat`). Ohne Standardmodell: still
  übersprungen, Rückgabe `{}`. Ein vorhandener Master bleibt unverändert, auch sein Modell.
- `PUT /api/llm/default/chat` (nicht leer) und `PUT /api/llm` (mit Anbieter und Standardmodell) ziehen danach den
  fehlenden Master des **handelnden Admins** nach. Ein Fehler dabei lässt das Speichern nicht scheitern (Log).
- Buddy (`buddy.get_or_create_buddy`): kein Rückfall mehr auf ein festes Modell. Ohne Standardmodell und ohne
  Modelle bei den Anbietern wirft er `BuddyNoModel`; die Buddy-Routen antworten mit `409 llm_not_configured`.

Ablauf im Assistenten: `PUT /api/llm` (Anbieter + Key) → `GET /api/llm/catalog/recommended` → `PUT
/api/llm/default/chat` (Vorauswahl, änderbar) → `POST /api/llm/test` → `GET /api/setup/status`.
