# Contributing to HydraHive2

> Vor dem ersten Commit: `SPEC.md` lesen — sie enthält die verbindliche
> Produktspezifikation. Arbeitsregeln (Datei-Größe, Co-location, Permissions,
> was-nicht-zu-tun) sind unten in diesem Dokument zusammengefasst.

---

## Git-Workflow

```bash
# Vor jedem Push: erst pullen
git pull --rebase

# Staged files einzeln — nie git add -A
git add core/src/hydrahive/some_file.py

# Commit
git commit -m "fix(auth): kurze Beschreibung was und warum"

# Push
git push
```

Git-Befehle immer im Repo-Root (`/home/<user>/hydrahive2/` bzw. wo `.git/` liegt).

### Commit-Message-Konventionen

Format: `<type>(<scope>): <kurze Beschreibung>`

**Types:** `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `ci`, `chore`, `style`

**Beispiele:**
```
fix(memory): Re-Crystallize per force=True + append-only Versioning (#114)
feat(auth): Login-Lockout per IP zusätzlich zu per User
refactor(runner): runner.py 271 → 212 + 3 Sub-Module
test(memory): 32 Tests für Memory v2 Store-Logic
```

Issues schließen via Trailer: `Closes #123`. SPEC.md wird in
**standalone-Commits** gepflegt — Pre-Commit-Hook (`installer/git-hooks/pre-commit`)
erzwingt das.

---

## Tests

```bash
pip install -e "core/[dev]"         # einmalig: Test-Extras pytest-xdist + pytest-asyncio
cd core
python -m pytest -n auto            # ganze Suite, parallel
python -m ruff check src tests
```

`pytest` selbst ist Laufzeit-Abhängigkeit (harness_bench startet es im Betrieb).
`pytest-xdist` und `pytest-asyncio` stehen in `core/pyproject.toml` unter
`[project.optional-dependencies] dev` – eine Produktions-Installation ohne `[dev]`
hat sie nicht. Ruff ist nicht Teil der Extras (`pip install ruff`).

**Immer aus `core/` heraus starten.** Die pytest-Option `pythonpath = ["src"]`
ist relativ zur rootdir und sorgt dafür, dass die Tests gegen den Code **dieses
Repos** laufen. Ohne sie gewinnt eine anderswo installierte hydrahive-Version
(z.B. der editable-Install unter `/opt/hydrahive2` auf dem Server) — man testet
dann unbemerkt den alten Produktionsstand, und neue Module werfen
`ModuleNotFoundError`, obwohl die Datei direkt daneben liegt.

`tests/test_pytest_uses_repo_source.py` wacht darüber und schlägt fehl, sobald
wieder eine Fremdinstallation importiert wird.

**Frontend:**
```bash
cd frontend
npx tsc --noEmit                                          # TypeScript-Check
```

CI läuft beides auf jeden Push (`.github/workflows/pytest.yml`).

### Test-Konventionen

- Pure Functions — Mock File-IO via `monkeypatch` (siehe `test_memory_bulk.py`,
  `test_observations.py` als Referenz)
- Test-Names beschreiben Verhalten + Erwartung in Deutsch:
  `test_bulk_leere_mappings_returns_0`
- Race-Conditions über `multiprocessing.Process` testen (siehe
  `test_llm_config_rmw.py::test_concurrent_writes_kein_datenverlust`)
- Async via `pytest-asyncio` (`asyncio_mode = "auto"` in `core/pyproject.toml`)


---

## FastAPI-Fehlerformat

Alle API-Fehler haben diese Struktur:

```json
{"detail": {"code": "error_code_string", "params": {}}}
```

In Tests:
```python
assert response.json()["detail"]["code"] == "invalid_credentials"
```

Hilfsfunktionen in `core/tests/conftest.py`: `error_code(response)`,
`bearer(token)`.

---

## Code-Konventionen

### Datei-Größen

**Max ~200 Zeilen pro Datei** — Hard-Limit ~250. Eine Datei = eine
Verantwortung. Wenn drüber: aufteilen, nicht weiterschreiben. Pattern für
Splits siehe Phase-A-Commits (`refactor(...): X → 3 Files`).

Der Dateigrößen-Wächter (`scripts/check_file_size.py`, Workflow „Dateigrößen-Wächter“) prüft `core/src` und
`frontend/src`. Bereits zu große Dateien stehen in `scripts/file_size_baseline.json`; gemeldet werden nur neue
Überschreitungen und Bestandsdateien, die weiter wachsen. Derzeit im Warnmodus (Check bleibt grün).

### Imports & Lazy-Loads

Top-Level-Imports bevorzugen. Lazy-Import nur bei echten Zyklen oder bei
optionalen Dependencies (z.B. `litellm`, `numpy`).

### Logging statt print

Kein `print()` im Produktions-Code. Modul-Logger:
```python
import logging
logger = logging.getLogger(__name__)
```

### Atomic Writes

JSON-Files via Temp + Rename:
```python
tmp = path.with_suffix(path.suffix + ".tmp")
tmp.write_text(json.dumps(data, indent=2))
tmp.replace(path)
```

Concurrent Writers brauchen zusätzlich `fcntl.flock` —
siehe `oauth/_llm_config_rmw.py` als Referenz.

---

## Dateien lesen — gezielt, nicht vollständig

Große Dateien (settings.py, pyproject.toml) enthalten oft hunderte
irrelevante Zeilen. Nutze `grep` oder `file_read` mit dem `grep`-Parameter:

```
file_read(path="settings.py", grep="secret_key|jwt_algorithm")
```

Das gibt nur die relevanten Zeilen zurück — spart Token und Zeit.

---

## Doku-Pflege

- `docs/ARCHITECTURE.md` / `docs/architecture/` — bei neuen Modulen/Verzeichnissen aktualisieren
- `docs/USER_GUIDE.md` — bei nutzerseitigen Änderungen
- `SPEC.md` — **nur mit ausdrücklicher Zustimmung des Maintainers**, standalone-Commit

Architektur-Dokus für Subsysteme liegen in `docs/architecture/`.
