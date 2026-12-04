"""Modellwahl ohne Provider-Konfiguration oder Zugangsdaten.

seit Kern-Version zwei Punkt eins Punkt null
"""

from hydrahive.llm import _config

__all__ = ['get_default_model']


def get_default_model(purpose: str) -> str:
    """Modell-ID zum Zweck oder leer; unbekannter Zweck löst ValueError aus.

    seit Kern-Version zwei Punkt eins Punkt null
    """
    return _config.get_default(purpose)
