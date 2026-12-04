# Modul-SDK-Importscan (Warnmodus)

Die Kern-CI scannt `hydrahive2-modules@main` nur mit `--warn-only`. Sie zeigt
Datei, Zeile und verfügbare SDK-Migrationshinweise im Job-Log. Neue, geänderte
oder verschwundene Importtreffer im Modul-Repo lassen diesen Schritt nicht
fehlschlagen. Die Scanner-Unit-Tests bleiben ein Pflichtschritt.

```bash
MODS=/pfad/zu/hydrahive2-modules
python3 scripts/ci/check_module_sdk_imports.py "$MODS" --ref refs/remotes/origin/main --warn-only
```

Der Scanner liest ausschließlich Git-Blobs aus dem angegebenen Repo. Für
Modul-Main immer `--ref refs/remotes/origin/main` angeben: `HEAD` und der lokale
Branch `main` können auf einem anderen Stand sein. Der Remote-Tracking-Ref muss
lokal bereits vorliegen. Der Scanner benötigt `node` und die vorhandene
TypeScript-Installation unter `frontend/node_modules/typescript` im Kern.
Bei einem separaten Kern-Worktree kann `--typescript` auf die vorhandene
Installation zeigen. Das Skript greift nicht aufs Netz zu und führt keinen
Modulcode aus. Bedienungs- oder Parserfehler liefern Exit 2; sie gelten nicht
als Importtreffer.

## Baseline vor SDK-Umstellungs-PRs prüfen

Führe vor einem SDK-Umstellungs-PR im Modul-Repo den Baseline-Check manuell aus.
Prüfe zuerst Modul-Main, um Abweichungen vor der Umstellung zu erkennen. Prüfe
danach den zu testenden Modul-Commit mit `--ref <Modul-PR-Commit>`:

```bash
python3 scripts/ci/check_module_sdk_imports.py "$MODS" --ref refs/remotes/origin/main
```

Ohne `--warn-only` führen neue Schlüssel, höhere Anzahlen und veraltete
Einträge zu Exit 1. Wenn ein Modul-PR einen Altimport entfernt, ist der
veraltete Baseline-Eintrag anschließend zu entfernen bzw. seine Anzahl zu
senken. Ein Dateiumzug erzeugt einen neuen Schlüssel; dabei den Import
migrieren.

## Baseline neu erzeugen

`module_sdk_imports.modules.json` bleibt für diese Etappe im Kern. Die
Erstaufnahme basiert auf `8cdec93a4d4ec3640ff8e56f1504567892e8ad12`.
Jeder Eintrag besteht aus `[Repo-Pfad, Importziel, importierte Namen, Importart,
Anzahl]` – ohne Zeilennummern. Zum Erzeugen einer neuen Fassung zunächst in eine
separate Datei außerhalb des Modul-Repos schreiben:

```bash
python3 scripts/ci/check_module_sdk_imports.py "$MODS" --ref refs/remotes/origin/main \
  --write-baseline /pfad/zu/module_sdk_imports.neu.json
```

Den Diff vor der Übernahme prüfen: Eine Neuerzeugung nimmt auch neue Treffer
auf und darf nicht dazu dienen, diese freizugeben. Zum Prüfen einer bereinigten
Fassung kann `--baseline <Datei>` verwendet werden; optional vergleicht
`--target-ref <Kern-Zielcommit>` sie zusätzlich mit der dort versionierten
Baseline und verbietet Wachstum.

Später soll der harte Baseline-Check in die Modul-CI des Modul-Repos wandern.
Diese Etappe entscheidet nicht über den Umzug und ändert das Modul-Repo nicht.
