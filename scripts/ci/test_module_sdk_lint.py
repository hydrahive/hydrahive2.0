"""Gezielte Tests für den Modul-SDK-Scan, ohne zusätzliche Testpakete."""

import os
import unittest
from pathlib import Path

from module_sdk_imports import frontend_hits, python_hits

TS = Path(os.environ.get('TS_PARSER', Path(__file__).resolve().parents[2] / 'frontend/node_modules/typescript'))


class ImportTests(unittest.TestCase):
    def test_python_private_absolute_imports(self):
        hits = python_hits('mod/backend/example.py', b'''from hydrahive.x import _y as y
import hydrahive.x._y as z, hydrahive.public
from hydrahive.x._lib import (
    foo as f,
    bar,
)
from hydrahive import _root
from .hydrahive import _ignored
from hydrahive_x._third import _ignored
from hydrahive.x import public
''')
        self.assertEqual([(h.line, h.target, h.names, h.kind) for h in hits], [
            (1, 'hydrahive.x._y', ('_y',), 'python:from'),
            (2, 'hydrahive.x._y', (), 'python:import'),
            (3, 'hydrahive.x._lib', ('bar', 'foo'), 'python:from'),
            (7, 'hydrahive._root', ('_root',), 'python:from'),
        ])

    def test_frontend_import_forms_and_exact_sdk_exception(self):
        hits = frontend_hits({'mod/frontend/example.ts': '''import { x as alias } from '@/features/auth';
import type { Foo } from '@/foo';
export { a as b } from '@/bar';
const x = import('@/dynamic');
const y = require('@/legacy');
import q = require('@/equals');
type T = import('@/types').Foo;
import { api } from '@/sdk';
import '@/sdk/internal';
import './relative';
const no = (p: string) => import(`@/${p}`);
// import '@/comment';
const s = "import '@/string'";
'''}, TS)
        self.assertEqual([(h.line, h.target, h.names, h.kind) for h in hits], [
            (1, '@/features/auth', ('x',), 'frontend:import'),
            (2, '@/foo', ('Foo',), 'frontend:import-type'),
            (3, '@/bar', ('a',), 'frontend:export'),
            (4, '@/dynamic', (), 'frontend:import()'),
            (5, '@/legacy', (), 'frontend:require()'),
            (6, '@/equals', (), 'frontend:import-equals'),
            (7, '@/types', ('Foo',), 'frontend:type-query'),
            (9, '@/sdk/internal', (), 'frontend:import'),
        ])


    def test_frontend_type_query_fingerprint_ignores_formatting(self):
        path = 'mod/frontend/example.ts'
        before, = frontend_hits({path: "type T = import('@/types').Outer.Inner"}, TS)
        after, = frontend_hits({path: "\n\ntype T = import('@/types').Outer.\n    Inner"}, TS)
        self.assertEqual((before.line, after.line), (1, 3))
        self.assertEqual(before.fingerprint, after.fingerprint)


if __name__ == '__main__':
    unittest.main()
