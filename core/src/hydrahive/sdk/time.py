"""Einheitliches Zeitformat des Kerns.

seit Kern-Version zwei Punkt eins Punkt null
"""

from hydrahive.db import _utils

__all__ = ['now_iso']


def now_iso() -> str:
    """Aktueller ISO-8601-UTC-Zeitstempel mit Millisekunden.

    seit Kern-Version zwei Punkt eins Punkt null
    """
    return _utils.now_iso()
