# Benutzer

## Was ist das?

Hier verwaltest du, **wer sich bei HydraHive anmelden darf** — die Benutzerkonten
und ihre Rollen. Diesen Bereich sehen nur **Admins**. Zusätzlich verwaltest du
hier **API-Keys**: langlebige Tokens, mit denen externe Programme (z.B. ein
Skript oder ein MCP-Client) auf HydraHive zugreifen können, ohne sich per
Benutzername/Passwort einzuloggen.

## Die zwei Rollen

- **Admin** — darf alles: Benutzer anlegen/bearbeiten/löschen, System-
  Einstellungen, Module, VMs/Container usw.
- **Benutzer** — normaler Zugang zum Arbeiten (Chat, Projekte, …), aber ohne
  Verwaltungs- und System-Rechte. Geschützte Funktionen wie VMs, Container oder
  Geräte schalten gibt ein Admin unter **Freigaben** frei, einzeln oder über
  **Gruppen**.

## Schritt-für-Schritt

### Benutzer anlegen
1. **Neuer Benutzer** klicken.
2. **Benutzername** vergeben (nur Buchstaben, Ziffern, `_` und `-`), z.B. `alice`.
3. **Passwort** setzen.
4. **Rolle** wählen (Admin oder Benutzer).
5. Anlegen — der Benutzer kann sich jetzt anmelden.

### Passwort ändern
Beim Benutzer **Passwort ändern** wählen und ein neues vergeben. (Als Admin kannst
du das auch für andere tun.)

### Benutzer bearbeiten / löschen
Über die Aktionen am jeweiligen Eintrag. **Dich selbst kannst du nicht löschen** —
das verhindert, dass sich der letzte Admin aussperrt.

## API-Keys

Ein **API-Key** ist ein langlebiges Token für **maschinellen Zugriff** — z.B.
damit ein lokales Tool oder Skript die HydraHive-API nutzt, ohne interaktives
Login.

1. Einen Namen vergeben (z.B. `claude-code-local`) → **Key erzeugen**.
2. **Wichtig:** Der Key wird **nur einmal** angezeigt — sofort kopieren und sicher
   speichern. Danach ist er nicht mehr einsehbar.
3. Nicht mehr benötigte Keys **widerrufen** (löschen) — dann funktioniert das
   Token sofort nicht mehr.

## Browser-Erweiterung koppeln

Mit der HydraHive-Erweiterung für Chrome verwaltest du mehrere Server an einem
Ort. Gekoppelt wird im **Profil** unter **Browser koppeln**:

1. **Kopplungs-Code erzeugen** drücken. Der Code gilt nur **einmal** und nur
   wenige Minuten. Er wird nur einmal angezeigt.
2. In der Erweiterung den Server eintragen und den Code einfügen. Die Erweiterung
   holst du dir mit **Erweiterung herunterladen (ZIP)** direkt im selben
   Abschnitt. Entpacken, in Chrome unter „Erweiterungen“ den Entwicklermodus
   einschalten und **Entpackte Erweiterung laden** wählen. Das ZIP passt immer zur
   Version dieses Servers und enthält keine Zugangsdaten.
3. Danach steht der Browser unter **Gekoppelte Browser**, mit dem Namen, den du
   ihm gegeben hast, und der Zeit des letzten Zugriffs.

Die Erweiterung bekommt einen **eigenen Schlüssel**, nie dein Passwort. Er
reicht nur für die Erweiterung selbst, nicht für Einstellungen, Benutzer oder den
Tresor. Der Schlüssel liegt im Browser. Mit **Entfernen** sperrst du ihn sofort.
Verlierst du einen Rechner, entferne den Browser hier.

## Typische Fehler

- **„Benutzername existiert bereits"** — Name schon vergeben, einen anderen wählen.
- **„Du kannst dich nicht selbst löschen"** — Absicht; lösche dich über einen
  zweiten Admin-Account, falls wirklich nötig.
- **API-Key verloren** — Nicht wiederherstellbar; einen neuen erzeugen und den
  alten widerrufen.

## Unterschied: Benutzer-Login vs. API-Key vs. Credentials

- **Benutzer** — Menschen, die sich im Browser anmelden.
- **API-Key** — Programme, die HydraHive **von außen** ansprechen (kein Login).
- **Credentials** (eigener Bereich) — Zugänge, die HydraHive-Agenten **nach außen**
  brauchen (z.B. ein Token für eine fremde Webseite). Nicht verwechseln.

## Tipps

- **Sparsam mit Admin-Rechten**: Nur wer wirklich verwalten muss, braucht Admin.
- **Ein API-Key pro Zweck/Tool** — so kannst du einzelne widerrufen, ohne andere
  zu treffen.
- **Starke Passwörter** vergeben, besonders für Admin-Konten.
