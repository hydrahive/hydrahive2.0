# System – ob dein HydraHive gesund ist und wo du den Server verwaltest

Das Fenster **System-Status** zeigt dir auf einen Blick, ob HydraHive läuft, wie viel darin steckt und wo die Daten
liegen. Dazu kommen Prüfungen der Agenten-Werkzeuge, Einstellungen, Netzwerk, Erweiterungen und Sicherung. Es ist
vor allem für Admins gedacht. Andere Konten sehen nur einen Teil.

<!-- shot: /system | warte 1500 | name=system-ueberblick -->
![Das Fenster System-Status mit dem Reiter Überblick: Prüfungen, Kennzahlen und Pfade](bilder/system-ueberblick.webp)

## So startest du

1. Melde dich als Admin an und öffne **Admin**.
2. Klicke im Kasten **Verwaltung** auf **System**. Es öffnet sich das Fenster **System-Status**. Rufst du als Admin die
   Adresse `/system` auf, landest du am selben Ort.
3. Du siehst oben die Reiter **Überblick**, **Harness**, **Netzwerk**, **Erweiterungen** und **Sicherung**. Du startest
   im Reiter **Überblick**.
4. Rechts oben stehen die Knöpfe **Einstellungen** und **Service neu starten**.

Auf der Admin-Startseite zeigt auch der Kasten **Zustand** die Prüfungen. Ein Klick darauf öffnet dieses Fenster.

## Was du damit machen kannst

### Überblick

Unter dem Titel steht „Auto-Refresh alle 10s“ und seit wann HydraHive läuft. Die Zahlen laden sich alle zehn Sekunden
von selbst neu. Du musst die Seite nicht aktualisieren. Hat der Reiter **Überblick** einen kleinen Punkt, ist
mindestens eine Prüfung rot.

Die Prüfungen: Jede Prüfung ist eine Karte, grün (in Ordnung) oder rot (Problem) mit einer kurzen Angabe darunter:

- **DB**: Kann HydraHive in seiner Datenbank lesen und schreiben? Bei Erfolg steht dort „lesbar/schreibbar“, bei einem
  Fehler die Fehlermeldung.
- **LLM**: Ist ein Anbieter mit einem Standard-Modell eingerichtet? Rot heißt „Keine Config“, „Kein Default-Model“
  oder „Keine Provider“. Grün zeigt das Standard-Modell und die Zahl der Provider. Einrichten kannst du das im Fenster
  **LLM-Konfiguration**, siehe Hilfe-Artikel „LLM und Modelle“.
- **Workspaces**: Gibt es den Ordner für die Arbeitsbereiche, und darf HydraHive hineinschreiben? Rot und
  „Verzeichnis fehlt“ heißt, der Ordner ist nicht da.
- **Disk**: Wie viel Platz ist noch frei? Die Karte zeigt „GB frei“ und den Anteil in Prozent. Sie wird rot, sobald
  nur noch fünf Prozent oder weniger frei sind.
- **System**: Offene Updates des Betriebssystems und ob der Rechner neu starten muss. Diese Karte gibt es nur auf
  Rechnern mit `apt`, also nicht auf dem Mac. Was dahintersteckt, steht im Hilfe-Artikel „Admin-Cockpit“, Abschnitt
  „Updates“.

Die Kennzahlen: Darunter stehen acht Kacheln:

- **Agents**: Wie viele Agenten es gibt, aufgeteilt nach Master, Projekt und Spezialist.
- **Projekte**: Wie viele Projekte es gibt, davon „aktiv“.
- **Sessions**: Wie viele Gespräche es gibt, davon „aktiv“.
- **Messages**: Wie viele Nachrichten gespeichert sind, dazu die Zahl der Compactions, also der
  Zusammenfassungen langer Gespräche.
- **Tool-Calls**: Wie oft Agenten ein Werkzeug aufgerufen haben, dazu der Anteil der erfolgreichen Aufrufe in Prozent.
  Gab es noch keinen Aufruf, steht dort 0 %.
- **DB-Größe**: Die Größe der Datenbankdatei `sessions.db`.
- **Python** und **Version**: Die Python-Version des Servers (mit dem Betriebssystem darunter) und die Versionsnummer,
  die HydraHive meldet.

Der Kasten **Pfade** zeigt, wo HydraHive seine Daten (**Data**), seine Einstellungen (**Config**) und die
Datenbank (**DB**) ablegt.

### Harness

<!-- shot: /system | klick "Harness" | warte 2500 | name=system-harness -->
![Der Reiter Harness mit Gesamtnote, fünf Bereichen und den wichtigsten Verbesserungen](bilder/system-harness.webp)

Der Reiter **Harness** (nur für Admins) prüft, wie sauber deine Agenten eingerichtet sind: Anweisungen, Werkzeuge,
Zustand, Überprüfung und Lebenszyklus. Er liest nur und ändert nichts. Die Zahlen sind Warnregeln mit festen
Schwellen. Sie eignen sich zum Vergleich über die Zeit und nicht als absolute Schulnote.

Oben wählst du den Zeitraum: **24 h**, **7 d** oder **30 d**. Voreingestellt sind sieben Tage. Der runde Pfeil daneben
lädt neu. Darunter steht:

- **Gesamt**: Die Gesamtnote von 0 bis 100.
- Fünf Karten für die Bereiche **Instructions**, **Tools / Environment**, **State**, **Verification** und
  **Scope / Lifecycle**. Jeder Bereich beginnt bei 100, jeder Befund zieht Punkte ab. Die Gesamtnote ist der
  Durchschnitt der fünf Werte. Unter jeder Karte steht, wie viele Befunde es gab.
- Die Farbe der Zahl: ab 80 grün, ab 60 gelb, darunter rot.
- **Priorisierte Verbesserungen**: Die höchstens drei Befunde mit den meisten Abzugspunkten, mit Empfehlung und der
  Angabe, was gemessen wurde (Ist) und was angestrebt wird (Ziel). Gibt es keine, steht dort „Keine priorisierten
  Befunde in diesem Zeitraum.“
- **Häufigste Tool-Fehlerursachen**: Eine Tabelle mit **Anzahl**, **Anteil**, **Werkzeug** und **Ursache**, höchstens
  zehn Zeilen. Pfade, Adressen, IDs und Zahlen in den Meldungen sind unkenntlich gemacht, damit gleiche Ursachen
  zusammenfallen. Die Zeile darüber unterscheidet echte Fehler von Aufrufen, die noch laufen oder beim Neustart
  abgebrochen wurden, und von solchen, die du selbst gestoppt hast. Die letzten beiden zählen nicht als Fehler.
- **Agent-Ausreißer nach Tool-Schema-Größe**: Die zehn Agenten, deren Werkzeugbeschreibungen am meisten Platz
  brauchen, mit Typ, Zahl der Werkzeuge und Skills.

Ganz unten stehen Hinweise zur Berechnung.

### Einstellungen und Neustart

Die beiden Knöpfe rechts oben gibt es nur für Admins.

**Einstellungen** öffnet das Fenster **Einstellungen** (kleine Schrift darüber: **Admin · System**). Dort stellst du
Einstellungen für Anbindungen wie Mail oder Discord ein, ohne dich auf dem Server anzumelden. Es gibt einen Reiter je Gruppe, zum Beispiel
**Websuche**, **Mail** oder **AgentLink**. Hinter dem Namen steht, wie viele Einstellungen die Gruppe hat.

- Ein Schalter speichert sofort. Ein Textfeld speichert, wenn du es verlässt und etwas geändert hast.
- Schlüssel und Kennwörter zeigt das Fenster nie an. Ist einer gesetzt, steht im Feld **•••••••• (gesetzt)**.
- Das Schild **GUI** zeigt, dass du den Wert hier gesetzt hast und er nicht aus der Server-Einrichtung stammt.
- Klappt das Speichern nicht, erscheint **Fehler beim Speichern**, und der Reiter bekommt einen Punkt.
- Die SearXNG-URL gilt sofort. Mail, Discord und AgentLink wirken erst nach einem Neustart.

Die Gruppen und zwei besondere Einstellungen erklärt der Hilfe-Artikel „Admin-Cockpit“, Abschnitt „Einstellungen“.

**Service neu starten** öffnet eine Rückfrage: **Service-Neustart**, „Backend jetzt neu starten?“. Du liest dort, dass
frisch installierte oder entfernte Plugins danach voll wirksam sind und dass das Backend für etwa fünf bis zehn
Sekunden nicht erreichbar ist. Mit **Neustarten** geht es los, mit **Schließen** brichst du ab.

1. HydraHive meldet „Restart wird gestartet…“ und dann „Backend startet neu…“.
2. Die Seite fragt alle anderthalb Sekunden nach, ob das Backend wieder antwortet. Sie wartet dafür höchstens eine
   Minute.
3. Antwortet es wieder, steht dort „Service läuft wieder.“ Sonst erscheint „Restart fehlgeschlagen:“ mit einem Grund.

Es geht höchstens ein Neustart pro Minute. Klickst du früher noch einmal, kommt eine Meldung, wie viele Sekunden du
noch warten musst.

### Netzwerk

Hier stehen **AgentLink** für alle sowie **Tailscale**, **Netzwerk-Bridge (br0)** und **SMB-Shares (Samba)** für Admins.
<!-- ETAPPE2 -->

### Erweiterungen

Hier stehen **Zusatz-Module** zum Nachinstallieren und **Lokale Bild-/Videogenerierung**, beides nur für Admins.
<!-- ETAPPE2 -->

### Sicherung

Hier stehen **System-Backup** und **Server-Migration (Voll-Klon)**, beides nur für Admins.
<!-- ETAPPE2 -->

## Gut zu wissen

- Konten ohne Adminrechte, die `/system` aufrufen, sehen das Fenster nur lesend: nur die Reiter **Überblick** und
  **Netzwerk**, im Netzwerk nur **AgentLink**, und keine Knöpfe **Einstellungen** und **Service neu starten**. Steht
  in der Adresse ein Reiter für Admins, öffnet sich stattdessen der **Überblick**. Beim Schließen geht es zum
  Dashboard.
- Auch die Kennzahlen und die **Pfade** sehen alle angemeldeten Konten. Zeig das Fenster deshalb nicht öffentlich.
- Schlägt das Laden der Zahlen fehl, bleibt das Fenster still und zeigt die alten Werte weiter.
- Systemupdates und der Weg zurück, wenn ein Update schiefgeht, stehen im Hilfe-Artikel „Admin-Cockpit“.

*Stand: HydraHive 2.0, 29.11.2026*
