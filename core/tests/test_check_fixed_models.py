"""CI-Prüfung gegen feste Modellnamen in Modulen (Plan E5)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_fixed_models.py"
_spec = importlib.util.spec_from_file_location("check_fixed_models", _SCRIPT)
cfm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cfm)


def test_findet_festes_modell(tmp_path):
    (tmp_path / "a.py").write_text('x = create(llm_model="claude-haiku-4-5")\n')
    assert len(cfm.scan([tmp_path])) == 1


def test_begruendung_und_tests_ausgenommen(tmp_path):
    (tmp_path / "a.py").write_text('m = complete(model="claude-x")  # feste-modell-id: nur Demo\n')
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "t.py").write_text('model="claude-x"\n')
    assert cfm.scan([tmp_path]) == []


def test_fehlender_ordner_wird_uebersprungen(tmp_path, capsys):
    # Seit Etappe D (Review 29.11.2026) hat der Kern keinen modules/-Ordner mehr; die
    # Module liegen in hydrahive2-modules. Der Standardaufruf darf daran nicht scheitern.
    assert cfm.main([str(tmp_path / "gibt-es-nicht")]) == 0
    assert "Keine festen Modellnamen" in capsys.readouterr().out
