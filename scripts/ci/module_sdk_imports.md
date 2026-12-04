# Modul-SDK-Importscan (Warnmodus)

```bash
python3 scripts/ci/check_module_sdk_imports.py /pfad/zu/hydrahive2-modules
```

Der Scan liest ausschließlich Git-Blobs aus dem angegebenen Repo, standardmäßig
`HEAD`; `--ref origin/main` wählt einen **bereits lokal vorhandenen** Modul-Ref.
Das Skript benutzt `node` und die vorhandene TypeScript-Installation unter
`frontend/node_modules/typescript` im Kern. Bei einem separaten Kern-Worktree
kann `--typescript /pfad/zu/frontend/node_modules/typescript` verwendet werden.
Modulcode wird weder ausgeführt noch verändert. Es gibt keinen Netzwerkzugriff.

Die Warnungen nennen Datei, Zeile und verfügbare SDK-Migrationshinweise.
`--warn-only` meldet Treffer unabhängig von der Baseline (Exit 0).
Im Standardmodus prüft das Skript zusätzlich die Baseline auf fehlende,
gewachsene und veraltete Einträge (Exit 1). Bedienungs- oder Parserfehler
haben Exit 2; sie gelten nicht als Importtreffer.

`module_sdk_imports.modules.json` ist die Baseline für `hydrahive2-modules@main`.
Erstaufnahme: `8cdec93a4d4ec3640ff8e56f1504567892e8ad12`.
Pro Zeile: `[Repo-Pfad, Importziel, importierte Namen, Importart, Anzahl]`.
Die Datei enthält keine Zeilennummern. In einer späteren Etappe soll die
Baseline ins Modul-Repo wandern; diese Etappe ändert das Modul-Repo nicht.

In der PR-CI verhindert `--target-ref <Kern-Zielcommit>` auch das Anwachsen der
Baseline-Datei gegenüber dem Kern-Zielbranch. Wenn Altimporte verschwinden,
müssen ihre Einträge bzw. Anzahlen entsprechend reduziert werden. Ein
Dateiumzug hat einen neuen Schlüssel; dabei den Import migrieren.
