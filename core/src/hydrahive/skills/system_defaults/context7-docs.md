---
name: context7-docs
description: Aktuelle Bibliotheks-Doku von Context7 abrufen — für Code gegen fremde Bibliotheken, deren Signaturen oder Versionen unklar sind.
when_to_use: Bevor du Code gegen eine fremde Bibliothek schreibst oder änderst und bei der Signatur, API-Form oder Version unsicher bist. Nicht für HydraHive-eigenen Code — dort gilt der Code im Repo.
tools_required: [context7_search, context7_docs]
---

# Aktuelle Bibliotheks-Doku mit Context7

Context7 ist ein externer Dienst (context7.com). Nutze ihn, wenn du Code gegen eine fremde Bibliothek (npm-Paket, Python-Paket, Framework) schreibst oder prüfst und dir die genaue Signatur, der aktuelle API-Stand oder die passende Version nicht sicher ist. Für HydraHive-eigenen Code (Kern, Module, Frontend) ist Context7 nicht zuständig — dort gilt immer der Code im jeweiligen Repo.

## Ablauf

1. `context7_search(library_name, query)` — liefert passende Bibliotheken mit `id`, `title`, `versions`, `trustScore`, `benchmarkScore`, `lastUpdateDate`. Wähle den Treffer mit dem passendsten Namen; bei mehreren ähnlichen Treffern hilft ein hoher `trustScore` bei der Entscheidung.
2. Passt eine bestimmte Version zur Aufgabe (z. B. weil das Projekt diese Version installiert hat), hänge sie an die `id` an: `/org/repo/<version>`. Ohne Versionsangabe liefert Context7 die neueste Doku.
3. `context7_docs(library_id, query, max_chars)` — holt die passenden Doku-Abschnitte als Text. Jeder Abschnitt zeigt eine Quelle (`Source: <url>`); nenne diese Quelle, wenn du dich auf einen Abschnitt stützt.
4. Ist die Antwort abgeschnitten (`truncated`), bei Bedarf `max_chars` erhöhen (Obergrenze 40000) oder die `query` enger fassen statt pauschal mehr Text zu holen.

## Version und Widerspruch

Widerspricht die Context7-Doku dem, was im Repo tatsächlich installiert ist (z. B. `pyproject.toml`, `package.json`, Lockfile), gilt die im Repo installierte Version — nicht die Context7-Doku. Context7 zeigt nur, was es über die Bibliothek weiß; die Wahrheit über die tatsächlich genutzte Version steht im Projekt selbst.

## Sparsam bleiben, keine Geheimnisse

- Context7 ist ein externer Dienst. Schreibe nie Geheimnisse, Zugangsdaten oder interne/vertrauliche Projektdaten in `query` oder `library_name` — nur die fachliche Frage zur Bibliothek.
- Rufe `context7_docs` gezielt auf (passende `query`), nicht pauschal mit riesigem `max_chars`, um den Dienst nicht unnötig zu belasten.
- Ohne eingetragenes Credential `context7_api` läuft die Anfrage anonym mit einem strengeren Rate-Limit — das Ergebnis weist das im Feld `hinweis` aus. Das ist kein Fehler, nur eine Einschränkung.
- Context7 nie für HydraHive-eigenen Code nutzen; dafür den Code selbst lesen oder `graph_query`/`graph_explain`.
