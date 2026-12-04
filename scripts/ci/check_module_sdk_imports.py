#!/usr/bin/env python3
"""Modulimporte offline melden; nur die Baseline-Ratsche liefert Exit 1."""

import argparse
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path, PurePosixPath

from module_sdk_baseline import differences, dump_baseline, load_baseline
from module_sdk_imports import frontend_hits, python_hits
from module_sdk_replacements import sdk_hint

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
BASELINE = HERE / 'module_sdk_imports.modules.json'
TS_SUFFIXES = {'.ts', '.tsx', '.js', '.jsx', '.mts', '.cts', '.mjs', '.cjs'}
FOCUS = ('projects._paths', 'db._utils', 'llm._config', 'projects._config_io', 'runner._project_tool_scope')


def git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(['git', '--no-lazy-fetch', '-C', str(repo), *args])


def commit(repo: Path, ref: str) -> str:
    return git(repo, 'rev-parse', '--verify', '--end-of-options', f'{ref}^{{commit}}').decode().strip()


def tracked_sources(repo: Path, sha: str):
    entries = os.fsdecode(git(repo, 'ls-tree', '-rz', sha)).split('\0')
    files = {}
    for entry in filter(None, entries):
        header, path = entry.split('\t', 1)
        mode, _, oid = header.split()
        if mode in {'100644', '100755'}:
            files[PurePosixPath(path)] = oid
    roots = {path.parent for path in files if path.name == 'manifest.json' and len(path.parts) > 1}
    roots.discard(PurePosixPath('browser-extension'))
    return files, roots


def scan(repo: Path, sha: str, parser: Path):
    files, roots = tracked_sources(repo, sha)
    hits = []
    frontend = {}
    for path, oid in files.items():
        root = next((p for p in path.parents if p in roots), None)
        if root is None:
            continue
        area = path.relative_to(root).parts[0]
        if area in {'backend', 'tests'} and path.suffix == '.py':
            hits.extend(python_hits(str(path), git(repo, 'cat-file', 'blob', oid)))
        elif area == 'frontend' and path.suffix in TS_SUFFIXES:
            frontend[str(path)] = git(repo, 'cat-file', 'blob', oid).decode('utf-8-sig')
    hits.extend(frontend_hits(frontend, parser))
    return sorted(hits, key=lambda h: (h.path, h.line, h.target, h.kind)), len(roots)


def report(sha: str, hits, roots: int) -> None:
    frontend = [h for h in hits if h.kind.startswith('frontend:')]
    python = Counter(h.target for h in hits if h.kind.startswith('python:'))
    print(f'{sha}: {roots} Modulwurzeln, {sum(python.values())} Python-Treffer, '
          f'{len(frontend)} Frontend-Treffer ({len({h.target for h in frontend})} verschiedene @/-Pfade)')
    for suffix in FOCUS:
        target = f'hydrahive.{suffix}'
        print(f'  {target}: {python[target]} Importanweisungen')
    for hit in hits:
        names = f' ({", ".join(hit.names)})' if hit.names else ''
        print(f'{hit.path}:{hit.line}: Warnung: {hit.kind} {hit.target}{names}; {sdk_hint(hit)}')


def check(args, actual: Counter) -> int:
    candidate = load_baseline(args.baseline.read_text(encoding='utf-8'))
    errors = [('Baseline', error) for error in differences(candidate, actual, exact=True)]
    if args.target_ref:
        repo = args.target_repo.resolve()
        target = commit(repo, args.target_ref)
        path = args.baseline.resolve().relative_to(repo).as_posix()
        if git(repo, 'ls-tree', '-z', target, '--', path):
            previous = load_baseline(git(repo, 'show', f'{target}:{path}').decode('utf-8'))
            errors.extend(('Zielbranch-Baseline', error)
                          for error in differences(previous, candidate, exact=False))
        else:
            print('Zielbranch ohne Baseline: Erstaufnahme')
    if errors:
        sys.stdout.flush()
        for label, error in errors:
            print(f'FEHLER {label}: {error}', file=sys.stderr)
        return 1
    print(f'Baseline OK: {len(candidate)} Schlüssel, {sum(candidate.values())} Treffer')
    return 0


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('repo', type=Path, help='Lokales Modul-Repo (nur Git-Lesezugriffe)')
    cli.add_argument('--ref', default='HEAD', help='Zu prüfender Modul-Commit (Standard: HEAD)')
    cli.add_argument('--typescript', type=Path,
                     default=os.environ.get('TS_PARSER', CORE / 'frontend/node_modules/typescript'),
                     help='Bereits vorhandene TypeScript-Installation des Kerns')
    cli.add_argument('--baseline', type=Path, default=BASELINE, help='Aktuelle Baseline im Kern')
    cli.add_argument('--target-ref', help='Zielbranch/-Commit, dessen Baseline nicht wachsen darf')
    cli.add_argument('--target-repo', type=Path, default=CORE, help='Repo des Zielbranches (Standard: Kern)')
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--warn-only', action='store_true', help='Nur Warnungen ausgeben, kein Baseline-Check')
    mode.add_argument('--write-baseline', type=Path, help='Explizit eine Baseline-Datei erzeugen')
    args = cli.parse_args()
    if args.target_ref and (args.warn_only or args.write_baseline):
        cli.error('--target-ref ist nur im Prüfmodus erlaubt')
    try:
        sha = commit(args.repo, args.ref)
        hits, roots = scan(args.repo, sha, args.typescript)
        report(sha, hits, roots)
        if args.warn_only:
            return 0
        actual = Counter(hit.fingerprint for hit in hits)
        if args.write_baseline:
            args.write_baseline.write_text(dump_baseline(actual), encoding='utf-8')
            print(f'Baseline erzeugt: {len(actual)} Schlüssel, {sum(actual.values())} Treffer')
            return 0
        return check(args, actual)
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as error:
        print(f'Scan nicht ausführbar: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
