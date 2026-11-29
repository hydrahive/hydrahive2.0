# Werkstatt und Chat – gezielt mit deinen Agenten arbeiten

In der Werkstatt führst du Gespräche mit Agenten: Du schreibst, der Agent antwortet live und kann dabei Werkzeuge
benutzen, zum Beispiel Dateien lesen, Befehle oder Code ausführen oder MCP-Server ansprechen. Jedes Gespräch ist eine eigene Session. Du kannst
beliebig viele Sessions führen, sie bleiben gespeichert und sind nach einem Neustart noch da.

<!-- shot: /werkstatt | warte 1500 | name=chat-werkstatt -->
![Die Werkstatt: Sessions links, der Chat in der Mitte, der Workspace rechts](bilder/chat-werkstatt.webp)

## So startest du

1. Öffne im Menü **Werkstatt**. Links siehst du deine **Sessions**, in der Mitte den Chat, rechts den **Workspace**.
2. Klicke über der Liste auf **Neu**. Im Fenster **Neue Session** wählst du **Direkter Chat** und darunter einen
   **Agent**. Wenn du magst, gibst du bei **Titel (optional)** einen Namen ein, zum Beispiel „Wer ist die Schönste im
   Land?“. Ohne Titel heißt die Session „Chat mit“ und dem Namen des Agenten.
3. Klicke auf **Starten**, schreibe unten deine Nachricht und drücke Enter. Die Antwort erscheint Stück für Stück,
   während der Agent sie schreibt.

Eine Session im Rahmen eines Projekts startest du genauso: Wähle im Fenster **Im Projekt** und danach ein **Projekt**.
Dann arbeitet der Projekt-Agent in dessen Workspace.

<!-- shot: /werkstatt | klick "Neu" | warte 800 | name=chat-neue-session -->
![Das Fenster Neue Session mit Agent und Titel](bilder/chat-neue-session.webp)

## Was du damit machen kannst

### Sessions

<!-- shot: /werkstatt | klick-enthaelt "Projekte (" | warte 800 | name=chat-sessions-projekte -->
![Die Session-Liste im Reiter Projekte, gruppiert nach Projekt](bilder/chat-sessions-projekte.webp)

Die Liste links hat bis zu drei Reiter mit der Anzahl in Klammern:

- **Direkt**: Sessions ohne Projekt.
- **Projekte**: Sessions von Projekten, nach Projektname gruppiert.
- **Buddy**: deine Gespräche mit dem Buddy. Der Reiter erscheint nur, wenn es solche Sessions gibt.

Jede Zeile zeigt Titel und Datum. Ein Klick öffnet die Session. Fährst du mit der Maus über eine Zeile, erscheint rechts
ein Papierkorb; nach einer Rückfrage („Session wirklich löschen?“) ist die Session samt Verlauf weg. Unter der Liste
steht, wie viele Sessions du hast. Mit **Mehr laden** holst du weitere.

Ein paar Besonderheiten:

- Hat ein Agent sein Limit an Arbeitsschritten erreicht, steht „⏸ pausiert“ an der Session, und sie steht in **Direkt**
  ganz oben. Mach dort weiter, statt eine neue Session zu starten (siehe **Weitermachen** unten).
- Eine blasse Zeile mit Warnzeichen und „verwaist“ gehört zu einem Agenten, den es nicht mehr gibt. Oben im Chat steht
  dann „Diese Session ist verwaist — der zugehörige Agent wurde gelöscht.“ mit dem Knopf **Session löschen**. Das
  Eingabefeld ist gesperrt.
- Sessions, die durch Übergaben anderer Agenten über AgentLink entstehen, blendet die Liste aus, solange sie nicht
  ausdrücklich sichtbar geschaltet sind.

### Modell und Tiefe für diese Session

Ganz unten in der linken Spalte gibst du für die gewählte Session zwei Dinge vor:

- **Modell**: das KI-Modell, das ab der nächsten Antwort arbeitet. Das gilt nur für diese Session, der Agent behält sein
  Standardmodell. Mit **↺ Reset auf Agent-Default** gehst du zurück. Ist der Agent an ein Template gebunden, stehen nur
  die Modelle seiner Kette zur Auswahl, jedes andere lehnt HydraHive ab. Beim Buddy ist die Wahl frei.
- **Tiefe**: wie gründlich das Modell nachdenkt (je nach Modell von Low bis Ultra). Steht dort „Aus“, denkt es nicht
  zusätzlich nach; „Standard“ nimmt den Wert aus den Einstellungen des Agenten. Die Zeile erscheint nur bei Modellen, die
  das können.

### Der Chat

Oben im Chat stehen der Titel, die gekürzte Session-ID, das Standardmodell des Agenten (ein für die Session
gewähltes Modell siehst du unten unter **Modell**) und der Verbrauch der letzten Antwort (↑ gesendet,
↓ empfangen, ⚡ aus dem Zwischenspeicher gelesen, 💾 in den Zwischenspeicher geschrieben). Rechts daneben zeigt ein
Balken, wie voll der Kontext ist: „verbraucht / Schwelle“ und, falls für den Agenten eine Grenze gilt, die Zahl der Nachrichten (✉). Fährst du mit der Maus über
den Titel, siehst du den Anfang des System-Prompts des Agenten.

Unter jeder Antwort stehen die Zahlen der Antwort (Tokens, geschätzte Kosten, Modell). Hat HydraHive unterwegs das
Modell gewechselt, steht dort „gewechselt A → B“, mit dem Grund im Tooltip, zum Beispiel „Anfragelimit erreicht“.

Arbeitet der Agent mit Werkzeugen, erscheinen Karten mit dem Namen des Werkzeugs und seiner Dauer. Ein Klick klappt sie auf und zeigt
Aufruf und Ergebnis; lange Ergebnisse sind eingeklappt. Denkt das Modell sichtbar nach, gibt es einen aufklappbaren
Block **Reasoning**. Bilder, Audio, Videos und PDFs, auf die die Antwort verweist, zeigt HydraHive als Vorschau.

An einer Antwort gibt es kleine Knöpfe: **Kopieren**, **Vorlesen**, **Neu generieren** und **Raw JSON**.
**Neu generieren** verwirft die Antwort und lässt deine Frage erneut beantworten. **Raw JSON** zeigt die rohe Antwort
statt des schön gesetzten Texts. Mit dem Stopp-Knopf („Stop — Antwort abbrechen“) unten rechts brichst du eine
laufende Antwort ab. Danach lädt HydraHive den Verlauf neu.

### Neuer Chat und Compact

Ein langer Chat wird teuer und langsam, weil der Agent bei jeder Antwort den ganzen Verlauf mitlesen muss.
Zwei Knöpfe oben im Chat helfen:

- **Neuer Chat** startet eine frische Session mit dem Agenten der aktuellen. Gehört die alte Session zu einem Projekt,
  schreibt HydraHive vorher eine Übergabe (der Knopf zeigt „Übergabe wird erstellt …“); eine neue, noch leere
  Projekt-Session bekommt sie als Startkontext. Ab etwa 20.000 Tokens Kontext in der letzten Antwort erinnert dich ein
  gelber Hinweis mit dem Knopf **Neuer Chat** daran.
- **Compact** fasst den älteren Verlauf zusammen und behält die neuesten Nachrichten. Danach steht im Chat ein Block
  **Konversation zusammengefasst** mit **Gelesene Dateien**, **Geänderte Dateien** und der **Zusammenfassung**. Neben dem
  Knopf erscheint kurz, wie viele Nachrichten zusammengefasst wurden, oder „Übersprungen“ mit Grund, zum Beispiel
  „zu kurz“. Ist die Schwelle fast erreicht, zeigt der Balken **Compact bald**. Das Zusammenfassen läuft aber auch
  von selbst, wenn die Token-Schwelle oder die Nachrichtenzahl erreicht ist; währenddessen steht
  „Kontext wird komprimiert…“.

### Nachricht schreiben

Das Eingabefeld sendet mit Enter, Umschalt+Enter macht eine neue Zeile. Links daneben:

- **Datei anhängen** (oder Datei ins Feld ziehen): bis zu 5 Dateien je Nachricht, jede höchstens 100 MiB, zusammen
  höchstens 200 MiB.
- **Klicken zum Sprechen**: Du sprichst, HydraHive schreibt den Text ins Feld. Das geht nur, wenn eine Spracherkennung
  eingerichtet ist.
- **Hydra-Emoticons**: fügt ein Emoticon in den Text ein.
- **Prompt-Archiv**: deine gespeicherten Vorlagen. Du kannst suchen, nach Art filtern (Alle, Bild, Musik, System, Video,
  Sprache, Sonstiges), neue anlegen und mit **In den Chat übernehmen** ins Eingabefeld holen.

### Befehle

Unter dem Eingabefeld liegen kleine Knöpfe für Befehle. Du kannst sie auch selbst tippen. Sie rufen keine KI auf: Die
Antwort kommt sofort von HydraHive und bleibt im Verlauf stehen. Eine Ausnahme ist ein Befehl mit dem Namen eines
Skills (siehe unten): Der geht an den Agenten.

| Befehl | Was er macht |
|---|---|
| `/help` | listet alle Befehle |
| `/clear` (oder `/reset`) | startet eine neue Session mit demselben Agenten, bei Projekt-Sessions im selben Projekt |
| `/model` | zeigt das Modell und die verfügbaren; `/model <name>` wechselt nur für diese Session, `/model default` geht zurück |
| `/compact` | fasst den Verlauf zusammen |
| `/tokens` | zeigt Verbrauch, Fenstergröße und Compact-Schwelle |
| `/title <text>` | benennt die Session um |
| `/system` | zeigt den System-Prompt des Agenten |
| `/tools` | listet die Werkzeuge, die es auf dem Server gibt |
| `/skills` | zeigt den Skill-Katalog des Agenten |
| `/agent` | zeigt Agent, Modell und Session |
| `/export` | gibt den Verlauf als Text im Chat aus |

Der Knopf **Skill-Katalog** (`skills`) schlägt Skills des Agenten vor und setzt einen Satz ins Eingabefeld. Mit
`/<skill-name>` führst du einen Skill direkt aus.
Mit dem Knopf `pixel` blendest du eine kleine Pixel-Ansicht der arbeitenden Agenten ein. Sie zeigt mit **Chat** nur die
Agenten dieses Gesprächs, mit **Alle** alle.

### Suchen im Chat

Mit Strg+F (am Mac Cmd+F) suchst du im Verlauf, solange der Cursor nicht im Eingabefeld steht. Enter springt zum nächsten
Treffer, Umschalt+Enter zum vorherigen, Esc schließt die Leiste.

### Hintergrundaufträge

Beauftragt ein Agent einen Spezialisten im Hintergrund, erscheint über dem Eingabefeld eine Leiste.
Dort steht, wer arbeitet und seit wann („arbeitet seit 3 min · Runde 2“), mit einem kleinen X (Tooltip „Auftrag abbrechen“). Liegt ein
Ergebnis bereit, wird es nach deiner nächsten Nachricht ausgewertet; mit **Jetzt auswerten** geht es sofort. Das Ergebnis
erscheint als Karte **Ergebnis vom Spezialisten**. Über **Agenten-Baum zeigen (alle Ebenen, Kosten, Befehle)** siehst du,
welche Agenten beteiligt waren, was die Kette bisher gekostet hat und welche riskanten oder gesperrten Befehle
vorkamen.

### Der Workspace

Rechts zeigt der **Workspace** die Dateien des Agenten, beim Projekt-Agenten also den Projektordner. Der Reiter
**Files** ist der Dateibaum; ein Klick auf eine Datei öffnet sie in einer Ansicht über dem Chat. Der Reiter **Git**
zeigt, wie viele Dateien geändert sind, und hat **Alle stagen** und **Commit…**. Fehlt ein Repository, steht „Kein
Git-Repository“. Module können weitere Reiter ergänzen. Der Baum lädt von selbst neu, wenn ein Lauf fertig ist; mit dem
Pfeil-Knopf („Neu laden“) auch von Hand.
Die Spalten links und rechts klappst du mit **Einklappen** und **Aufklappen** zu und auf. HydraHive merkt sich das im
Browser. Auf schmalen Bildschirmen sind beide zunächst zu.

## Wichtige Begriffe

- **Session**: eine Konversation, erkennbar an ihrer ID.
- **Turn**: eine Frage von dir plus die Antwort des Agenten. Ein Turn kann mehrere Werkzeug-Runden enthalten.
- **Iteration**: ein einzelner Aufruf des KI-Modells innerhalb eines Turns.
- **Compaction**: das Zusammenfassen älterer Nachrichten, um Tokens zu sparen (Knopf **Compact**).
- **Streaming**: die Antwort kommt Stück für Stück statt am Stück.
- **Tool-Use**: der Agent nutzt eines seiner Werkzeuge, zum Beispiel `file_read`.
- **Cache (⚡)**: wiederverwendete Teile des System-Prompts. Bei Anthropic kosten gelesene Cache-Tokens nur einen
  Bruchteil (rund 10 %) normaler Eingabe-Tokens.

## Mit Buddy und Agenten

- Mit dem **Buddy** sprichst du auf seiner eigenen Seite. Seine Sessions findest du hier im Reiter **Buddy** wieder.
- Agenten benutzen ihre Werkzeuge selbst. Welche das sind, legst du im Agenten fest; `/tools` zeigt dir, was der Server
  überhaupt hat.
- Mit `ask_agent` gibt ein Agent Arbeit an einen Spezialisten ab (siehe „Hintergrundaufträge“).
- Lässt du einen Agenten nicht ohne Rückfrage arbeiten (im Agenten **Tool-Bestätigung vor Ausführung**), erscheint vor
  jedem Werkzeug im Chat ein Banner „Agent möchte folgendes Tool ausführen:“ mit **Erlauben** und **Verweigern**. Der Agent
  wartet, bis du entscheidest.

## Gut zu wissen

- Eine Session gehört dir. Andere sehen sie nicht, nur Admins können sie öffnen.
- Der Verlauf zeigt zuerst die letzten 50 Nachrichten und lädt beim Hochscrollen ältere nach.
- Erreicht ein Agent sein Limit an Arbeitsschritten, zeigt die rote Fehlerleiste das an und bietet **Weitermachen** an.
  Der Knopf schickt „Weitermachen, bitte fortsetzen.“ und die Session läuft weiter.
- Läuft in einer Session schon eine Antwort, lehnt HydraHive eine zweite Nachricht ab. Öffnest du die Session auf einem
  anderen Gerät oder lädst die Seite neu, hängt sich die Anzeige an die laufende Antwort an.
- Die Kosten unter den Antworten sind eine Schätzung nach den öffentlichen Preisen der Anbieter.

## Typische Fehler

- **„max_tokens (…) erreicht — Antwort abgeschnitten.“** Die Antwort war länger als erlaubt. Erhöhe **Max. Tokens je
  Antwort** im Template des Agenten (siehe Hilfe zu *LLM und Modelle*).
- **„Loop erkannt — Agent ruft seit 3 Iterationen die exakt gleichen Tools auf.“** Schutz vor Endlosschleifen. Sag dem
  Agenten klar, was er anders machen soll.
- **„Diese Session ist verwaist — der zugehörige Agent wurde gelöscht.“** Session löschen oder den Agenten neu anlegen.
- **HTTP 500/502 vom Anbieter**: kurzzeitige Probleme beim Anbieter. Einfach noch einmal versuchen.

## Tipps

- **Cache nutzen:** Halte den System-Prompt eines Agenten stabil. Dann wird ein Großteil davon aus dem Zwischenspeicher
  gelesen und kostet deutlich weniger.
- **Nur nötige Werkzeuge:** Gib einem Agenten nur die Werkzeuge, die er wirklich braucht. Das verringert falsche
  Werkzeugwahl.
- **Projekt-Agent für Code-Arbeit:** Seine Dateiwerkzeuge arbeiten nur innerhalb des Projekt-Workspace; Pfade
  außerhalb lehnt HydraHive ab.

*Stand: HydraHive 2.0, 29.11.2026*
