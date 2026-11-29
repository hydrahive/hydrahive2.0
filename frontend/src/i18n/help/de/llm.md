# LLM und Modelle – welche KI-Anbieter und Modelle deine Agenten nutzen

HydraHive hat selbst kein Sprachmodell. Es spricht mit Anbietern wie Anthropic, OpenAI oder einem eigenen Ollama.
Hier trägst du als Admin die Anbieter und ihre Zugangsdaten ein, legst Standard-Modelle für Bild, Musik, Sprache
und Embedding fest und bestimmst in **Agenten-Templates**, welche Modelle ein Agent in welcher Reihenfolge versucht.

<!-- shot: /admin | klick "LLM" | warte 1500 | name=llm-anbieter -->
![Das Fenster LLM-Konfiguration mit dem Reiter Anbieter & Standards](bilder/llm-anbieter.webp)

## So startest du

1. Melde dich als Admin an und öffne **Admin**. Andere Konten kommen nicht auf die Seite.
2. Klicke im Kasten **Betriebszentrale** auf **LLM**. Das Fenster **LLM-Konfiguration** öffnet sich.
3. Bleib im Reiter **Anbieter & Standards** und klicke bei **Provider** auf **Hinzufügen**.
4. Wähle den Anbieter, trage seinen Schlüssel bei **API Key** ein und klicke auf **Hinzufügen**. Die Liste der
   Modelle holt sich HydraHive danach live vom Anbieter.
5. Wechsle in den Reiter **Agenten-Templates** und wähle beim Template **Assistant** ein Modell. Es ist der Standard
   fürs Chatten.
6. Schließe das Fenster und öffne es wieder über **LLM**, damit es das neue Standard-Modell kennt. Klicke dann im
   Reiter **Anbieter & Standards** unten auf **Verbindung testen**. HydraHive schickt dem Standard-Modell eine kurze
   Testfrage („Reply with exactly one word: OK“). Antwortet es, siehst du ein grünes Häkchen mit seiner Antwort, sonst die Fehlermeldung des Anbieters in
   Rot. Der Knopf bleibt grau, solange noch kein Standard-Modell gesetzt ist.

## Was du damit machen kannst

### Anbieter und Schlüssel

Unter **Provider** steht jeder Anbieter als Zeile mit seinem Namen. Darunter siehst du, wie er angemeldet ist (**Kein Key**, Punkte
mit den letzten vier Zeichen oder **OAuth**), und wie viele eigene Modelle du für ihn eingetragen hast. Ein Schlüssel erscheint nur als Punkte und seine letzten vier Zeichen. Der Stift
(**Bearbeiten**) öffnet die Zeile zum Ändern, der Papierkorb (**Löschen**) entfernt den Anbieter.

Zur Auswahl stehen Anthropic, OpenAI, ChatGPT Plus/Pro (Codex), OpenRouter, Groq, Mistral, Google Gemini, MiniMax,
NVIDIA NIM, DeepSeek und Ollama (lokal). Im Formular gibt es:

- **Provider**: der Anbieter. Beim Bearbeiten lässt er sich nicht mehr wechseln.
- **API Key**: der Schlüssel. Das Feld zeigt Punkte statt Klartext. Als Hilfe steht im Feld, wie der Schlüssel des
  Anbieters beginnt, zum Beispiel `sk-ant-…` bei Anthropic.
- **Group ID**: nur bei MiniMax.
- **Endpoint (api_base)**: nur bei Ollama, ein Pflichtfeld. Hier steht die Adresse deiner Ollama-Instanz. Einen
  Schlüssel brauchst du nur für Ollama-Cloud oder geschützte Instanzen.
- **Eigene Modelle (optional, kommagetrennt)**: für Modelle, die in der Live-Liste des Anbieters fehlen.

Jede Änderung wird sofort gespeichert. Das Löschen eines Anbieters fragt nicht nach.

#### Schlüssel-Formate

Die Schlüssel sehen je nach Anbieter verschieden aus:

- Anthropic: `sk-ant-api03-…` (klassischer API-Key) oder `sk-ant-oat01-…` (Abo-Token).
- OpenAI: `sk-…`
- OpenRouter: `sk-or-…`
- Groq: `gsk_…`
- Google Gemini: `AIza…`
- NVIDIA NIM: `nvapi-…`

Kopiere den Schlüssel ohne Leerzeichen; Leerzeichen und Zeilenumbrüche am Anfang und Ende entfernt HydraHive selbst.

### Anmelden mit Abo statt Schlüssel

Mit einem Abo statt eines Schlüssels meldest du dich per Klick an:

1. Wähle **Anthropic** oder **ChatGPT Plus/Pro (Codex)**. Bei Anthropic erscheint unter dem Schlüsselfeld der Bereich
   **oder per OAuth-Login**. Bei ChatGPT gibt es nur diesen Weg.
2. Klicke auf **Login öffnen** und melde dich im neuen Browser-Tab an.
3. Bei Anthropic zeigt die Seite danach einen Code im Format `code#state`. Bei ChatGPT landest du auf einer
   Fehlerseite der Adresse `localhost:1455`. Das ist normal: Kopiere dann die ganze Adresse aus der Browser-Leiste.
4. Füge Code oder Adresse im zweiten Schritt ein und klicke auf **Verbinden**. Danach steht **Per OAuth verbunden**
   da.

#### Anthropic: drei Wege

Für Anthropic gibt es drei Wege. Alle enden im selben Anbieter „Anthropic“. Hast du Schlüssel und OAuth zugleich, gilt
OAuth.

1. **Klassischer API-Key (Pay-per-Use):** In der Anthropic-Console einen Schlüssel `sk-ant-api03-…` erstellen und bei
   **API Key** einfügen. Abgerechnet wird nach API-Preisen, nicht über das Abo.
2. **Abo-Token per CLI:** In einer Shell mit der Claude-Code-CLI `claude setup-token` ausführen, im Browser anmelden
   und autorisieren. Der langlebige Token (`sk-ant-oat01-…`, etwa ein Jahr gültig) erscheint in der Shell. Ihn bei
   **API Key** einfügen; HydraHive erkennt am Anfang `sk-ant-oat`, dass es ein Abo-Token ist.
3. **OAuth-Login per Klick:** wie oben beschrieben, ganz ohne Terminal.

Das Feld **API Key** bleibt bei allen drei Wegen sichtbar. Der OAuth-Login ist eine zusätzliche Möglichkeit, kein
Ersatz.

HydraHive erneuert die Anmeldung selbst, kurz bevor sie abläuft. Mit **OAuth trennen** (Symbol mit zwei gelösten
Gliedern neben dem Stift) hebst du die Verbindung wieder auf. Hast du bei Anthropic zugleich Schlüssel und OAuth, gilt
OAuth. Einen Abo-Token, der mit `sk-ant-oat` beginnt, kannst du auch in **API Key** einfügen. HydraHive erkennt ihn
am Anfang.

Über der Anbieterliste zeigt die Karte **Anthropic OAuth Rate-Limits** die Auslastung im **5-Stunden-Fenster** und im
**7-Tage-Fenster**. Sie erscheint nur, wenn schon Werte vorliegen. Ab einem Schwellenwert warnt sie, weil Anfragen
dann gedrosselt werden können.

### Standard-Modelle

Unter **Standard-Modelle** wählst du je ein Modell für **Embedding**, **Bild**, **Musik**, **Sprache (TTS)**,
**Transkription (STT)** und **Video**. In den Auswahllisten steht neben jedem Modell, ob es **kostenlos**,
**kostenpflichtig** oder **lokal** läuft. Bei Bild und Video steht ganz oben **Automatisch (Cloud-Standard)**: Ohne
eigene Wahl nimmt der Agent dann das voreingestellte Cloud-Modell. Bei Embedding prüft HydraHive beim Wechsel, ob das Modell verfügbar ist.
Sonst lehnt es die Änderung ab.

Der Haken **Lehren am Sitzungsende schreiben** schaltet ein, dass HydraHive am Ende einer Sitzung höchstens eine
Lehre mit Beleg ablegt. Das Modell dafür kommt vom Template **Lehren & Karten**. Das Modell fürs Chatten kommt vom
Template **Assistant**. Beide stellst du im Reiter **Agenten-Templates** ein, nicht hier.

Weiter unten steht **Lokale Media-Backends**. Mit **Backend hinzufügen** trägst du einen eigenen ComfyUI-Dienst oder
einen Switch-Wrapper (sd-server) ein. Über **Verbindung testen** neben dem Eintrag prüfst du, ob er antwortet. Seine
Modelle erscheinen danach neben den Cloud-Modellen im Bild- und Video-Dialog.

### Modell-Catalog

Oben rechts öffnet **Modell-Catalog** eine eigene Seite mit allen Modellen, die jeder Anbieter gerade anbietet.

- Oben wählst du den Anbieter. Daneben steht die Zahl seiner Modelle, und **(kein Key)** zeigt, dass für ihn noch kein
  Schlüssel eingetragen ist.
- Mit **Suche…** und den Filtern **Alle**, **Mit Tools**, **Ohne Tools**, **Unbekannt** und **nur gratis** grenzt du
  die Tabelle ein. **Aktualisieren** lädt neu.
- Die Tabelle zeigt **Modell**, **Context** (wie viel Text das Modell sehen kann), **Tools** (ob es Werkzeuge nutzen
  kann), **Kategorie** und **Größe**.
- **Test** schickt dem Modell eine winzige Frage und zeigt die Antwortzeit. Das kostet einen Aufruf beim Anbieter.
- **Im Agent nutzen** öffnet **Modell auf Agent setzen**. Du wählst einen Agenten und klickst auf **Speichern**.
  Hängt der Agent an einem Template, lehnt HydraHive das ab, und ohne Template verlangt es zuerst eines. Das Modell
  eines Agenten ändert sich im Template (siehe unten).

Beim Anbieter Ollama zeigt der Catalog stattdessen die **Ollama-Verbindung** (**Verbunden** oder
**Nicht erreichbar**) und den Abschnitt **Installierte Modelle**. Mit **Installieren** lädst du ein Modell aus der offiziellen
Ollama Library auf den Ollama-Rechner, mit **Entfernen** löschst du es wieder. Eine Farbmarke sagt, wie gut es zur
Hardware passt: **perfekt**, **gut**, **grenzwertig** oder **zu groß**. Dafür nutzt HydraHive das Programm `llmfit`.
Fehlt es, zeigt die Karte **llmfit nicht installiert**. **Tool prüfen** testet, ob das Modell Werkzeuge kann
(danach steht **Verifiziert** da), **Benchmark** misst die Geschwindigkeit. HydraHive begrenzt das genutzte
Kontextfenster nach dem freien Grafikspeicher, damit das Modell ganz auf der Grafikkarte bleibt.

### Agenten-Templates

<!-- shot: /admin | klick "LLM" | klick "Agenten-Templates" | warte 1500 | name=llm-templates -->
![Der Reiter Agenten-Templates mit der Liste links und Modellkette und Budget rechts](bilder/llm-templates.webp)

Ein Template legt fest, welche Modelle ein Agent nutzt und wie viel er verbrauchen darf. Jeder Agent hängt an einem
Template und bekommt Modell und Budget nur noch von dort. Das gibt dir einen zentralen Ort für alle Agenten.

Links stehen die Templates nach Gruppen: **Persönlich**, **Projekte**, **Spezialisten**, **Module** und **System**.
Jedes hat einen Punkt, den du so liest: Grün heißt, die ganze Kette ist erreichbar. Gelb heißt, das erste Modell ist
gestört oder zwei Stufen liegen beim selben Anbieter. Rot heißt, ein Modell fehlt beim Anbieter. Die Zahl dahinter
sagt, wie viele Agenten am Template hängen. **Neues Template** legt ein weiteres an, du gibst dafür eine Kennung
aus Kleinbuchstaben, Ziffern und Bindestrich an.

Rechts bearbeitest du das gewählte Template. Nur Admins können speichern.

- **Modellkette**: bis zu drei Stufen, **1 · Primär**, **2 · Failover** und **3 · Notfall**. HydraHive nimmt zuerst
  das Primärmodell. Meldet der Anbieter ein Limit, ein leeres Konto, Überlastung oder eine ungültige Anmeldung, oder
  läuft die Anfrage in eine Zeitüberschreitung oder kommt eine leere Antwort, geht es mit der nächsten Stufe
  weiter. Liegen zwei Stufen beim selben Anbieter, warnt dich die Seite, denn bei einer Kontosperre hilft das nicht.
  Steht unter einer Stufe in Rot „Dieses Modell bietet gerade kein eingetragener Anbieter an.“, fehlt der passende
  Anbieter oder das Modell ist dort nicht mehr im Angebot. Wähle dann ein anderes Modell oder trage den Anbieter ein.
- Der Haken **Nur auf Abruf (z. B. Security vor dem Merge)** markiert Spezialisten, die nur bei Bedarf gerufen werden.
- **Budget & Antworten**:
  - **Iterationen**: wie viele Schritte der Agent in einem Lauf höchstens macht.
  - **Max. Tokens je Antwort**: wie lang eine Antwort höchstens wird.
  - **Timeout (Sekunden)**: wie lange ein Lauf höchstens dauert.
  - **Kompaktieren ab (% Kontext)**: ab diesem Füllstand fasst HydraHive den bisherigen Verlauf zusammen.
  - **Gestörtes Modell überspringen (Sekunden)**: so lange wird ein Modell nach einem Anbieterproblem nicht erneut
    versucht. Nach einem Neustart ist die Sperre weg.
  - **Denktiefe**: wie gründlich das Modell nachdenkt, von `low` bis `max`, oder **Modellstandard**. Für einen
    einzelnen Chat wählst du die Denktiefe oben im Chat. Sie hat Vorrang.
  - **Cache-Dauer**: `5 min` oder `1 h`.
  - **Überschreitung erlaubt bis**: erlaubt dem Agenten, die Grenzen um den eingestellten Prozentsatz zu
    überschreiten, nur mit Begründung.
  - **Kurzfassung höchstens (Zeichen)** und **Langfassung**: wie ein Spezialist seinem Auftraggeber antwortet. Die
    Langfassung legt er entweder **als Datei ablegen** oder **im Kontext (alt)** ab.
- Mit **Speichern …** fragst du zuerst nach: Die Seite zeigt, wie viele Agenten die Änderung trifft und was sich ändert.
  Erst **Bestätigen** mit der Zahl der Agenten speichert wirklich.
- **Testlauf** schickt jeder Stufe der Kette eine Testfrage. Fällt eine durch, steht der Grund dabei, etwa
  **Anmeldung fehlgeschlagen**, **Kontingent erschöpft** oder **Limit erreicht**.
- Unter **Gebunden** siehst du, welche Agenten am Template hängen. Unter **Verlauf** stehen die früheren Versionen.
  **zurückholen** stellt eine davon wieder her.

Die Templates **Assistant** und **Lehren & Karten** haben noch eine Sonderrolle: Ihr Primärmodell gilt als Standard
fürs Chatten und für die Lehren. Eine neue Instanz bringt Start-Templates für Buddy, Assistant, Projekt-Master,
Reviewer und weitere Rollen mit.

#### Agenten an Templates binden

<!-- shot: /admin | klick "LLM" | klick "Agenten-Templates" | klick "Zuordnung der Agenten" | warte 1500 | name=llm-zuordnung -->
![Die Zuordnung der Agenten zu Templates, mit je einem Vorschlag pro Agent](bilder/llm-zuordnung.webp)

Über der Liste wechselst du zwischen **Templates** und **Zuordnung der Agenten**. Die Zuordnung zeigt jeden Agenten
mit seinem bisherigen Modell und einem Vorschlag, welches Template passt. Wo der Vorschlag unsicher ist, steht
**Vorschlag unsicher – bitte prüfen**. Du kannst das Template pro Zeile ändern und klickst dann auf
**Anwenden** mit der Zahl der Agenten. HydraHive sichert vorher jede betroffene Agenten-Einstellung. Über die Knöpfe
**rückgängig** spielst du eine der letzten drei Sicherungen zurück.

Einen einzelnen Agenten bindest du im Agenten-Editor über **Agenten-Template**. Ist ein Agent gebunden, lässt sich sein
Modell dort nicht mehr ändern. Dauerhaft änderst du es im Template.

### Mehrere Anbieter parallel

Du kannst alle Anbieter gleichzeitig eintragen. In den Templates wählst du dann aus dem Pool aller Modelle, auch über
Anbieter hinweg, zum Beispiel Primär bei Anthropic und Failover bei OpenRouter.

### Wichtige Begriffe

- **Anbieter (Provider)**: die Firma oder der Dienst, der das Modell betreibt.
- **Schlüssel (API Key) / Token**: die Zugangsdaten beim Anbieter.
- **Standard-Modell**: das Modell, das genommen wird, wenn nichts anderes festgelegt ist (beim Chatten das
  Primärmodell des Templates **Assistant**).
- **Kontextfenster (Context)**: wie viel Text das Modell auf einmal sehen kann. Davon hängt ab, wann HydraHive einen
  langen Verlauf zusammenfasst (**Kompaktieren ab (% Kontext)**).

## Mit Buddy und Agenten

- Die Werkzeuge `generate_image`, `generate_music`, `generate_speech`, `generate_video` und `transcribe_audio` nehmen
  das Modell aus **Standard-Modelle**, wenn der Agent keines angibt. Du kannst also sagen: „Mal ein Bild vom
  Lebkuchenhaus“, und es kommt das Modell, das du dort gewählt hast.
- Die Schlüssel stehen den Agenten nicht in der Shell zur Verfügung. HydraHive sperrt die zugehörigen
  Umgebungsvariablen für `shell_exec`.

## Gut zu wissen

- Nur Admins sehen und ändern Anbieter, Schlüssel und Standard-Modelle. Die Modell-Listen in den Auswahlfeldern
  sehen alle angemeldeten Nutzer.
- Die Schlüssel liegen unverschlüsselt in der Konfigurationsdatei des Servers (`llm.json` im Konfigurationsordner,
  standardmäßig `/etc/hydrahive2/llm.json`). Die Oberfläche zeigt sie nur als Punkte
  mit den letzten vier Zeichen, schickt Admins aber den vollen Wert an den Browser. Zeig diese Seite deshalb nie
  jemandem, dem du den Schlüssel nicht geben würdest.
- Ist kein nutzbares Standard-Modell eingerichtet, meldet der Hilfe-Assistent, dass noch keine KI eingerichtet ist.
- Den letzten Anbieter kannst du nicht löschen: Eine ganz leere Anbieterliste nimmt der Server nicht an.
- Warte nach dem Öffnen des Fensters, bis deine Anbieter in der Liste stehen, bevor du einen neuen hinzufügst.
- Der Weg zurück aus dem Modell-Catalog und der Knopf im Hilfe-Assistenten öffnen eine ältere Ansicht dieser Seite
  ohne Reiter. Die **Agenten-Templates** findest du nur im Admin-Fenster.
- Der Verbindungstest und der Test im Catalog kosten bei Bezahl-Anbietern einen winzigen Aufruf.
- Für sensible Daten kannst du ein lokales Modell über Ollama eintragen. Es läuft dann auf deinem Rechner.

## Typische Fehler

- **429 / rate_limit**: Du bist über dem Limit des Anbieters. Warten, oder im Template eine Failover-Stufe bei einem
  anderen Anbieter eintragen; dann wechselt HydraHive selbst.
- **401**: falscher oder abgelaufener Schlüssel. Schlüssel neu kopieren, ohne Leerzeichen.
- **Modellname nicht erkannt**: Wähle das Modell aus der Liste, statt es selbst zu tippen.

## Tipps

- **Vorgeschlagene Modelle nutzen** statt selbst zu tippen. Das verhindert Tippfehler in Modellnamen.
- **Auf die Kosten achten:** Große Modelle sind teurer als kleine. Wähle pro Aufgabe das passende, zum Beispiel ein
  kleines, schnelles Modell im Template **Klein & schnell**.
- **Abo statt Pay-per-Use:** Ein Abo (z. B. Claude Max oder ChatGPT Plus/Pro) spart bei intensiver Nutzung deutlich.

*Stand: HydraHive 2.0, 29.11.2026*
