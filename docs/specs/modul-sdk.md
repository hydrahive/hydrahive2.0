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
