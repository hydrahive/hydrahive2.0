# HydraHive-Browser-Erweiterung (Chrome)

Chrome-Erweiterung (Manifest V3) für die eigenen HydraHive-Server: Server-Liste selbst pflegen,
jeden Server mit einem Einmal-Code koppeln, Status sehen, Server mit einem Klick öffnen.

Reines JavaScript (ES-Module), **kein Build-Schritt, keine npm-Abhängigkeiten.**

**Stand (Etappe E1):** Server-Liste, Koppeln, Status, Öffnen. Link-Transfer, Familie und
Fernsteuerung folgen in späteren Etappen.

## Laden als „entpackte Erweiterung“

1. In Chrome `chrome://extensions` öffnen und oben rechts den **Entwicklermodus** einschalten.
2. **„Entpackte Erweiterung laden“** wählen und den Ordner `browser-extension/` dieses Repos
   auswählen (der Ordner, in dem `manifest.json` liegt).
3. Das HydraHive-Symbol in der Chrome-Symbolleiste anheften (Puzzle-Symbol → Stecknadel).

Die Erweiterungs-ID ist durch das Feld `key` im Manifest fest und ändert sich beim Neuladen nicht.

**Updates von Hand:** Neuen Stand des Repos holen, dann in `chrome://extensions` bei „HydraHive“
auf das Neuladen-Symbol klicken. Es gibt keinen automatischen Update-Kanal.

## Koppeln in drei Schritten

1. **Server eintragen:** Rechtsklick auf das Symbol → „Optionen“ (oder im Popup „Server verwalten
   und koppeln“). Adresse, Name und Beschreibung eingeben, „Hinzufügen“. Chrome fragt einmal, ob die
   Erweiterung auf diesen Server zugreifen darf – das ist nötig.
2. **Code erzeugen:** Im Cockpit des Servers unter „Profil → Browser koppeln“ einen Einmal-Code
   erzeugen. Er gilt nur kurz (Standard 10 Minuten) und nur einmal.
3. **Code einfügen:** In den Optionen beim Server den Code einfügen, Namen für diesen Browser
   prüfen, „Koppeln“. Danach zeigt der Server „Gekoppelt“, das Popup den Status mit Version.

## Sicherheit

- **Der Schlüssel liegt im Klartext in `chrome.storage.local`** auf diesem Rechner. Chrome bietet
  keinen besseren Ort. Er wird nie angezeigt, nie geloggt und nie in eine Adresse geschrieben,
  sondern nur im Header `Authorization: Bearer …` an den eigenen Server gesendet.
- **Kein Passwort, kein Vollzugriff:** Die Erweiterung speichert nie dein HydraHive-Passwort. Der
  Browser-Schlüssel (`hhb_…`) ist ein eigener Typ mit kleinen Rechten und gilt nur für wenige
  Routen, nicht für Admin- oder Tresor-Bereiche.
- **`chrome.storage.local`, nicht `sync`:** Schlüssel wandern nicht über das Google-Konto.
- **`http://` nur im privaten Netz:** `localhost`, 127.x, 10.x, 172.16–31.x, 192.168.x,
  Tailscale (100.64.0.0/10, `*.ts.net`) und `*.local`. Dort zeigt die Erweiterung einen Hinweis.
  Zu öffentlichen Adressen ist nur `https://` möglich.
- **Berechtigung je Server:** Die Erweiterung hat keine festen Host-Rechte. Beim Hinzufügen
  fragt Chrome pro Server, beim Entfernen wird die Berechtigung zurückgegeben.
- **Widerrufen:** Entfernst du den Browser im Cockpit unter „Profil → Browser koppeln“, ist der
  Schlüssel sofort gesperrt; die Erweiterung zeigt dann „Kopplung widerrufen“. „Kopplung lösen“ in
  den Optionen löscht nur den Schlüssel im Browser – den Eintrag im Cockpit bitte zusätzlich entfernen.
- **Status ehrlich:** Nur eine Absage des Servers (401) heißt „widerrufen“. Netzfehler,
  Zeitüberschreitung (5 s) und Serverfehler heißen „nicht erreichbar“.

## Aufbau

- `manifest.json` – Manifest V3, Berechtigung `storage`, Server-Rechte als `optional_host_permissions`.
- `src/address.js` – `normalize(eingabe)`: Adresse auf `origin`, `http` nur im privaten Netz.
- `src/servers.js` – `createStore(speicher)`: hinzufügen, ändern, entfernen, sortieren, Schlüssel setzen.
- `src/storage.js` – `chrome.storage.local` bzw. Speicher im Arbeitsspeicher für Tests.
- `src/api.js` – `pair()`: Code gegen Schlüssel tauschen (`POST /api/browser/pair`).
- `src/status.js` – `check()`: `online`, `unreachable`, `too_old`, `unpaired`, `revoked`.
- `src/messages.js`, `src/dom.js` – deutsche Texte, DOM-Helfer (nie `innerHTML`).
- `popup.html/.js`, `options.html/.js`, `styles.css` – Oberfläche.
- `tests/*.test.mjs` – `node:test`.

## Tests

```
cd browser-extension
node --test tests/*.test.mjs
```

Der Glob ist Absicht: Ab Node 21 durchsucht `node --test <Ordner>` den Ordner nicht mehr. Die
Oberfläche (Popup, Optionen) wird nicht automatisch geprüft, sondern von Hand in Chrome.
Das CI führt dieselben Tests im Job „Browser-Erweiterung (node)“ mit Node 20 aus.
