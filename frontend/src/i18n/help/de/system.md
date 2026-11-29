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

Der Reiter zeigt, wie dein HydraHive mit anderen Rechnern und Diensten verbunden ist. **AgentLink** sehen alle
Konten, die anderen Karten nur Admins. Hier stehen Adressen deines Servers und Netzes, zeige den Reiter deshalb nicht
öffentlich.

**AgentLink**. Die Karte zeigt, ob die Verbindung zu AgentLink steht, über das Agenten einander Aufträge geben können.
Die Anzeige lädt alle zehn Sekunden neu.

- Ist AgentLink nicht eingerichtet, steht dort **AgentLink nicht konfiguriert**. Der Hinweis nennt die Einstellung
  `HH_AGENTLINK_URL`. Du kannst sie im Fenster **Einstellungen** in der Gruppe **AgentLink** setzen.
- Sonst zeigt die Karte **verbunden** oder **getrennt** und die Zeilen **REST**, **WebSocket**, **Agent-ID** und
  **Handoff-Timeout**. **Letzter Connect** erscheint, sobald es einen gab. **Reconnects** und **Offene Handoffs**
  erscheinen nur, wenn die Zahl größer als null ist.
- **Bekannte Agents** (mit der Zahl dahinter) listet die Agenten, die AgentLink kennt, mit einem Punkt für online oder offline.
- Ist die Verbindung getrennt, zeigt die Karte die letzte Fehlermeldung. Admins sehen dann den Knopf **Verbinden**,
  der einen neuen Verbindungsversuch anstößt. Admins sehen außerdem **Dashboard öffnen**, wenn eine Adresse für das
  Dashboard eingerichtet ist.

**Tailscale**. Tailscale verbindet deinen Server sicher mit deinen anderen Geräten, ohne dass du Ports öffnest. Die
Karte lädt alle 15 Sekunden neu.

- Ist Tailscale nicht da, steht dort **Tailscale ist nicht installiert.** Mit **Tailscale installieren** startest du
  die Installation. Sie läuft über den Zusatz-Modul-Dienst, der Fortschritt erscheint als Protokoll. Dieselbe
  Installation findest du im Reiter **Erweiterungen**.
- Ist es installiert, aber nicht angemeldet, steht dort **Nicht verbunden**. Mit **Im Browser anmelden** holt
  HydraHive einen Anmeldelink. Du öffnest ihn und meldest dich mit deinem Tailscale-Konto an. Die Karte erkennt die
  Verbindung danach von selbst. Wer lieber einen Schlüssel nutzt, wählt **Mit Auth-Key verbinden**, fügt den Schlüssel
  ein und klickt auf **Verbinden**. Den Schlüssel erstellst du in der Tailscale-Verwaltung.
- Ist es verbunden (**Verbunden**), siehst du **IP**, **Hostname**, **DNS-Name**, **Tailnet**, **Version**, einen
  etwaigen **Exit-Node** und **Peers im Tailnet** (mit der Zahl dahinter) mit Online-Punkt. **IP kopieren** legt die IP in die
  Zwischenablage, **Admin-Konsole** öffnet die Tailscale-Verwaltung, **Abmelden** trennt den Server.
- **Neuen Node einladen**: **Auth-Key generieren** erzeugt einen Schlüssel für einen weiteren Server. Er gilt 24 Stunden
  und nur für ein einziges Mal. Dafür muss ein Tailscale-API-Key hinterlegt sein. Die Schaltfläche daneben zeigt
  **API-Key hinterlegt** oder **Kein API-Key hinterlegt** und klappt die Felder **Tailscale-API-Key** und **Tailnet**
  auf. **Speichern** prüft den Schlüssel bei Tailscale („Wird geprüft…“) und lehnt ihn ab, wenn Tailscale ihn nicht
  annimmt. Das Feld **Tailnet** lässt du auf `-`, dann gilt dein eigenes Tailnet.

**Netzwerk-Bridge (br0)**. Die Bridge gibt VMs und Containern eine Adresse im selben Netz wie dein Server. Steht dort
**nicht eingerichtet**, klickst du auf **Bridge einrichten**. Vor dem Start liest du die Rückfrage **Bridge jetzt
einrichten?**: „Setup ändert die netplan-Konfiguration und ruft `netplan apply` — die Netzwerk-Verbindung kann ~10
Sekunden unterbrochen sein. SSH-Sitzungen können kurz hängen, kommen aber wieder.“ Mit **Jetzt einrichten** geht es
los, das Protokoll läuft mit. HydraHive wartet höchstens drei Minuten. Danach steht „Bridge eingerichtet — VMs/Container
haben jetzt LAN-Zugriff.“ oder „Bridge-Setup fehlgeschlagen“. Eine eingerichtete Bridge zeigt Zustand und Adresse.

**SMB-Shares (Samba)**. Samba macht die Arbeitsbereiche deiner Projekte als Netzlaufwerk für Windows, Mac und Linux
erreichbar. Steht dort **nicht eingerichtet**, klickst du auf **Samba einrichten**. HydraHive legt dabei ein Passwort an
und richtet Samba ein (höchstens fünf Minuten). Danach steht dort **läuft** und „Samba läuft. Aktiviere pro Projekt in
den Settings den Toggle.“ Die Karte zeigt **Login** und **Passwort**, das Passwort zunächst als Punkte. Mit dem Auge
blendest du es ein, mit dem Kopieren-Knopf kopierst du es. Auch das Archiv lässt sich über Samba freigeben, siehe
Hilfe-Artikel „Archiv & Sicherung“.

### Erweiterungen

Der Reiter ist nur für Admins. Hier holst du Teile nach, die nicht zum Kern gehören.

**Zusatz-Module**. Die Karte listet **Container (incus)**, **Virtuelle Maschinen (QEMU/KVM)**, **Samba-Freigaben /
Dateifreigabe**, **WhatsApp-Bridge**, **Voice (Sprache rein/raus)** und **Tailscale**, jeweils mit einer
Kurzbeschreibung und dem Zustand **installiert**, **nicht installiert** oder **wird installiert**. Wie die Installation
abläuft, steht im Hilfe-Artikel „Admin-Cockpit“, Abschnitt „Zusatz-Module“. Kurz: **Installieren**, dann
**Jetzt installieren** bestätigen. Es kann immer nur eine Installation gleichzeitig laufen. Unter WSL und auf dem Mac
zeigt die Karte Hinweise, wenn ein Modul dort nicht geht.

**Lokale Bild-/Videogenerierung**. Damit erzeugt dein Server Bilder und Videos mit ComfyUI auf deiner eigenen
NVIDIA-Grafikkarte, ohne Cloud-Kosten. Die Karte zeigt **installiert** oder **nicht installiert** und darunter deine
Grafikkarte mit ihrem Grafikspeicher oder „Keine NVIDIA-Grafikkarte erkannt“.

- **Installieren** (mit der Größe des Downloads dahinter) lädt die Modelle herunter. Vorher fragt HydraHive „Jetzt installieren?“ und nennt
  Größe und freien Platz. Das kann eine Stunde oder länger dauern, HydraHive bleibt dabei normal nutzbar. Das Protokoll
  läuft mit. Danach stehen die lokalen Modelle bei Bild und Video zur Auswahl.
- Reicht deine Hardware nicht, ist der Knopf gesperrt und die Karte sagt warum: keine NVIDIA-Grafikkarte, zu wenig
  Grafikspeicher oder zu wenig freier Speicherplatz.
- **Entfernen** fragt „Lokale Bild-/Videogenerierung wirklich entfernen?“: „Container, Modelle (~… GB) und der Eintrag
  „Lokale GPU“ werden gelöscht. Standard-Modelle, die darauf zeigen, werden zurückgesetzt. Docker selbst bleibt.“ Mit
  **Endgültig entfernen** bestätigst du. Ein späteres Update installiert es nicht erneut.

### Sicherung

<!-- shot: /system | klick "Sicherung" | warte 1500 | name=system-sicherung -->
![Der Reiter Sicherung mit den Karten System-Backup und Server-Migration (Voll-Klon)](bilder/system-sicherung.webp)

Der Reiter ist nur für Admins. Beide Karten greifen tief in den Server ein.

**System-Backup**. „Komplettes Backup von Datenbank, Configs und User-Workspaces. Für Catastrophe-Recovery und
Server-Migration.“

- **Backup herunterladen** erstellt eine Datei `hydrahive2-system-<Datum>-<Uhrzeit>.tar.gz` und lädt sie in deinen
  Browser. Sie enthält die Datenbank, die Agenten, die Projekte samt Arbeitsbereichen, die Module, die Plugins, den
  WhatsApp-Stand und die Einstellungen des Servers. Weil die Einstellungen dazugehören, stehen auch die Schlüssel deiner
  KI-Anbieter in der Datei. Bewahre sie so sicher auf wie ein Passwort.
- Nicht enthalten sind die Platten von VMs und Containern, die Zertifikate des Servers, kurzlebige Auftragsdateien und
  das System-Archiv (siehe Hilfe-Artikel „Archiv & Sicherung“). Dateien, die HydraHive nicht lesen kann, überspringt es.
  Sie stehen dann in der Datei `skipped.json` im Backup.
- **Backup wiederherstellen** fragt nach einer `.tar.gz`-Datei und öffnet dann **System wiederherstellen?**:
  „Datei: … Aktueller Stand wird automatisch als Rollback gesichert. Service startet nach dem Restore neu.“ Mit
  **Wiederherstellen** geht es los, mit **Abbrechen** nicht.
- Der Ablauf: „Lade Backup hoch und prüfe Integrität…“. HydraHive prüft, ob die Datei ein System-Backup in einer
  bekannten Version ist und ob die Datenbank darin heil ist. Fällt die Prüfung durch, bleibt dein jetziger Stand
  unberührt. Sonst sichert HydraHive zuerst den jetzigen Stand in einer Rollback-Datei im Datenordner. Dann ersetzt es
  Agenten, Projekte, Arbeitsbereiche, Module, Plugins, WhatsApp-Stand, Einstellungen und Datenbank durch den Inhalt
  des Backups. Was nach dem Backup entstanden ist, fehlt danach, außer du holst es aus der Rollback-Datei.
  Zum Schluss startet der Dienst neu („Restore eingespielt — warte auf Service-Neustart…“). Am Ende steht „Restore
  abgeschlossen. Bitte neu einloggen.“ oder „Restore fehlgeschlagen.“
- Grenzen: Die Datei darf hochgeladen höchstens 2 GiB groß sein, entpackt höchstens 8 GiB und höchstens 100.000
  Dateien enthalten.

**Server-Migration (Voll-Klon)**. „Überträgt ALLE Daten per rsync auf einen frisch installierten HydraHive2-Server —
inklusive Projekte, Git-Repos, Workspaces, VMs und Plattenarchive. Inkrementell und wiederaufnehmbar.“

- **Server klonen** öffnet **Server-Migration (Voll-Klon)**. Zuerst liest du die Warnung: „Der Ziel-Server muss ein
  frisch installiertes HydraHive2 haben. ALLE Daten dort werden mit denen dieses Servers überschrieben. Der Ziel-Dienst
  wird während der Übertragung gestoppt und danach neu gestartet.“
- Du füllst **Ziel-Host / IP**, **SSH-Port**, **SSH-User**, **SSH-Passwort** und **Bandbreiten-Limit (KB/s, 0 = unbegrenzt)** aus und klickst auf **Klon starten**. Das Passwort wird nach dem Start sofort aus dem Formular
  gelöscht.
- Während der Übertragung steht dort „Übertragung läuft — das kann bei großen Datenmengen Stunden dauern…“ und das
  Protokoll läuft mit. Das Fenster lässt sich dann nicht schließen. Am Ende steht „Migration erfolgreich
  abgeschlossen. Der Ziel-Server ist ein 1:1-Klon.“ oder „Migration fehlgeschlagen — siehe Log.“
- Es läuft immer nur eine Migration („Es läuft bereits eine Migration.“). Ein ungültiger Ziel-Host oder SSH-User wird
  abgelehnt. Das Passwort legt HydraHive in einer nur für den Dienst lesbaren Datei ab. Es steht weder in der
  Prozessliste noch im Protokoll.
- Die Übertragung gleicht den Zielserver an diesen Server an und löscht dort Dateien, die es hier nicht gibt.
  Prüfe deshalb Host und Zugang genau.

## Gut zu wissen

- Konten ohne Adminrechte, die `/system` aufrufen, sehen das Fenster nur lesend: nur die Reiter **Überblick** und
  **Netzwerk**, im Netzwerk nur **AgentLink**, und keine Knöpfe **Einstellungen** und **Service neu starten**. Steht
  in der Adresse ein Reiter für Admins, öffnet sich stattdessen der **Überblick**. Beim Schließen geht es zum
  Dashboard.
- Auch die Kennzahlen und die **Pfade** sehen alle angemeldeten Konten. Zeig das Fenster deshalb nicht öffentlich.
- Schlägt das Laden der Zahlen fehl, bleibt das Fenster still und zeigt die alten Werte weiter.
- Systemupdates und der Weg zurück, wenn ein Update schiefgeht, stehen im Hilfe-Artikel „Admin-Cockpit“.

*Stand: HydraHive 2.0, 29.11.2026*
