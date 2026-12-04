"""Zeilennummernfreie Multisets für den Modul-SDK-Scan."""

import json
from collections import Counter


def load_baseline(text: str) -> Counter:
    rows = json.loads(text)
    if not isinstance(rows, list):
        raise ValueError('Baseline muss eine Liste von Einträgen sein')
    baseline = Counter()
    for row in rows:
        if not isinstance(row, list) or len(row) != 5:
            raise ValueError(f'Ungültiger Baseline-Eintrag: {row!r}')
        path, target, names, kind, count = row
        if (not all(isinstance(s, str) and s for s in (path, target, kind))
                or not isinstance(names, list) or not all(isinstance(s, str) for s in names)
                or names != sorted(names) or type(count) is not int or count < 1):
            raise ValueError(f'Ungültiger Baseline-Eintrag: {row!r}')
        key = path, target, tuple(names), kind
        if key in baseline:
            raise ValueError(f'Doppelter Baseline-Schlüssel: {key!r}')
        baseline[key] = count
    return baseline


def dump_baseline(baseline: Counter) -> str:
    rows = ['  ' + json.dumps([*key, count], ensure_ascii=True) for key, count in sorted(baseline.items())]
    return '[\n' + ',\n'.join(rows) + '\n]\n' if rows else '[]\n'


def differences(expected: Counter, actual: Counter, *, exact: bool) -> list[str]:
    result = []
    for key in sorted(expected.keys() | actual.keys()):
        old, new = expected[key], actual[key]
        if old == new or (not exact and new < old):
            continue
        if new < old:
            reason = 'veralteter Eintrag'
        else:
            reason = 'Anzahl erhöht' if old else 'neuer Schlüssel'
        result.append(f'{reason} ({old} → {new}): {json.dumps(key, ensure_ascii=True)}')
    return result
