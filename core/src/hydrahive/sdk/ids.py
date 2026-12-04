"""Prozessweit zeitlich sortierbare IDs.

seit Kern-Version zwei Punkt eins Punkt null
"""

from hydrahive.db import _utils

__all__ = ['uuid7']


def uuid7() -> str:
    """UUIDv7 als String, mit der prozessweiten Sequenz des Kerns.

    seit Kern-Version zwei Punkt eins Punkt null
    """
    return _utils.uuid7()
