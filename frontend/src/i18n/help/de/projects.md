# Projekt-Cockpit

## Was ist ein Projekt?

Ein Projekt ist ein abgegrenzter Arbeitskontext mit eigenem Workspace, Projektagent, Mitgliedern, Sessions und optionalen Git-, Server- und Netzwerkverbindungen. Der Projektagent arbeitet nur im zugehörigen Workspace.

## Orientierung

- **Mitte:** projektgebundener Chat
- **Links:** Projektwahl, Projektaktionen, Agenten, Git-Status und KI-Einstellungen
- **Rechts:** Git-Baum, Workspace-Dateien und Tasks

Das aktive Projekt wird serverseitig als Benutzerpräferenz gespeichert.

## Projekt auswählen und Aktionen finden

1. Links das Panel **Projekt** aufklappen.
2. Projekt in der Auswahl wählen.
3. Unter Beschreibung und Auswahl findest du die Projektaktionen.

Ist das Panel eingeklappt, sind auch die Aktionen verborgen. Sie stehen bewusst nicht in der globalen Topbar.

### Direkt sichtbar

- **+ Neues Projekt** — Projekt mit zugehörigem Projektagent anlegen
- **Bearbeiten** — Name, Beschreibung, Status und Notizen ändern; Projekt kontrolliert löschen

### Verwalten

- **Zugriff** — Members und Spezialisten verwalten
- **Server** — Server, VMs und Container zuweisen oder entfernen
- **Mounts** — SMB-/Netzwerkfreigaben erstellen und zuweisen
- **Git** — Repository initialisieren oder klonen, Commits, Remotes, Pull und Push
- **Integrationen** — Samba und Tool-Einschränkungen: MCP-Server-IDs und erlaubte Plugins schränken die Tools der Agenten in diesem Projekt ein (leer = keine Einschränkung, es kommen nie Tools hinzu)

### Auswerten

- **Statistiken** — Sessions, Nachrichten, Tokens und letzte Aktivität
- **Sessions** — vollständige Projekt-Sessionliste; Klick öffnet die Werkstatt
- **Audit** — Aktivitäten nach Aktion und Benutzer filtern

## Testcontainer für Agenten

Weist du dem Projekt unter **Server** einen Container zu, darf der Projekt-Agent dort selbst arbeiten: Befehle ausführen, Pakete installieren, Dateien hoch- und herunterladen, den Container starten und stoppen. Anlegen, Löschen und Umkonfigurieren laufen über die Oberfläche, nicht über den Agenten. Fragt der Agent, was er darf, nutzt er das Werkzeug **projekt_rechte**.

- Unter jedem zugewiesenen Container steht, ob Agenten ihn bedienen dürfen, und falls nicht, **warum** (zum Beispiel „privilegiert“, „Server-Ordner … ist eingehängt“, „Einstellung raw.apparmor“).
- Weist ein **HydraHive-Admin** einen Container zu, dürfen Agenten sofort hinein, ohne weiteren Klick. Container, die vor dem 11.12.2026 schon zugewiesen waren, bleiben freigegeben.
- Weist jemand anderes zu und die Prüfung findet etwas, ist der Container für Agenten gesperrt. Ein HydraHive-Admin kann ihn mit **Für Agenten freigeben** erlauben. Die Freigabe fällt weg, sobald der Container aus dem Projekt entfernt oder einem anderen zugewiesen wird.
- Portweiterleitungen (auch die der privaten Testseite) sind kein Grund für eine Sperre.
- Geschützte HydraHive-Container (zum Beispiel für Sprache oder Telefonie) sind für Agenten nie freigegeben.

## Testseite

Ein Projekt-Agent kann eine Webseite für dich starten, die du im Browser ausprobierst. Sag ihm zum Beispiel: „Bau mir eine Testinstallation, die ich ausprobieren kann.“

- Jedes Projekt hat einen eigenen Port für seine Testseite. Der Agent kennt ihn und startet den Webserver darauf.
- Im Panel **Projekt** links (und in den Projekt-Einstellungen) steht der Abschnitt **Testseite**. Dort siehst du „Testseite läuft“ oder „Noch keine Testseite gestartet“ und den Port.
- **Neu prüfen** schaut nach, ob die Seite inzwischen läuft.
- **Testseite öffnen** öffnet die Seite in einem neuen Tab. Der Knopf erscheint nur, wenn die Seite läuft.
- Beim ersten Öffnen fragt der Browser nach dem Zertifikat, wie bei HydraHive selbst.
- Pro Browser ist immer die zuletzt geöffnete Testseite aktiv. Öffnest du die Testseite eines anderen Projekts, zeigt der Tab danach dieses Projekt.
- Der Abschnitt zeigt getrennt, ob der Webserver antwortet und ob dein Browser von deiner Adresse aus hinkommt.
- Standard ist **privat**: Die Testseite ist nur aus dem Heimnetz, über Tailscale und am Rechner selbst erreichbar. Ein Admin kann unter **Einstellungen → Testseite** den Schalter **Testseite öffentlich zugänglich** einschalten. Dann geht es von jeder Adresse, wirkt sofort. Port 8445 muss dafür in der Firewall des Servers offen sein. Hinweis: „privat“ zählt auch den Bereich 100.64.0.0/10 (Tailscale) mit. Bei manchen Mobilfunk- und VPS-Anbietern liegen dort auch fremde Kunden.
- Nur Mitglieder des Projekts können die Testseite öffnen, auch im öffentlichen Modus. Wird der Zugriff entzogen, wirkt das spätestens nach 5 Sekunden.
- Klappt etwas nicht, zeigt die Testseite eine Seite mit dem Grund, zum Beispiel „Dieses Netz ist nicht zugelassen“, „Sitzung abgelaufen“ oder „Die Testseite antwortet nicht“.
- Der Agent installiert dafür nichts systemweit. Fehlt etwas, meldet er das.
- Läuft das Projekt im Container, gibt es die Testseite hier noch nicht.

## Globale Topbar

Die obere Leiste ist für globale Funktionen reserviert:

- Wechsel zwischen Projekte, Buddy, Media, Vault und Admin
- **Apps** öffnet alle für deine Rolle erlaubten Bereiche
- **Hilfe** öffnet diese kontextuelle Hilfe
- Das Benutzermenü öffnet Profil und Einstellungen oder meldet dich ab

Auf kleinen Displays erscheint die Navigation in einem rechten Drawer.

## Sicherheit

- Löschen und Entfernen verlangen eine Bestätigung.
- Git-Tokens werden nicht angezeigt.
- Ein vorhandener LLM-Projekt-Key wird nicht in das Formular geladen; er kann ersetzt oder explizit entfernt werden.
- Das Samba-Passwort wird im Project-Cockpit weder angezeigt noch kopiert.
- Member sehen nur Projekte, auf die sie Zugriff haben; Admins sehen alle.

## Typische Probleme

- **Projektaktionen fehlen:** Panel **Projekt** links aufklappen.
- **User kann nicht hinzugefügt werden:** Der Account muss zuerst in der Benutzerverwaltung existieren.
- **Pull/Push deaktiviert:** Repository benötigt ein Remote; Push ist ohne ausstehende Commits deaktiviert.
- **„Testseite öffnen“ fehlt:** Die Seite läuft noch nicht. Den Agenten bitten, sie zu starten, dann **Neu prüfen**.
- **„Dieses Netz ist nicht zugelassen“:** Du bist nicht im Heimnetz oder Tailscale und die Testseite steht auf privat. Über Tailscale öffnen oder einen Admin bitten, sie öffentlich zu schalten.
- **„Link ist abgelaufen“ oder „Sitzung abgelaufen“:** Im Projekt noch einmal **Testseite öffnen** klicken. Der Link gilt 60 Sekunden.
- **Neuer Tab bleibt leer oder wird blockiert:** Pop-ups für HydraHive erlauben und noch einmal klicken.
- **Mount oder Server fehlt:** Nur verfügbare und für dich erlaubte Ressourcen werden angeboten.
- **Agent sagt, er darf nicht in den Container:** Unter **Server** steht beim Container der Grund. Als Admin **Für Agenten freigeben** klicken.

## Tipp

Nutze pro größerem Vorhaben ein eigenes Projekt. So bleiben Workspace, Agent, Sessions, Git-Verlauf und Zugriffsrechte sauber getrennt.
