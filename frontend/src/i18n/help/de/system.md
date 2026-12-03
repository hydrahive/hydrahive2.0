# System

## Was ist das?

Der System-Tab ist deine **Diagnose-Zentrale**. Hier siehst du auf einen Blick ob alles läuft, wie viele Ressourcen genutzt werden, und wo Daten liegen. Refresht alle 10 Sekunden automatisch.

<!-- shot: /system | warte 1500 | name=system-ueberblick -->
![Der System-Status mit Health-Checks, Kennzahlen und Pfaden](bilder/system-ueberblick.webp)

## Was kann ich hier tun?

- **Health-Status** prüfen — DB, LLM, Workspaces, Disk
- **Live-Stats** beobachten — Agents, Projekte, Sessions, Messages, Tool-Calls, DB-Größe
- **Pfade einsehen** — wo liegt Data, Config, DB
- **Uptime tracken** — seit wann läuft das Backend

## Wichtige Begriffe

- **Health-Check** — automatischer Test pro Service. Grün = OK, Rot = Problem.
- **Compactions** — Anzahl der durchgeführten Session-Compactions
- **Tool-Calls Success-Rate** — wie viele Tool-Aufrufe erfolgreich waren

## Health-Checks im Detail

| Check | Was wird geprüft | Was tun bei Rot |
|---|---|---|
| **DB** | SQLite-Datei lesbar/schreibbar | Disk-Space prüfen, Datei-Permissions |
| **LLM** | LLM-Config existiert + Default-Modell + Provider | LLM-Tab → Config setzen |
| **Workspaces** | `data/workspaces/` schreibbar | Permissions prüfen, Disk-Space |
| **Disk** | >5% Speicher frei | Aufräumen oder größere Disk |

## Schritt-für-Schritt

### Wenn etwas nicht funktioniert

1. **System-Tab** öffnen
2. Health-Bar oben prüfen — alle 4 grün?
3. Falls Rot: Detail-Text gibt Hinweis
4. Backend-Log prüfen: `tail -f /tmp/hh2-backend.log`
5. Falls weiterhin Probleme → Backend neu starten via `dev-start.sh`

### Zusatzmodelle laden

Im Reiter **Erweiterungen** zeigt die Karte der lokalen Bild- und Videoerzeugung (sobald sie installiert ist) die Liste **Zusatzmodelle**, zum Beispiel Hunyuan3D 2.1 für die 3D-Werkstatt. Zu jedem Modell stehen Größe und Lizenztext. Setze das Häkchen **Lizenz gelesen** und klicke **Laden**. Nach der Bestätigung der Größe lädt HydraHive genau dieses Modell und prüft die Prüfsumme. Ohne deinen Klick wird nichts heruntergeladen. Nur Admins können das.

### Blender für 3D und Rendern einschalten

Im Reiter **Erweiterungen** gibt es die Karte **3D / Blender**. Damit können Agenten 3D-Szenen bauen und Bilder rendern, ganz ohne Oberfläche und ohne Cloud. Die Karte zeigt deine Grafikkarte und ob die Installation möglich ist.

- **Voraussetzung:** eine NVIDIA-Grafikkarte mit mindestens 5 GB Grafikspeicher und rund 6 GB freiem Platz. Sonst ist der Knopf **gesperrt**, und die Karte nennt den Grund. Bei wenig Grafikspeicher können große Szenen trotzdem scheitern.
- **Installieren:** Klicke **Installieren** und bestätige. HydraHive lädt Blender 4.5 LTS von blender.org (etwa 380 MB), prüft die Prüfsumme und startet es einmal zur Probe. Das Log läuft mit.
- **Danach:** Agenten mit dem Bereich „Bilder, Musik, Video“ haben das Werkzeug `blender_run`. Es läuft in einer Sandbox ohne Netz und schreibt nur in den Workspace des Agenten.
- **Eine Grafikkarte für beides:** Blender und die lokale Bild-/Videogenerierung (ComfyUI) laufen nie gleichzeitig. Ein Render wartet, bis der andere Job fertig ist.
- **Entfernen:** Klicke **Entfernen**. Das Programm wird gelöscht, und Updates installieren es nicht erneut. Solange es eingeschaltet ist, hält das Update es aktuell. Nur Admins können das.

### Speicher-Verbrauch im Auge behalten

- **DB-Größe** — wächst mit jeder Message. Bei mehreren Tausend Messages langsam (DB-VACUUM kommt später).
- **Tool-Calls** — bei vielen Tool-Calls hilft Compaction (Chat → Compact-Button)

## Typische Fehler

- **DB rot mit `disk full`** — Disk voll, Platz schaffen
- **LLM rot mit `Kein Default-Model`** — LLM-Tab → Modell auswählen, speichern
- **Workspaces rot mit `Verzeichnis fehlt`** — Backend hat ohne Schreibrechte gestartet, mit korrekten ENV-Vars neu starten

## Tipps

- **Ältere Sessions löschen** wenn sie nicht mehr gebraucht werden — schrumpft die DB
- **System-Tab als erste Anlaufstelle** bei Problemen — meist ist die Antwort dort sichtbar
- **Auto-Refresh ausnutzen** — mehrere Browser-Tabs auf System öffnen tracked nichts zusätzlich, ein Tab reicht
