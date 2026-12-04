# Spec: Stabile Schnittstellen für Module (W4d)

Stand: 04.12.2026 · W4d der Review-Welle 4 (D1–D4)

Status: **Entwurf**, Entscheidungen siehe D3. Dieser PR enthält ausschließlich diese Spec. SDK, Linter, Modulumstellungen und Versionsänderungen sind nicht Teil von W4d.

## D1 – Bestand und SDK-Vertrag

Module sollen nicht brechen, wenn der Kern private Implementierungen umsortiert. Der Kern besitzt den Modul-Lader, aber am untersuchten Stand weder `core/src/hydrahive/sdk` noch `frontend/src/sdk` (`git ls-tree -r --name-only` auf der unten angegebenen Kernbasis). Das `@`-Alias zeigt heute auf den ganzen Frontend-Quellbaum ([Vite](../../frontend/vite.config.ts#L6-L11), [TypeScript](../../frontend/tsconfig.app.json#L25-L28)). Die Modul-CI bindet Frontends in `frontend/src/modules/` ein ([Modultests](../../scripts/ci/module_tests.sh#L94-L116)); der Alias ist keine zugesicherte Modulschnittstelle.

### Reproduzierbare Bestandsaufnahme

Gezählt werden ausschließlich versionierte Dateien aus den festgeschriebenen Commits. Modulwurzeln sind Verzeichnisse mit `manifest.json` mindestens eine Ebene unter der Repo-Wurzel; `browser-extension` im Kern ist ein Browser-Add-on und wird ausgeschlossen. Eine Datei zählt nur im nächsten übergeordneten Modul: Python unter dessen `backend/` oder `tests/`, JS/TS unter dessen `frontend/`, jeweils einschließlich dort liegender Tests. Keine generierten Frontend-Kopien, keine Kern-zu-Kern-Importe. Python zählt Importanweisungen je Zielpfad; bei mehreren importierten Namen aus demselben Pfad einmal. Das Ergebnis nennt zusätzlich Dateianzahlen und die importierten Namen. Frontend zählt Importstellen je exaktem `@/…`-Specifier, einschließlich Typimporten, Re-Exports und literalen `import()`-/`require()`-Aufrufen; Hashes und Endungen werden nicht normalisiert. Kein Kommentar- oder String-Grep. Zusammengesetzte dynamische Pfade, Python-`importlib`-Aufrufe und indirekte Zugriffe über Attribute sind nicht Teil dieser Momentaufnahme.

Vom gemeinsamen Workspace aus mit lokal vorhandenem `python3`, `node` und der bereits vorhandenen TypeScript-Installation des Kern-Frontends ausführen. Kein Checkout oder Paketdownload nötig. `git ls-remote origin refs/heads/main` in den beiden Repos bestätigt die Main-Spitzen zum Zählzeitpunkt; die Messung selbst ist auf die beiden SHA festgelegt.

```bash
set -euo pipefail
export TS_PARSER="$PWD/hydrahive2/frontend/node_modules/typescript"
for pair in \
  hydrahive2:f0b80daf09c44db96c12d56f60592e644f246f50 \
  hydrahive2-modules:fe5e4956f02c2ce16b7e98dfc825786f7f47c575; do
  repo=${pair%:*}
  ref=${pair#*:}
  python3 - "$repo" "$ref" <<'PY'
import ast, collections, json, os, pathlib, subprocess, sys
repo, ref = sys.argv[1:]
def git(*args):
    return subprocess.check_output(['git', '-C', repo, *args])
paths = [p for p in os.fsdecode(git('ls-tree', '-rz', '--name-only', ref)).split('\0') if p]
roots = {p.rsplit('/', 1)[0] for p in paths if p.endswith('/manifest.json')}
if repo == 'hydrahive2':
    roots.discard('browser-extension')
focus = ('projects._paths', 'db._utils', 'llm._config',
         'projects._config_io', 'runner._project_tool_scope')
hits, files, names = (collections.defaultdict(set) for _ in range(3))
frontend = []
for path in paths:
    owner = next((str(parent) for parent in pathlib.PurePosixPath(path).parents
                  if str(parent) in roots), None)
    if owner is None:
        continue
    area = path[len(owner) + 1:].split('/')[0]
    if area == 'frontend' and path.endswith(('.ts', '.tsx', '.js', '.jsx', '.mts', '.cts', '.mjs', '.cjs')):
        frontend.append(path)
    if area not in ('backend', 'tests') or not path.endswith('.py'):
        continue
    tree = ast.parse(git('show', f'{ref}:{path}'), filename=path)
    for node in ast.walk(tree):
        targets = []
        if isinstance(node, ast.Import):
            targets.extend((a.name, '(module)') for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for a in node.names:
                targets.append((node.module, a.name))
                if a.name.startswith('_'):
                    targets.append((f'{node.module}.{a.name}', '(module)'))
        for target, name in targets:
            if not target.startswith('hydrahive.'):
                continue
            for key in focus:
                if target == 'hydrahive.' + key:
                    hits[key].add((path, node.lineno, node.col_offset))
                    files[key].add(path)
                    names[key].add(name)
print(f'{repo}@{ref}: {len(roots)} module roots', flush=True)
for key in focus:
    print(f'{key}: {len(hits[key])} statements / {len(files[key])} files; '
          + ', '.join(sorted(names[key])), flush=True)
js = r'''
const ts = require(process.env.TS_PARSER)
const {execFileSync} = require('node:child_process')
const [repo, ref] = process.argv.slice(1)
const paths = JSON.parse(require('node:fs').readFileSync(0, 'utf8'))
const hits = new Map()
for (const path of paths) {
  const text = execFileSync('git', ['-C', repo, 'show', `${ref}:${path}`],
                            {encoding: 'utf8', maxBuffer: 32 * 1024 * 1024})
  const src = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true)
  if (src.parseDiagnostics.length) throw Error(`Parse error: ${path}`)
  function visit(n) {
    let target
    if (ts.isImportDeclaration(n) || ts.isExportDeclaration(n)) target = n.moduleSpecifier
    if (ts.isExternalModuleReference(n)) target = n.expression
    if (ts.isImportTypeNode(n) && ts.isLiteralTypeNode(n.argument)) target = n.argument.literal
    if (ts.isCallExpression(n) && (n.expression.kind === ts.SyntaxKind.ImportKeyword ||
        (ts.isIdentifier(n.expression) && n.expression.text === 'require'))) target = n.arguments[0]
    if (target && ts.isStringLiteralLike(target) && target.text.startsWith('@/')) {
      hits.set(target.text, (hits.get(target.text) || 0) + 1)
    }
    ts.forEachChild(n, visit)
  }
  visit(src)
}
console.log(`Frontend: ${hits.size} distinct specifiers / ${[...hits.values()].reduce((a,b) => a+b, 0)} sites`)
for (const [path, count] of [...hits].sort((a,b) => b[1]-a[1] || a[0].localeCompare(b[0]))) {
  console.log(`${count}\t${path}`)
}
'''
subprocess.run(['node', '-e', js, repo, ref], input=json.dumps(frontend), text=True, check=True)
PY
done
```

Gemessen am 04.12.2026. **Importanweisungen / Dateien** für Python, **verschiedene Pfade / Importstellen** für das Frontend:

| Messgröße | Kern `f0b80daf` | Module `fe5e4956` |
| --- | ---: | ---: |
| Modulwurzeln im Zählbereich | 0 | 41 |
| `hydrahive.projects._paths` | 0 / 0 | 47 / 43 |
| `hydrahive.db._utils` | 0 / 0 | 27 / 25 |
| `hydrahive.llm._config` | 0 / 0 | 18 / 15 |
| `hydrahive.projects._config_io` | 0 / 0 | 23 / 22 |
| `hydrahive.runner._project_tool_scope` | 0 / 0 | 4 / 4 |
| Frontend `@/` | 0 / 0 | 34 / 276 |

Die Kern-Nullen bedeuten „keine versionierten Module in diesem Zählbereich“, nicht „kein interner Zugriff des Kerns“. Die Einheiten erklären z. B. die Differenz zwischen 47 Anweisungen und 43 Dateien bei `projects._paths`; die Review-Zahlen sind nicht die Baseline. Frontend-Schwerpunkte: `@/shared/api-client` (62 Stellen), `@/features/auth/useAuthStore` (29), `@/shared/files` (22), `@/shared/CollapsibleBox` (19), `@/features/cockpit/CockpitTopbar` (15), `@/features/cockpit/CockpitShell` (14) und `@/features/cockpit/admin/ui/AdminDialog` (10). Der Befehl gibt alle 34 Pfade aus.

### Backend: `hydrahive.sdk`

Vorschlag: explizite, fachlich benannte Exporte statt pauschaler Re-Exports der Privatmodule. Das SDK ist eine Fassade **im Kern**, kein separat zu installierendes Paket. Die bestehende Implementierung bleibt zunächst die einzige Quelle für Verhalten und Zustand; der Kern importiert nicht zurück aus der Fassade. Nur veröffentlichte Namen, ihre Typen, Fehler und belegtes Verhalten gehören zum Vertrag. Nicht jedes alte Dictionary-Feld und nicht jeder heute importierte Implementierungswert muss öffentlich werden.

| Heutiger privater Pfad | Vorgeschlagene stabile Namen | Vertragsgrenze und Migration |
| --- | --- | --- |
| [`hydrahive.projects._paths`](../../core/src/hydrahive/projects/_paths.py#L16-L50) | `hydrahive.sdk.projects.workspace_path`, `ensure_workspace` | `Path` zurückgeben; Pfadabfrage ohne Anlegen, Anlegen idempotent mit identischer Gruppen-/Setgid-Policy. Kein Zugriff für ungeprüfte Projekt-IDs; bestehende Berechtigungsprüfung bleibt beim Aufrufer. `WORKSPACE_DIR_MODE` bleibt Kern-Policy: Verbraucher auf `ensure_workspace` umstellen, Tests auf beobachtetes Verhalten statt Bitkonstante. |
| [`hydrahive.db._utils`](../../core/src/hydrahive/db/_utils.py#L19-L54) | `hydrahive.sdk.ids.uuid7`, `hydrahive.sdk.time.now_iso` | UUIDv7 als String, pro Prozess zeitlich sortierbar; ISO-8601-UTC-String mit Millisekunden. Keine DB-Verbindung oder zweite UUID-Zählerinstanz. |
| [`hydrahive.llm._config`](../../core/src/hydrahive/llm/_config.py) | `hydrahive.sdk.llm.get_default_model`, `resolve_media_workflow`, `list_media_backends`; `hydrahive.sdk.llm.generate_media` als Kandidat für Aufrufer von `openrouter_key` | Modellwahl: Modell-ID oder leer, unbekannter Zweck wie bisher ein Fehler. Medien: typisierte, auf den Anwendungsfall begrenzte Ergebnisse; Kern liest Config und verwendet Zugangsdaten intern. Kein stabiler Export von `load_config`, Cache, Provider-Schlüsseln oder unbereinigten Provider-Daten. Für Atelier, Studio und Bild3D zuerst konkrete Bild-/Video-/Audio- und Backend-Auswahlfälle mit Vertragstests abdecken; Test-Mocks am öffentlichen Aufruf ansetzen. Keine schematische Importersetzung für diese Gruppe. |
| [`hydrahive.projects._config_io`](../../core/src/hydrahive/projects/_config_io.py#L21-L64) | `hydrahive.sdk.projects.get_project`, `list_projects` | Lesender Vertrag mit typisierter Projektsicht (`ProjectSummary`), keine Rohkonfiguration, kein `git_token`. Aufruferkontext explizit; keine neue Möglichkeit, ungeprüft alle Projekte abzurufen. `get_project` liefert für fehlende oder nicht sichtbare Projekte `None`, `list_projects` nur für den Kontext sichtbare Projekte. Admin-Sicht ausdrücklich prüfen; bei der Migration insbesondere Blueprint/Scratchpad-Zugriffschecks und Tasks-Katalog erhalten. |
| [`hydrahive.runner._project_tool_scope`](../../core/src/hydrahive/runner/_project_tool_scope.py#L14-L41) | `hydrahive.sdk.tools.scope_project_tools` | Filter auf bereits erlaubte lokale Tools und MCP-Server, keine Rechteerweiterung; bei beschädigter Ausführung weiterhin keine Tools. `CONTAINER_ALLOWED` bleibt Kern-Policy: Diagnostik und Tests prüfen Filterverhalten, nicht die interne Liste. |

### Frontend: `@/sdk`

Ein expliziter Einstieg `frontend/src/sdk/index.ts` mit benannten Komponenten-, Funktions- und Typ-Exports. Bestehende Vite-/TypeScript-Alias-Auflösung nutzen; keine zweite React-Instanz, kein zweiter Auth-Store. Stabil sind nur dokumentierte Exporte einschließlich Props, Hooks und Fehlerverhalten, nicht Dateilayout, interne Stores, CSS-Klassen oder Deep-Imports in `@/sdk/…`.

| Heutiger Einstieg | Vorgeschlagener Export aus `@/sdk` |
| --- | --- |
| `@/shared/api-client`, `@/shared/files` | `api`, identifizierte Datei-Funktionen; bestehender Request-/Auth-/Fehlerpfad bleibt erhalten. |
| `@/features/auth/useAuthStore` | `useSession` für Lesesicht von Benutzername/Rolle/Anmeldestatus; authentifizierte Requests über `api`, kein neuer direkter Token- oder Store-Mutationsvertrag. Bestehende Token-Konsumenten pro Anwendungsfall prüfen, bevor sie migrieren. |
| `@/features/cockpit/CockpitTopbar`, `@/features/cockpit/CockpitShell`, `@/features/cockpit/admin/ui/AdminDialog` | `CockpitTopbar`, `CockpitShell`, `AdminDialog` mit dokumentierten Props; bestehende Navigation, Dialog-Fokus und Escape-Verhalten bleiben unverändert. |
| Hilfen, Icons und Moduleinbindung | `HelpButton`, `moduleIcon` und tatsächlich benötigte Typen aus `@/modules/types`; restliche Pfade nach Verbrauch und Testbarkeit priorisieren, nicht pauschal exportieren. |

### Versionierung und Rückwärtskompatibilität

- **Eine Versionsnummer für den Vertrag:** vorgeschlagen ist die Kern-Release-Version, keine parallele SDK-SemVer. Jeder öffentliche Export erhält eine dokumentierte „seit Kern-Version“-Angabe. Änderungen in kompatiblen Releases sind additiv; Signatur-, Prop- und Verhaltensbrüche kommen erst nach dokumentierter Ablösung in eine von Till festgelegte inkompatible Release-Grenze. Alte private Pfade bleiben während der Migration unverändert importierbar; daraus entsteht keine dauerhafte öffentliche Garantie für private APIs.
- **Stand W4a (gemergt, #870):** [`manifest.py`](../../core/src/hydrahive/modules/manifest.py) liest `min_core_version` (Default `2.0.0`, nur Format `X.Y.Z`), [`_load_one`](../../core/src/hydrahive/modules/loader.py) vergleicht numerisch je Segment **nach** Manifest-Laden und **vor** Backend-Import. Zu neu: nur das betroffene Modul wird mit `LoadedModule.error` abgewiesen, die Meldung nennt benötigte und installierte Version; ungültiger Wert: Manifest-Fehler. Die Kern-Version steht nur in `core/pyproject.toml` (#876); `hydrahive/_version.py` liest sie und enthält keine Zahl.
- **Veröffentlichungsreihenfolge:** Zuerst W4a plus SDK im verwendbaren Kern-Release; erst dann migrierte Module veröffentlichen. Ein Modul setzt `min_core_version` auf das niedrigste tatsächlich getestete Release, das alle seine verwendeten Backend- **und** Frontend-SDK-Exporte enthält. Die Modulversion folgt separat den Modul-Repo-Regeln. Ohne eindeutig höheres Release, falls alte Kerne dieselbe Version melden, keine Umstellung veröffentlichen: Der Loader kann solche Kerne sonst nicht unterscheiden.
- **Frontend gesondert absichern:** W4a schützt den Python-Import, nicht den Frontend-Build. Vor der ersten Frontend-Migration muss derselbe Mindestversionsvergleich auch verhindern, dass ein inkompatibles Modul in den Vite-Build gelangt; Installations-/Update-Pfade (u. a. [`_frontend_build`](../../core/src/hydrahive/modules/installer.py#L242)) und Neuaufbau bereits vorhandener Module berücksichtigen. Nachweis: Altmodul auf neuem Kern läuft, SDK-Modul auf Mindestkern läuft, SDK-Modul auf älterem Kern wird ohne Backend-Import bzw. ohne Einbeziehung seines Frontends mit klarer Diagnose abgewiesen. Auf Kernständen vor W4a müssen Release-/Update-Reihenfolge und Angebot kompatibler Modulversionen verhindern, dass ein zu neues Modul überhaupt angeboten wird; W4a kann diese Altstände nicht rückwirkend schützen.

### Versionsregel für den Kern (Entscheidung Till 04.12.2026, Task 69e3d0d6)

Die Kern-Version ist ein **Vertrag mit den Modulen**, kein Release-Zähler. Heute werden Installationen per `git pull` auf `main`
aktualisiert; die Zahl dient allein dazu, dass ein Modul „ich brauche mindestens Kern X“ sagen kann und der Loader es sonst abweist.

| Änderung am Kern | Version |
|---|---|
| Neue Schnittstelle, die Module nutzen können (z. B. die SDK-Erstfreigabe, ein neuer Export) | **Minor** anheben (`2.0.0` → `2.1.0`) |
| Eine Schnittstelle für Module bricht oder fällt weg | **Major** anheben, erst nach dokumentierter Ablösefrist |
| Alles andere (Fehlerbehebung, Oberfläche, Interna, Aufräumen) | **nicht anheben** |

- **Wo die Zahl steht:** ausschließlich `version` in `core/pyproject.toml`. Kein Code, kein Test, kein Frontend-Feld trägt eine
  zweite Zahl (Test `test_core_version_has_single_source_in_pyproject`, #876; Frontend-Feld entfernt, #877).
- **Wer hebt an:** der PR, der die neue Modul-Schnittstelle einführt, im selben PR und nur in `core/pyproject.toml`.
  Ein späterer Folge-PR ist zu spät: Dann tragen alter und neuer Kern dieselbe Nummer, und der Loader kann sie nicht unterscheiden
  (siehe „Veröffentlichungsreihenfolge“).
- **Wer setzt `min_core_version`:** das Modul, das die neue Schnittstelle nutzt, auf die niedrigste getestete Kern-Version, die sie
  enthält. Ohne Nutzung neuer Schnittstellen bleibt der Wert unverändert. Nicht „auf Verdacht“ erhöhen: Jede Erhöhung sperrt das Modul
  auf allen älteren Kernen.
- **Warum nicht bei jedem Release oder Commit:** Seit `v2.0.0` (13.07.2026) liegen rund 1.860 Commits auf `main` ohne Versionswechsel;
  jede dieser Zahlen würde Module ohne Grund sperren. **Warum nicht aus dem Git-Tag:** Installationen ziehen `main` ohne Release-Pakete,
  die Version hinge davon ab, ob ein Tag mitkam. **Warum keine Kalenderversion:** Sie sagt einem Modul nicht, ob eine Schnittstelle da ist.
- **Noch nicht umgesetzt:** eine CI-Prüfung „ändert ein PR die öffentliche SDK-Schicht, muss er die Version erhöhen“. Sie braucht das
  SDK (Etappe „SDK und Versionsgrenze“) und kommt mit ihm. Bis dahin entscheidet der Reviewer.
- **Die Zahl bleibt `2.0.0`**, bis der erste PR eine neue Modul-Schnittstelle einführt.

## D2 – Umstellung in Etappen mit Ratsche

1. **Fassade hinzufügen, Altpfade behalten.** Keine internen Dateien verschieben oder entfernen. Verträge am bestehenden Verhalten absichern; wo die neue Schnittstelle bewusst enger ist, Alt- und SDK-Aufrufer getrennt testen. In Kern-CI gegen Modul-Main sowie in Modul-CI gegen den vorgesehenen Mindestkern testen. Rücknahme eines Modul-PRs muss mit dem neuen Kern möglich bleiben.
2. **Lint-Warnmodus einschalten.** Scan der versionierten Modulquellen (inkl. Tests, nicht generierter Kopien) in beiden Repos mit derselben Regelversion. Python meldet absolute `hydrahive`-Importe mit einem Unterstrichsegment, einschließlich `from hydrahive.paket import _name`, Aliassen und mehrzeiligen Imports. Frontend analog für alte `@/`-Kernpfade; einzig freigegeben ist der exakte `@/sdk`-Einstieg. Relative modulinterne Importe und Drittanbieterpakete sind nicht betroffen. Zuerst warnen: Legacystellen im Bericht ausweisen, neue Stellen als Warnung mit Datei/Zeile und SDK-Ersatz markieren. Für initiale Allowlist **alle** von der Regel erkannten Vorkommen inventarisieren, nicht nur die fünf oben gemessenen Python-Pfade.
3. **Allowlist monoton halten.** Je Repo wird ein versioniertes Multiset aus Repo-relativer Datei, privatem Ziel, importierten Namen und Importart geprüft, ohne Zeilennummern. Die Anfangsliste entspricht den Treffern zum Einführungscommit. Ein neuer Fingerabdruck oder ein zusätzlicher identischer Import ist auch dann neu, wenn anderswo ein Import verschwindet. Umbenennung/Verlagerung einer Datei mit Altimport wird im Warnmodus als neuer Treffer sichtbar; nach Scharfstellung den Altimport beim Verschieben migrieren. Der Baseline-Check vergleicht gegen den Zielbranch: keine Erhöhung pro Schlüssel, kein neuer Schlüssel. Entfernte Treffer im selben PR aus der Liste streichen; veraltete Einträge beanstanden, damit alte Treffer nicht zurückkommen. Lint-Funde blockieren anfangs nicht; das Aufblähen der Baseline ist ab Start ein eigener Fehler, neue Warnungen werden im Review nicht akzeptiert. Nach Tills Freigabe und geprüftem Fehlalarm-Niveau blockiert CI auch neue Imports und nicht bereinigte Einträge. Altimporte bleiben bis dahin wie danach zur Laufzeit intakt; die Ratsche ist kein Loader-Verbot.
4. **In kleinen Modul-PRs migrieren.** Pilot mit `uuid7`/`now_iso`, Workspace-Aufrufen und einem einfachen Frontend; dann weitere Module in fachlich zusammenhängenden Gruppen. Projektzugriffe und Medien-Provider in eigenen PRs mit Verhaltenstests; kein blindes Suchen/Ersetzen. Je PR: `min_core_version` und Modulversion prüfen, Tests/Build auf Mindest- und aktuellem Kern nachweisen, Allowlist-Einträge entfernen. Die vorbestehenden Kompatibilitätstests im Kern müssen weiter Modul-Main prüfen. Bis der Pilot freigegeben ist, keine breite Umstellung.
5. **Altpfade erst separat bewerten.** Interne Dateien dürfen im Kern weiterhin Verwendung finden. Etwaige spätere Umbenennungen oder Löschungen brauchen eigenes Review, Ablösefrist, belegten Grep gegen Kern, `hydrahive2-modules@main` und `hydralink-work` sowie Prüfung der noch unterstützten Modulreleases. Eine leere Allowlist allein beweist nicht, dass Drittmodule keine Altpfade nutzen.

## D3 – Entscheidungen für Till

1. **Namen und Umfang:** `hydrahive.sdk.{projects,ids,time,llm,tools}` und `@/sdk` wie vorgeschlagen? Alternativ eine flache Python-Oberfläche; die fachliche Aufteilung hält das Wachsen überschaubar. Bestätigen, ob Credential-/Raw-Config-Zugriffe und Store-Mutationen außerhalb des stabilen Vertrags bleiben sollen; Empfehlung: ja, betroffene Verbraucher gezielt umbauen.
2. **Release-Vertrag** (Regel siehe „Versionsregel für den Kern“, entschieden 04.12.2026; offen bleibt die Nummer der SDK-Erstfreigabe, nach der Regel eine Minor-Anhebung): Welche Kern-Version trägt die SDK-Erstfreigabe, und wie lange werden alte Importe nach angekündigter Ablösung gestützt? Empfehlung: Kern-Version ohne separate SDK-Nummer, nachvollziehbare Ablösefrist mit mindestens einem unterstützten Release als Übergang und keine Freigabe migrierter Module vor kompatiblem Kern.
3. **Strenge der Ratsche:** Wie lange soll die Lint-Regel nur warnen, und wann wird sie Pflicht? Empfehlung: Warnmodus bis nach dem Pilot; Baseline-Wachstum von Anfang an verbieten, dann neue Funde in beiden Repos blockieren.
4. **Zuschnitt der Modul-PRs:** Pro Modul oder nach Importfamilie bündeln? Empfehlung: mechanische, gleichartige Änderungen in kleinen Gruppen bündeln, fachliche Projekt-/Medienumbauten einzeln reviewen.

## D4 – Aufwand je Etappe

Schätzung in Personentagen (PT), inklusive Tests und Review-Vorbereitung, ohne Wartezeit auf Releases oder Freigaben. W4a ist eine Voraussetzung und nicht eingerechnet.

| Etappe | Ergebnis | Aufwand |
| --- | --- | ---: |
| W4d – diese Spec | Inventur beider Repos, Vertragsentwurf und Entscheidungen; kein Code | 0,5–1 PT |
| SDK und Versionsgrenze | Backend-/Frontend-Fassade, Vertrags- und Kompatibilitätstests, Frontend-Versionsschutz in Installations-/Build-Pfaden | 3–5 PT |
| Lint und Baseline | Parser, Allowlist und Warnmodus in beiden Repos, Negativtests (neuer Treffer/gleiche Summe) | 1–2 PT |
| Pilot und Pflichtschaltung | Pilot für einfache Exporte, Modul-CI, Fehlalarme ausräumen, Entscheidung zur Pflichtschaltung umsetzen | 1–2 PT |
| Weitere Modul-PRs | Private Altimporte je Gruppe abbauen; Projekt- und Medienaufrufe fachlich migrieren | 4–8 PT |
| Abschluss/Altpfad-Prüfung | Resttreffer, Kompatibilität und Ablösefrist bewerten; keine Entfernung pauschal eingeplant | 0,5–1 PT |

Nach W4d zusammen **9,5–18 PT**. Größte Unsicherheit: Medien-Adapter statt reiner Importersetzung und Zahl der tatsächlich betroffenen Installations-/Build-Pfade. Nach dem Pilot neu schätzen und die Folgegruppen erst dann freigeben lassen.
