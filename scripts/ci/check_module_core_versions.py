"""Prüft die Wurzel-Manifeste der Module gegen diesen Kern, ohne Backends zu importieren."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from hydrahive._version import __version__
from hydrahive.modules.manifest import ManifestError, ModuleManifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modules_repo", type=Path)
    root = parser.parse_args().modules_repo
    # Nur Modul-Manifeste (<modul>/manifest.json), nicht z. B. Vendor-Manifeste.
    paths = sorted(root.glob("*/manifest.json"))
    if not paths:
        print(f"Keine Modul-Manifeste gefunden: {root}", file=sys.stderr)
        return 1

    failures = 0
    for path in paths:
        try:
            manifest = ModuleManifest.load(path)
            if manifest.requires_newer_core(__version__):
                raise ManifestError(f"Core {manifest.min_core_version} benötigt, installiert: {__version__}")
        except ManifestError as exc:
            print(f"{path.relative_to(root)}: {exc}", file=sys.stderr)
            failures += 1

    print(f"Core {__version__}: {len(paths) - failures}/{len(paths)} Modul-Manifeste kompatibel.")
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main())
