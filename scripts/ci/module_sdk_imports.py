"""AST-Scanner für private Kernimporte aus Modulquellen."""

import ast
import json
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple


class Hit(NamedTuple):
    path: str
    target: str
    names: tuple[str, ...]
    kind: str
    line: int

    @property
    def fingerprint(self):
        return self.path, self.target, self.names, self.kind


def _private(target: str) -> bool:
    root, *segments = target.split('.')
    return root == 'hydrahive' and any(s.startswith('_') for s in segments)


def python_hits(path: str, source: bytes) -> list[Hit]:
    hits = []
    for node in ast.walk(ast.parse(source, filename=path)):
        targets = defaultdict(list)
        if isinstance(node, ast.Import):
            kind = 'python:import'
            for alias in node.names:
                if _private(alias.name):
                    targets.setdefault(alias.name, [])  # Ein Treffer pro Ziel und Anweisung.
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            kind = 'python:from'
            for alias in node.names:
                qualified = f'{node.module}.{alias.name}'
                if _private(node.module):
                    targets[node.module].append(alias.name)
                elif _private(qualified):
                    targets[qualified].append(alias.name)
        else:
            continue
        for target, names in targets.items():
            hits.append(Hit(path, target, tuple(sorted(names)), kind, node.lineno))
    return sorted(hits, key=lambda hit: (hit.line, hit.target))


def frontend_hits(sources: dict[str, str], parser: Path) -> list[Hit]:
    if not sources:
        return []
    script = Path(__file__).with_name('module_sdk_imports.cjs')
    result = subprocess.run(
        ['node', str(script), str(parser.resolve())], input=json.dumps(sources),
        encoding='utf-8', stdout=subprocess.PIPE, check=True,
    )
    return [Hit(path, target, tuple(names), kind, line)
            for path, target, names, kind, line in json.loads(result.stdout)]
