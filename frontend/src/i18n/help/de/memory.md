# Gedächtnis – was sich deine Agenten über Gespräche hinaus merken

Ein Chat ist nach dem Schließen vorbei. Was ein Agent sich **dauerhaft** merken soll, landet in seinem Gedächtnis:
Notizen, die er selbst schreibt oder die du ihm gibst, und Zusammenfassungen langer Sitzungen. Auf dieser Seite
siehst du nach, was ein Agent weiß, und räumst auf.

<!-- shot: /memory | klick-enthaelt "Spiegelfrage" | warte 1500 | name=gedaechtnis-notizen -->
![Die Seite Gedächtnis mit dem Reiter Notizen und der Agentenliste rechts](bilder/gedaechtnis-notizen.webp)

## So startest du

1. Öffne im Menü **Gedächtnis**.
2. Wähle rechts unter **Agenten** den Agenten, dessen Gedächtnis du sehen willst. Die Liste lässt sich mit dem
   kleinen Pfeil am rechten Rand ein- und ausklappen.
3. Oben siehst du den Namen des gewählten Agenten und drei Reiter: **Notizen**, **Kristalle** und **Sessions**.

## Was du damit machen kannst

### Notizen

Die Merkzettel des Agenten als Tabelle mit **Schlüssel**, **Inhalt**, **Konfidenz**, **Projekt** und
**Aktualisiert**.

- **Schlüssel** ist das Stichwort, unter dem die Notiz liegt, zum Beispiel `turmzimmer.spinnrad`.
- **Konfidenz** zeigt in Prozent, wie sicher sich der Agent ist. Schreibt er dieselbe Notiz noch einmal, steigt der
  Wert.
- **Projekt** zeigt, zu welchem Projekt die Notiz gehört. Steht dort nichts, gilt sie überall.
- Abgelaufene Notizen sind ausgeblendet. Mit **Abgelaufene anzeigen** erscheinen sie blasser in der Liste.

Zum Filtern gibt es oben **Suche** (sucht in Schlüssel und Inhalt) und **Projekt** (die Projekt-ID). Mit **Suchen**
wendest du den Filter an.

Mit dem Papierkorb am Ende einer Zeile löschst du eine Notiz. Der Knopf ist für alle sichtbar, löschen dürfen aber
nur Admins – bei anderen lehnt HydraHive das ab.

### Kristalle

<!-- shot: /memory | klick-enthaelt "Spiegelfrage" | klick "Kristalle" | warte 1200 | name=gedaechtnis-kristalle -->
![Der Reiter Kristalle mit den Zusammenfassungen vergangener Sitzungen](bilder/gedaechtnis-kristalle.webp)

Ein **Kristall** ist die Zusammenfassung einer Sitzung: Nach jeder fertigen Antwort fasst HydraHive die
Werkzeug-Aufrufe der Sitzung zusammen. Sind dabei mindestens fünf Beobachtungen zusammengekommen, entsteht im
Hintergrund ein Kristall – einer je Sitzung.
Ein Klick auf einen Kristall klappt ihn auf und zeigt **Key Outcomes** (was herauskam), **Lessons Learned** (was
gelernt wurde) und **Betroffene Dateien**.

### Sessions

<!-- shot: /memory | klick-enthaelt "Spiegelfrage" | klick "Sessions" | warte 1200 | name=gedaechtnis-sessions -->
![Der Reiter Sessions mit den vergangenen Sitzungen des Agenten](bilder/gedaechtnis-sessions.webp)

Die vergangenen Sitzungen des Agenten mit ihrer ersten Frage. Ein Klick klappt eine Sitzung auf und zeigt die
festgehaltenen Beobachtungen mit ihrer **Wichtigkeit**.

## Mit Buddy und Agenten

Agenten pflegen ihr Gedächtnis selbst mit drei Werkzeugen:

- Mit `write_memory` legt der Agent eine Notiz an oder ändert sie, auf Wunsch mit Ablaufzeit (z. B. nach
  einem Tag) und Projekt. Ähnliche ältere Notizen werden dabei als veraltet markiert.
- Mit `read_memory` liest er eine Notiz, mit `search_memory` durchsucht er sein Gedächtnis.

Du kannst deinen Agenten also einfach sagen: „Merk dir, dass das Spinnrad im Turmzimmer steht.“ Beim nächsten Mal
findet er es wieder.

## Gut zu wissen

- Du siehst nur die Agenten, auf die du Zugriff hast. Löschen dürfen nur Admins.
- Das Gedächtnis gehört dem Agenten, nicht dem Chat: Ein gelöschter Chat löscht keine Notizen.
- Für die Suche über alle vergangenen Gespräche gibt es **Datamining**.
- Einträge mit dem Schlüssel `lesson.…` stammen aus älteren Versionen, in denen Kristalle allgemeine Lehren als
  Notizen abgelegt haben. Neue entstehen nur noch, wenn ein Admin das ausdrücklich einschaltet.

*Stand: HydraHive 2.0, 29.11.2026*
