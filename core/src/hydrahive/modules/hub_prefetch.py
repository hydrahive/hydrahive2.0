"""Hub-Cache für Install/Update füllen (Review-Welle 1, Etappe D).

Aufruf (als Dienstnutzer, mit gesetztem HH_DATA_DIR):
    .venv/bin/python -m hydrahive.modules.hub_prefetch

Klont bzw. aktualisiert den Modul-Hub nach settings.module_hub_cache (wie
hub_client.refresh). Danach kann loader.ensure_required_bundled_modules() das
Pflichtmodul `tasks` auch ohne Netz reparieren. Fehler sind nie fatal: Exit 0,
damit Install/Update nicht abbricht; die Lage steht im Log.
"""
from __future__ import annotations

import logging
import sys


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from hydrahive.modules import hub_client
    from hydrahive.modules.loader import REQUIRED_BUNDLED_MODULES, _hub_source, _manifest_version
    from hydrahive.settings import settings

    hub_client.refresh()
    for module_id in REQUIRED_BUNDLED_MODULES:
        src = _hub_source(module_id)
        if src is None:
            print(f"Modul-Hub-Cache: Pflichtmodul {module_id} fehlt in {settings.module_hub_cache} "
                  "(Hub nicht erreichbar?) – Notfall-Reparatur erst nach erfolgreichem Abruf möglich.")
        else:
            print(f"Modul-Hub-Cache bereit: {module_id} {_manifest_version(src)} in {settings.module_hub_cache}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
