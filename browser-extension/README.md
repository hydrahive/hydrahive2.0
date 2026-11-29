# HydraHive-Browser-Erweiterung (Chrome)

Gerüst der Erweiterung (Etappe E1, Aufgabe 5). Manifest V3, reines JavaScript (ES-Module),
kein Build-Schritt, keine npm-Abhängigkeiten.

**Stand:** Adress-Prüfung (`src/address.js`), Server-Liste (`src/servers.js`) und Speicher
(`src/storage.js`) mit Tests. Popup, Optionen, Koppeln und Status folgen in Aufgabe 6; die
ausführliche Anleitung (Laden, Koppeln, Sicherheit) in Aufgabe 7.

## Tests

```
cd browser-extension
node --test
```

## Aufbau

- `manifest.json` – Manifest V3; Berechtigung `storage`; Server-Rechte werden je Server beim
  Hinzufügen angefordert (`optional_host_permissions`), nichts fest eingebaut.
- `src/address.js` – `normalize(eingabe)`: Adresse auf `origin` vereinheitlichen; `http://` nur zu
  privaten Adressen (localhost, 127/8, 10/8, 172.16/12, 192.168/16, 100.64/10, `*.ts.net`, `*.local`).
- `src/servers.js` – `createStore(speicher)`: hinzufügen, ändern, entfernen, sortieren, Schlüssel setzen.
- `src/storage.js` – `chrome.storage.local` (bewusst nicht `sync`) bzw. Speicher im Arbeitsspeicher für Tests.
- `tests/` – `node --test`.
