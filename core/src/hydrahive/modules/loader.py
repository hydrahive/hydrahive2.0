"""Modul-Discovery + Load.

Wird einmal beim Backend-Start aufgerufen.  Iteriert `settings.modules_dir`,
liest `manifest.json`, importiert `backend/__init__.py`, ruft `register(ctx)`,
wendet Migrationen an.  Fehler eines Moduls blockieren die anderen nicht.
"""
from __future__ import annotations

import importlib.util
import logging
import shutil
import sys
import types
from pathlib import Path

from hydrahive._version import __version__
from hydrahive.modules._manifest_templates import ensure_module_templates
from hydrahive.modules.manifest import ManifestError, ModuleManifest
from hydrahive.modules.context import ModuleContext
from hydrahive.modules.registry import REGISTRY, LoadedModule
from hydrahive.modules.migrations import apply_module_migrations

logger = logging.getLogger(__name__)

# Pflichtmodule, die Core-UI/Features direkt erwarten (sonst 404 im Cockpit).
# Sie bleiben normale Runtime-Module unter settings.modules_dir. Fehlt eines oder
# ist es offensichtlich kaputt (Verzeichnis ohne manifest.json), wird es aus dem
# Modul-Hub repariert. Quelle ist seit Review-Welle 1 (Etappe D) der Hub-Cache
# (settings.module_hub_cache, ein Klon von hydrahive2-modules), den Install und
# Update füllen (`python -m hydrahive.modules.hub_prefetch`). Die frühere Kopie
# 1.0.0 im Kern-Repo (modules/tasks) gibt es nicht mehr.
REQUIRED_BUNDLED_MODULES = ("tasks",)

# Kurzer Timeout für den einmaligen Hub-Abruf beim Start: ohne Netz soll der
# Dienst nicht hängen, sondern mit Warnung weiterstarten.
_START_FETCH_TIMEOUT = 20


def _hub_source(module_id: str) -> Path | None:
    """Modulquelle im Hub-Cache (nur primärer Hub) oder None, wenn nicht vorhanden."""
    from hydrahive.settings import settings

    src = settings.module_hub_cache / module_id
    return src if (src / "manifest.json").is_file() else None


def _fetch_hub_once() -> None:
    """Hub-Cache einmal holen (best effort, kurzer Timeout, Fehler nur loggen)."""
    import subprocess

    from hydrahive.modules import hub_client
    from hydrahive.settings import settings

    old_timeout = hub_client._GIT_TIMEOUT
    hub_client._GIT_TIMEOUT = min(old_timeout, _START_FETCH_TIMEOUT)
    try:
        hub_client._refresh_one(settings.module_hub_cache, settings.module_hub_git_url)
    except (hub_client.HubError, subprocess.TimeoutExpired, OSError) as exc:
        logger.warning("Modul-Hub nicht erreichbar, Pflichtmodule nicht reparierbar: %s", exc)
    finally:
        hub_client._GIT_TIMEOUT = old_timeout


def _manifest_version(module_dir: Path) -> str:
    try:
        return ModuleManifest.load(module_dir / "manifest.json").version
    except (ManifestError, OSError):
        return "?"


def ensure_required_bundled_modules() -> None:
    """Stellt sicher, dass die Pflichtmodule installiert sind.

    Normale installierte Module werden nicht überschrieben. Repariert wird nur,
    wenn das Ziel fehlt oder kein manifest.json enthält. Damit werden User-Daten
    in Modul-DB-Tabellen nicht angefasst und bewusst installierte Modulstände
    bleiben erhalten, während ein kaputtes/leeres Modulverzeichnis keinen 404 für
    Core-Cockpit-Funktionen verursacht.

    Quelle (in dieser Reihenfolge):
      1. Hub-Cache (settings.module_hub_cache) – von Install/Update gefüllt,
         funktioniert ohne Netz.
      2. Ist der Cache leer: einmal den Hub holen (kurzer Timeout).
      3. Sonst Warnung; der Dienst startet trotzdem.
    """
    from hydrahive.settings import settings  # lazy: Settings-Pfade erst zur Laufzeit binden

    settings.modules_dir.mkdir(parents=True, exist_ok=True)
    fetched = False
    for module_id in REQUIRED_BUNDLED_MODULES:
        dst = settings.modules_dir / module_id
        if (dst / "manifest.json").is_file():
            continue
        src = _hub_source(module_id)
        if src is None and not fetched:
            fetched = True
            logger.info("Pflichtmodul '%s' fehlt, Hub-Cache leer: hole Modul-Hub einmal", module_id)
            _fetch_hub_once()
            src = _hub_source(module_id)
        if src is None:
            logger.warning(
                "Pflichtmodul '%s' fehlt und ist im Hub-Cache %s nicht vorhanden: nicht repariert. "
                "Abhilfe: Update ausführen oder unter Einstellungen → Module installieren.",
                module_id, settings.module_hub_cache,
            )
            continue
        if dst.exists():
            shutil.rmtree(dst)
            logger.warning("Kaputtes Pflichtmodul '%s' ohne manifest.json entfernt: %s", module_id, dst)
        shutil.copytree(src, dst, symlinks=False, ignore=shutil.ignore_patterns(".git"))
        logger.warning(
            "Pflichtmodul '%s' Version %s aus dem Modul-Hub repariert: %s → %s",
            module_id, _manifest_version(dst), src, dst,
        )


def _import_backend(module_dir: Path, mid: str) -> types.ModuleType:
    """Importiert backend/__init__.py mit dem Plugin-Loader-Idiom.

    Folgt demselben Idiom wie plugins/loader.py (spec_from_file_location +
    sys.path-Eintrag + sys.modules-Registrierung), damit relative Imports im
    Modul-Backend funktionieren.  Hinweis: der sys.path-Eintrag und der
    sys.modules-Eintrag bleiben für die gesamte Prozess-Laufzeit erhalten;
    das Bereinigen von entfernten Modulen obliegt dem Backend-Neustart
    (by design).
    """
    safe = "hhmod_" + mid.replace("-", "_")
    backend = module_dir / "backend"
    parent = str(backend.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    spec = importlib.util.spec_from_file_location(
        safe, backend / "__init__.py",
        submodule_search_locations=[str(backend)],
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Spec für {backend} nicht erzeugbar")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[safe] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_one(module_dir: Path) -> LoadedModule:
    name = module_dir.name
    try:
        manifest = ModuleManifest.load(module_dir / "manifest.json")
    except ManifestError as e:
        return LoadedModule(name=name, manifest=None, path=module_dir, error=str(e))

    if manifest.requires_newer_core(__version__):
        required = manifest.min_core_version
        return LoadedModule(
            name=name, manifest=manifest, path=module_dir,
            error=f"Modul benötigt Core {required}, installiert ist {__version__}. / "
                  f"Module requires Core {required}, installed: {__version__}.",
        )

    if name.replace("-", "_") != manifest.id.replace("-", "_"):
        logger.warning("Modul-Verzeichnis %r weicht von manifest.id %r ab", name, manifest.id)

    try:
        backend = _import_backend(module_dir, manifest.id)
        register = getattr(backend, "register", None)
        if not callable(register):
            return LoadedModule(
                name=name, manifest=manifest, path=module_dir,
                error="backend/__init__.py hat kein register(ctx)",
            )
        ctx = ModuleContext(manifest.id)
        ensure_module_templates(manifest.id, manifest.templates)
        register(ctx)
        if ctx.migrations_rel:
            apply_module_migrations(manifest.id, module_dir / ctx.migrations_rel)
    except Exception as e:
        logger.exception("Modul '%s' Laden fehlgeschlagen", name)
        return LoadedModule(name=name, manifest=manifest, path=module_dir, error=str(e))

    return LoadedModule(
        name=name, manifest=manifest, path=module_dir, ctx=ctx, loaded=True,
    )


def load_all() -> None:
    """Idempotent: bei Wiederaufruf wird REGISTRY zurückgesetzt."""
    from hydrahive.settings import settings  # lazy: data_dir-Freeze vermeiden

    REGISTRY.clear()
    base = settings.modules_dir
    if not base.is_dir():
        return
    for module_dir in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")):
        loaded = _load_one(module_dir)
        REGISTRY[loaded.name] = loaded
        if loaded.loaded:
            logger.info(
                "Modul '%s' geladen (v%s)", loaded.name, loaded.manifest.version
            )
        else:
            logger.warning("Modul '%s' nicht geladen: %s", loaded.name, loaded.error)
