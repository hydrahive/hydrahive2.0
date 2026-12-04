"""Vorschlag für die eigene Kopplungs-Adresse (docs/specs/server-peering.md).

Die Gegenseite erreicht ``/api/peering/`` nur über das Tailnet (nginx erlaubt
nur 100.64.0.0/10 und die Tailscale-IPv6). Eine LAN-Adresse im Kopplungscode
führt still zu 403 – deshalb schlagen wir die Tailscale-IPv4 vor.

Namensvorschlag (docs/specs/instance-identity.md, Etappe 1): `settings.instance_name` statt dem rohen
Tailscale-Hostnamen — der Admin kann den Instanznamen bewusst setzen (z.B. `hydrahome`), und der Partner
sieht denselben Namen, der auch im Systemprompt und im Commit-Autor auftaucht. `instance_name` erfüllt
bereits `[a-z0-9-]{1,32}`, was eine Untermenge von `OwnCodeRequest.name` (`^[A-Za-z0-9._-]+$`, ≤ 64) ist —
keine zweite Normalisierung nötig.
"""
from __future__ import annotations

import ipaddress

_TAILNET_V4 = ipaddress.ip_network("100.64.0.0/10")


def _tailnet_ipv4(ip: object) -> str | None:
    if not isinstance(ip, str):
        return None
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return None
    return ip if addr.version == 4 and addr in _TAILNET_V4 else None


def suggest_from_tailscale(status: dict) -> dict | None:
    """{name, url} aus dem Tailscale-Status – oder None, wenn nicht verbunden.

    `name` kommt aus `settings.instance_name`, nicht aus `status["hostname"]` (Etappe 1).
    """
    if not status.get("connected"):
        return None
    ip = _tailnet_ipv4(status.get("ip"))
    if not ip:
        return None
    from hydrahive.settings import settings

    return {"name": settings.instance_name, "url": f"https://{ip}"}
