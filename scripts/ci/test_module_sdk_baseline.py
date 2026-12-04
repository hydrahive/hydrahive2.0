"""CLI-Proben für die Baseline-Ratsche mit einem separaten Wegwerf-Repo."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCAN = Path(__file__).with_name('check_module_sdk_imports.py').resolve()
LEGACY = 'from hydrahive.db._utils import uuid7\n'
NEW = 'from hydrahive.db._utils import now_iso\n'


class BaselineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'SDK-Test')
        self.git('config', 'user.email', 'sdk-test@example.invalid')
        (self.repo / 'module/manifest.json').parent.mkdir()
        (self.repo / 'module/manifest.json').write_text('{}')
        self.path = self.repo / 'module/backend/source.py'
        self.path.parent.mkdir()
        self.commit_sources(LEGACY)
        self.baseline = self.repo / 'baseline.json'
        result = self.run_scan('--write-baseline', self.baseline)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.baseline.read_text(),
                         '[\n  ["module/backend/source.py", "hydrahive.db._utils", '
                         '["uuid7"], "python:from", 1]\n]\n')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], text=True).strip()

    def commit_sources(self, source):
        self.path.write_text(source)
        self.git('add', 'module')
        self.git('commit', '-qm', 'Modulquellen für Test festhalten')

    def run_scan(self, *args):
        return subprocess.run([sys.executable, SCAN, self.repo, *args], check=False, capture_output=True, text=True)

    def check_scan(self, code, *messages):
        result = self.run_scan('--baseline', self.baseline)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        for message in messages:
            self.assertIn(message, result.stdout + result.stderr)

    def test_new_key_exits_1_but_warn_only_exits_0(self):
        self.commit_sources(LEGACY + NEW)
        warning = 'module/backend/source.py:2: Warnung: python:from hydrahive.db._utils (now_iso); SDK-Ersatz: hydrahive.sdk.time.now_iso'
        self.check_scan(1, warning, 'FEHLER Baseline: neuer Schlüssel')
        result = self.run_scan('--warn-only')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(warning, result.stdout)

    def test_same_total_different_key_exits_1(self):
        self.commit_sources(NEW)
        self.check_scan(1, 'neuer Schlüssel', 'veralteter Eintrag')

    def test_duplicate_exits_1(self):
        self.commit_sources(LEGACY + LEGACY)
        self.check_scan(1, 'Anzahl erhöht (1 → 2)')

    def test_stale_entry_exits_1(self):
        self.commit_sources('# kein Altimport\n')
        self.check_scan(1, 'veralteter Eintrag (1 → 0)')

    def test_unchanged_legacy_exits_0_with_warning(self):
        self.check_scan(0, 'module/backend/source.py:1: Warnung:', 'hydrahive.sdk.ids.uuid7', 'Baseline OK')

    def test_shifted_line_exits_0(self):
        self.commit_sources('\n\n' + LEGACY)
        self.check_scan(0, 'module/backend/source.py:3: Warnung:', 'Baseline OK')

    def test_renamed_file_exits_1(self):
        self.git('mv', 'module/backend/source.py', 'module/backend/renamed.py')
        self.git('commit', '-qm', 'Datei verschieben')
        self.check_scan(1, 'neuer Schlüssel', 'veralteter Eintrag')

    def test_expanding_candidate_baseline_cannot_hide_growth(self):
        self.git('add', 'baseline.json')
        self.git('commit', '-qm', 'Ursprüngliche Baseline festhalten')
        target = self.git('rev-parse', 'HEAD')
        self.commit_sources(LEGACY + NEW)
        self.assertEqual(self.run_scan('--write-baseline', self.baseline).returncode, 0)
        self.check_scan(0, 'Baseline OK')
        result = self.run_scan('--baseline', self.baseline, '--target-repo', self.repo,
                               '--target-ref', target)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('FEHLER Zielbranch-Baseline: neuer Schlüssel', result.stderr)

    def test_removed_import_and_baseline_entry_exits_0(self):
        self.git('add', 'baseline.json')
        self.git('commit', '-qm', 'Ursprüngliche Baseline festhalten')
        target = self.git('rev-parse', 'HEAD')
        self.commit_sources('# kein Altimport\n')
        self.baseline.write_text('[]\n')
        result = self.run_scan('--baseline', self.baseline, '--target-repo', self.repo,
                               '--target-ref', target)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_only_versioned_sources_in_nearest_module_are_scanned(self):
        (self.path.parent / 'untracked.py').write_text(NEW)
        for path in ('module/generated/copy.py', 'module/frontend/generated/copy.py',
                     'module/backend/nested/manifest.json', 'module/backend/nested/outside_area.py',
                     'browser-extension/manifest.json', 'browser-extension/backend/addon.py',
                     'core/backend/core.py'):
            file = self.repo / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('{}' if path.endswith('.json') else NEW)
            self.git('add', path)
        self.git('commit', '-qm', 'Quellen außerhalb der Modulbereiche hinzufügen')
        self.check_scan(0, '1 Python-Treffer', '0 Frontend-Treffer', 'Baseline OK')


if __name__ == '__main__':
    unittest.main()
