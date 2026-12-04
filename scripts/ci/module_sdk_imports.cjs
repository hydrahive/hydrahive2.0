// Nur parsen; Modulquellen werden weder geladen noch ausgeführt.
const ts = require(process.argv[2]);
const sources = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const hits = [];

function bindingNames(bindings) {
  if (!bindings) return [];
  if (ts.isNamespaceImport(bindings) || ts.isNamespaceExport(bindings)) return ['*'];
  return bindings.elements.map(element => (element.propertyName ?? element.name).text);
}

function entityName(name) {
  return ts.isQualifiedName(name) ? `${entityName(name.left)}.${name.right.text}` : name.text;
}

for (const [path, text] of Object.entries(sources)) {
  const source = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true);
  for (const diagnostic of source.parseDiagnostics) {
    const line = source.getLineAndCharacterOfPosition(diagnostic.start).line + 1;
    throw new Error(`${path}:${line}: ${ts.flattenDiagnosticMessageText(diagnostic.messageText, ' ')}`);
  }
  function visit(node) {
    let target;
    let kind;
    let names = [];
    if (ts.isImportDeclaration(node)) {
      target = node.moduleSpecifier;
      const clause = node.importClause;
      kind = clause?.isTypeOnly ? 'import-type' : 'import';
      names = bindingNames(clause?.namedBindings);
      if (clause?.name) names.push('default');
    } else if (ts.isExportDeclaration(node)) {
      target = node.moduleSpecifier;
      kind = node.isTypeOnly ? 'export-type' : 'export';
      names = node.exportClause ? bindingNames(node.exportClause) : ['*'];
    } else if (ts.isImportEqualsDeclaration(node) && ts.isExternalModuleReference(node.moduleReference)) {
      target = node.moduleReference.expression;
      kind = node.isTypeOnly ? 'import-equals-type' : 'import-equals';
    } else if (ts.isImportTypeNode(node) && ts.isLiteralTypeNode(node.argument)) {
      target = node.argument.literal;
      kind = 'type-query';
      if (node.qualifier) names = [entityName(node.qualifier)];
    } else if (ts.isCallExpression(node)) {
      if (node.expression.kind === ts.SyntaxKind.ImportKeyword) kind = 'import()';
      if (ts.isIdentifier(node.expression) && node.expression.text === 'require') kind = 'require()';
      if (kind) target = node.arguments[0];
    }
    if (target && ts.isStringLiteralLike(target) && target.text.startsWith('@/') && target.text !== '@/sdk') {
      const line = source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1;
      hits.push([path, target.text, names.sort(), `frontend:${kind}`, line]);
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
}
process.stdout.write(JSON.stringify(hits));
