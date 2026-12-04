"""Regressionstests ohne Core-Imports oder fremde Pakete."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config_doc_ast import scan_file
from gen_config_doc import build, undocumented_new


class ConfigReferenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def source(self, path, text):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def test_ast_access_forms_and_literal_defaults(self):
        p = self.source("core/src/example.py", '''import os as system
from os import environ as env, getenv as lookup
system.environ.get("HH_BIND", "localhost")
lookup(key="HH_PORT", default=-1)
env["HH_REQUIRED"]
"HH_REQUIRED" in env
env.setdefault("HH_MODE", dynamic())
env["HH_WRITE"] = "kein Fallback"
other.getenv("HH_UNRELATED", "nein")
''')
        rows = list(scan_file(p, self.root))
        self.assertEqual({(r.name, r.line, r.default) for r in rows}, {
            ("HH_BIND", 3, "'localhost'"), ("HH_PORT", 4, "-1"),
            ("HH_REQUIRED", 5, None), ("HH_REQUIRED", 6, None),
            ("HH_MODE", 7, None), ("HH_WRITE", 8, None),
        })

    def test_gui_registry_and_override_call_have_distinct_roles(self):
        self.source("core/src/hydrahive/settings/editable.py", '''EDITABLE_SETTINGS = [
    EditableSetting("visible", "HH_VISIBLE", "string", "Gruppe", "Titel", "gui"),
]
''')
        self.source("core/src/example.py", '''from hydrahive.settings.overrides import env_or_override
x = env_or_override("visible", "HH_VISIBLE", "code")
y = env_or_override("unregistered", "HH_OTHER", 12)
''')
        doc, _ = build(self.root, {})
        self.assertIn("| `HH_VISIBLE` | `'code'`<br>`'gui'` |", doc)
        self.assertIn("| `visible` | Beschreibung fehlt |", doc)
        self.assertNotIn("unregistered", doc)
        # Fundstellen sind nur Dateipfade; Zeilennummern verrutschen bei jeder Änderung und würden die CI grundlos röten.
        self.assertIn("`core/src/example.py`", doc)
        self.assertIn("`core/src/hydrahive/settings/editable.py`", doc)
        self.assertNotRegex(doc, r"\.py:[0-9]+")

    def test_geheimnisse_unterdruecken_env_und_literal(self):
        names = {"HH_JWT_SECRET", "HH_MASTER_KEY", "HH_DATABASE_URL", "HH_API_TOKEN",
                 "HH_PASSWORD", "HH_CUSTOM_AUTH", "HH_PG_MIRROR_DSN", "HH_CONTEXT7_CREDENTIAL"}
        self.source("core/src/example.py", "import os\n" + "\n".join(
            f'os.getenv("{name}", "synthetisch-" "vertraulich")' for name in sorted(names)
        ))
        self.source("core/src/hydrahive/settings/editable.py", '''EDITABLE_SETTINGS = [
    EditableSetting("custom_auth", "HH_CUSTOM_AUTH", "secret", "Gruppe", "Titel", "privater-" "fallback"),
]
''')
        expected, _ = build(self.root, {})
        with patch.dict(os.environ, dict.fromkeys(names, "privater-" "testwert")):
            actual, _ = build(self.root, {})
        # Bei einer Regression keine synthetischen Geheimniswerte in Testlogs ausgeben.
        self.assertTrue(expected == actual, "Die Ausgabe hängt von der Prozessumgebung ab")
        for name in names:
            self.assertIn(f"| `{name}` | Geheimnis |", actual)
        for sentinel in ("synthetisch-vertraulich", "privater-fallback", "privater-testwert"):
            self.assertFalse(sentinel in actual, "Geheimniswert oder -default in der Ausgabe")

    def test_ratsche_meldet_neue_luecke_aber_keine_bestandsluecke(self):
        self.assertEqual(undocumented_new({"HH_ALT", "HH_NEU", "HH_BESCHRIEBEN"},
                         {"HH_BESCHRIEBEN": "Erklärt"}, {"HH_ALT"}), {"HH_NEU"})
