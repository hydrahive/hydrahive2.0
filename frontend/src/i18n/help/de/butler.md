# Butler – Automationen ohne Programmieren

Der **Butler** führt Regeln für dich aus: „Wenn etwas passiert und eine Bedingung stimmt, dann tu etwas.“ Du baust
eine solche Regel, einen **Flow**, auf einer Fläche aus Bausteinen zusammen – wie ein Flussdiagramm, ganz ohne Code.
So lassen sich zum Beispiel eingehende Nachrichten automatisch beantworten oder Aufgaben zu festen Zeiten starten.

<!-- shot: /butler | warte 1500 | name=butler-start -->
![Der Butler mit Kopfzeile, Knoten-Palette links und leerer Fläche](bilder/butler-start.webp)

## So startest du

1. Öffne im Menü **Butler**. Du siehst oben die Kopfzeile, links die **Knoten-Palette** und in der Mitte die Fläche.
   Der Flow heißt zunächst **Neuer Flow**.
2. Ziehe aus der Gruppe **Trigger** einen Baustein auf die Fläche, zum Beispiel **Nachricht empfangen**. Er ist der
   Auslöser.
3. Öffne die Gruppe **Aktionen** und ziehe zum Beispiel **Feste Antwort** daneben.
4. Verbinde beide: Ziehe vom runden Anschluss rechts am Trigger zum Anschluss links an der Aktion.
5. Klicke einen Baustein an. Rechts erscheint das Feld **Eigenschaften**; dort stellst du ihn ein, bei **Feste
   Antwort** zum Beispiel den **Antworttext**. Ein Klick auf die leere Fläche schließt das Feld wieder.
6. Gib dem Flow einen Namen und klicke **Speichern**. Oben erscheint kurz die Meldung „Gespeichert“.
7. Teste mit **Probelauf** (siehe unten) und prüfe, ob **Aktiv** oder **Inaktiv** eingestellt ist.

Achtung: Ein neuer Flow steht beim Speichern schon auf **Aktiv** und läuft dann sofort mit. Willst du ihn erst
testen, klicke vor dem ersten Speichern auf **Aktiv**, damit dort **Inaktiv** steht.

## Was du damit machen kannst

### Kopfzeile

- **Flow-Auswahl:** Die Liste enthält deine Flows und oben **Neuen Flow erstellen**. Flows, die ausgeschaltet sind,
  tragen den Zusatz „Inaktiv“. Wurde der Butler aus einem Projekt geöffnet, zeigt die Liste nur Flows dieses Projekts
  und Flows ohne Projekt; die Projekt-ID steht als Marke daneben.
- Das Namensfeld trägt den Namen des Flows.
- **Aktiv** / **Inaktiv** schaltet den Flow ein oder aus. Bei einem gespeicherten Flow wird der Zustand sofort
  gespeichert – einschließlich der Änderungen, die gerade auf der Fläche stehen.
- **Neu** beginnt einen leeren Flow.
- **Speichern** legt den Flow an oder überschreibt ihn.
- **Probelauf** und der rote Papierkorb erscheinen erst, wenn ein gespeicherter Flow ausgewählt ist. Der Papierkorb
  löscht den Flow nach einer Rückfrage.

### Knoten-Palette

Links liegen die Bausteine in drei Gruppen, die du mit einem Klick auf den Gruppennamen auf- und zuklappst. Beim
Öffnen ist nur **Trigger** aufgeklappt. Bausteine ziehst du mit der Maus auf die Fläche. Kommen Module hinzu, die
eigene Bausteine mitbringen, erscheint zusätzlich die Gruppe **Module**.

<!-- shot: /butler | klick-enthaelt "BEDINGUNGEN" | klick-enthaelt "AKTIONEN" | warte 800 | name=butler-palette -->
![Die Palette mit aufgeklappten Gruppen Trigger, Bedingungen und Aktionen; nicht verfügbare Aktionen sind grau mit der Marke bald](bilder/butler-palette.webp)

Ein Flow liest sich von links nach rechts: **Trigger** → **Bedingungen** → **Aktionen**. Ein Flow hat einen Trigger;
sind es mehrere, wertet der Butler nur den ersten aus. Hängen an einem Anschluss mehrere Ziele, laufen alle nacheinander.

### Trigger – der Auslöser

- **Nachricht empfangen** – eine Nachricht kommt über einen angebundenen Kanal bei dir an. Im Feld **Kanal** wählst du
  **Alle Kanaele**, **WhatsApp**, **Discord** oder **E-Mail**. Der Baustein reagiert nur auf Nachrichten aus dem
  gewählten Kanal.
- **Webhook empfangen** – ein anderer Dienst ruft eine Adresse auf. Die Adresse steht im Feld **Webhook-URL**, ein
  Klick auf das Kopiersymbol („URL kopieren“) legt sie in die Zwischenablage. Mehr dazu im Abschnitt Webhook.
- **Heartbeat-Task** – startet, wenn eine Intervallaufgabe läuft, deren **Ausführung** auf **Butler-Event** steht.
  Mit **Agent** (**Alle Agenten** oder ein bestimmter) und **ID der Intervallaufgabe (optional)** grenzt du ein, auf
  welche Aufgabe der Flow reagiert; leer heißt: auf jede.
- **Zeitplan (Cron)** – startet zu festen Zeiten. Im Feld **Cron-Ausdruck** stehen fünf Angaben: Minute, Stunde,
  Tag, Monat, Wochentag, zum Beispiel `0 8 * * *` für täglich um 8 Uhr. Die Zeiten gelten in UTC (MEZ = UTC+1,
  MESZ = UTC+2).

### Bedingungen – die Filter

Jede Bedingung hat zwei Ausgänge: **Ja** (grün, oben) und **Nein** (rot, unten). Was am **Ja**-Ausgang hängt, läuft
nur, wenn die Bedingung stimmt; am **Nein**-Ausgang hängst du an, was sonst passieren soll. Hängt am passenden
Ausgang nichts, endet der Flow dort.

- **Zeitfenster** – **Von** und **Bis** als Uhrzeit. Nachtschichten wie 22:00–06:00 gehen auch. Maßgeblich ist die
  Uhrzeit des Servers.
- **Wochentag** – wähle unter **Tage** die Tage (Mo bis So) aus, an denen der Flow weiterlaufen soll.
- **Nachricht enthaelt** – prüft, ob der Text das **Schluesselwort** enthält. Groß- und Kleinschreibung ist egal; ohne
  Schlüsselwort trifft die Bedingung nie zu.
- **Regex-Treffer** – prüft den Text mit einem **Regulärer Ausdruck**. Groß- und Kleinschreibung zählt. Ein leerer
  oder fehlerhafter Ausdruck trifft nie zu.
- **Payload-Feld enthaelt** – schaut in die Daten, die mit einem Webhook mitgeschickt wurden: bei **Feld
  (Punkt-Notation)** gibst du den Pfad an (etwa `pull_request.title`), bei **Wert enthaelt** den gesuchten Text.
  Groß- und Kleinschreibung wird ignoriert.

### Aktionen – was passieren soll

- **Agent antwortet** – ein Agent übernimmt die Nachricht. Wähle ihn im Feld **Agent**. Ist kein Agent gewählt,
  tut die Aktion nichts, und die Nachricht geht den normalen Weg.
- **Agent antwortet (gefuehrt)** – wie oben, mit zusätzlicher **Anweisung**, die dem Agenten für diese Antwort als
  Vorgabe mitgegeben wird.
- **Feste Antwort** – schickt immer denselben **Antworttext** über den Kanal zurück, aus dem die Nachricht kam.
- **Weiterleiten** – gibt die Nachricht an den gewählten **Agent** weiter; es verhält sich wie **Agent antwortet**.
- **Ignorieren** – die Nachricht bleibt unbeantwortet und wird nicht an den Standard-Agenten gegeben.
- **In Warteschlange** – verhält sich derzeit wie **Ignorieren**. Nach beiden endet der Flow.
- **HTTP POST** – ruft eine **Ziel-URL** auf und schickt den **Body (JSON)** mit. Im Body kannst du Platzhalter wie
  `{{event.message_text}}` (Text der Nachricht) oder `{{event.payload.feld}}` (Feld aus dem Webhook) verwenden. Adressen
  im eigenen Netz und interne Adressen lehnt HydraHive ab.

Mit der Marke **bald** sind **E-Mail senden**, **Git-Issue erstellen**, **Git-Kommentar** und **Discord-Nachricht**
gekennzeichnet. Sie sind grau, lassen sich nicht auf die Fläche ziehen und tun noch nichts. Steckt so ein Baustein
in einem Flow, verweigert **Speichern** mit einem Hinweis, bis du ihn mit **Knoten entfernen** (unten im Feld
**Eigenschaften**) herausnimmst.

### Wann ein Flow läuft

Nur **Aktive** Flows laufen. Ob und wann, hängt vom Trigger ab:

- **Nachricht empfangen:** Beim Eingang einer Nachricht über einen angebundenen Kanal prüft der Butler deine aktiven
  Flows. Die erste Aktion, die eine Antwort liefert oder die Standardbehandlung stoppt, gewinnt; die übrigen Flows
  ändern daran nichts.
- **Zeitplan (Cron):** Der Butler prüft einmal pro Minute, ob ein Zeitpunkt fällig ist. Läuft der Flow noch vom letzten
  Mal, wird der neue Lauf übersprungen. Ein Lauf bricht nach 15 Minuten ab.
- **Heartbeat-Task:** Der Flow startet, wenn die passende Intervallaufgabe im Modus **Butler-Event** läuft.
- **Webhook empfangen:** siehe nächster Abschnitt.

### Webhook

Die **Webhook-URL** gibt es nur, wenn du den Butler aus dem Projekt-Cockpit öffnest. Sonst steht im Feld: „Dieser
Trigger braucht ein Projekt. Öffne den Butler aus dem Projekt-Cockpit, dann steht hier die Webhook-URL.“

- Der Aufruf muss das Geheimwort des Projekts im Header `X-Webhook-Secret` mitschicken. Es steht im Projekt-Cockpit
  unter **Integrationen**. Ohne Header antwortet HydraHive mit 401, mit falschem Geheimwort mit 403. Hat ein
  Projekt kein Geheimwort, wird der Aufruf ebenfalls abgelehnt.
- Ein Aufruf startet alle aktiven Flows dieses Projekts mit Trigger **Webhook empfangen**. Gemeint sind Flows, die du
  im Projekt-Cockpit angelegt hast und die Mitgliedern des Projekts gehören. Andere Flows bleiben unberührt.
- Die mitgeschickten Daten stehen den Bausteinen zur Verfügung, etwa in **Payload-Feld enthaelt**.

### Probelauf

**Probelauf** spielt den gespeicherten Flow mit einem Test-Ereignis durch, ohne etwas auszuführen. Das Ereignis passt
zum Trigger auf der Fläche; bei **Nachricht empfangen** ist es eine Nachricht mit dem Text „test“.

- „Probelauf: Trigger trifft zu …“ heißt: Der Auslöser hat auf das Test-Ereignis reagiert und der Flow wäre
  durchgelaufen.
- „Probelauf: Trigger trifft nicht zu“ heißt: Er hat nicht reagiert.
- Bedingungen werden dabei wirklich geprüft – **Zeitfenster** mit der aktuellen Uhrzeit, Textbedingungen bei Nachrichten mit dem Text
  „test“. Aktionen werden nicht ausgeführt.
- Der Probelauf nutzt den **gespeicherten** Stand. Speichere vorher, sonst testest du die alte Fassung.
- Er funktioniert auch bei einem Flow, der auf **Inaktiv** steht.

## Gut zu wissen

- Im Namen eines Flows sind nur Buchstaben von A bis Z (ohne Umlaute), Ziffern, Leerzeichen, `-` und `_` erlaubt,
  höchstens 80 Zeichen. Sonst meldet **Speichern** einen Fehler.
- Die Zahl in der Meldung „… Aktion(en) würden ausführen“ ist derzeit immer 0. Verlass dich auf „Trigger trifft zu“.
- In der Flow-Auswahl sehen Nutzer nur ihre eigenen Flows, Admins sehen alle. Ein Flow, den du aus dem
  Projekt-Cockpit heraus neu anlegst, gehört zu diesem Projekt; nur solche Flows reagieren auf den Webhook des Projekts.
- Mehrere kleine Flows sind übersichtlicher als ein großer, und du schaltest jeden einzeln ein und aus.
- Beispiel aus dem Handbuch: Der Flow „Turmwache“ löst bei einer Nachricht aus dem Wald aus und antwortet mit einer
  festen Antwort. Er steht auf **Inaktiv**, tut also nichts, bis jemand ihn einschaltet.

*Stand: HydraHive 2.0, 29.11.2026*
