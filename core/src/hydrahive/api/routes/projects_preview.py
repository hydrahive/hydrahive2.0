"""Testseite eines Projekts: Port, Status, Anmeldung (ziele/projekt-testumgebung.md §3 Weg B, §4; E1a + E2).

- ``router`` (HydraHive-Login, Projekt-Leserecht): ``GET /api/projects/{id}/preview`` und ``POST …/preview/open``.
- ``gate_router`` (ohne Login, Bremse je Client-Adresse): ``/api/project-preview/login`` löst das Ticket ein und setzt
  das Cookie; ``/api/project-preview/auth`` ist das Prüf-Ziel für nginx auth_request (200 + ``X-Preview-Port`` des
  Projekts aus dem Cookie). Die Durchreiche (nginx) steht in installer/lib/nginx-project-preview.sh.

E2: Antworten tragen den Grund im Header ``X-Preview-Reason`` mit (Status bleibt wie bisher 401, damit bestehende
Clients/Tests unverändert funktionieren – ``$upstream_http_x_preview_reason`` liest nginx aus der auth_request-Antwort
und zeigt statt nacktem 401/403 eine erklärende Seite je Grund). Status trennt „Dienst antwortet“ (``running``, reiner
TCP-Connect) von „Browserzugang möglich“ (``browser_reachable``, abhängig von Zugangs-Modus + Adresse der Anfrage).
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse

from hydrahive.api.middleware.auth import AuthPrincipal, require_principal
from hydrahive.api.middleware.client_ip import client_ip
from hydrahive.api.middleware.errors import coded
from hydrahive.api.middleware.inbound_ratelimit import check_rate
from hydrahive.projects import config as project_config
from hydrahive.projects import preview_access, preview_auth, preview_port

router = APIRouter(prefix="/api/projects", tags=["projects"])
GATE_RATE_LIMIT = 240          # Anfragen je Client-Adresse und Minute (Seite + Bilder + Skripte laufen alle hier durch)


def _rate_key(addr: str) -> str:
    """IPv6 je /56 zählen – sonst füllt ein Angreifer mit einem einzigen Präfix die gemeinsame Tabelle (#904 B2)."""
    import ipaddress
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return f"project-preview:{addr}"
    if ip.version == 6:
        return f"project-preview:{ipaddress.ip_network(f'{ip}/56', strict=False)}"
    return f"project-preview:{ip}"


def _gate(request: Request) -> Response | None:
    """Erst Netz (billig, ohne Tabelle), dann Drosselung – fremde Netze im Modus privat zählen nicht mit (#904 B2).
    nginx drosselt zusätzlich vorher (limit_req)."""
    direct = request.client.host if request.client else ""
    if not preview_access.gate_allows(request.headers.get(preview_access.HOME_HEADER), direct):
        return _denied("net_denied")
    allowed, retry_after = check_rate(_rate_key(client_ip(request)), limit=GATE_RATE_LIMIT)
    if not allowed:
        raise coded(status.HTTP_429_TOO_MANY_REQUESTS, "rate_limited", retry_after=retry_after)
    return None


def _single_cookie(request: Request) -> bool:
    """Genau EIN hh_project_preview-Cookie: nginx liest bei Duplikaten den ersten, Starlette den letzten Wert – mit
    zwei Werten ließe sich eine gültige Prüfung unter einem fremden Cache-Schlüssel ablegen (#904 B3)."""
    raw = request.headers.get("cookie", "")
    return sum(1 for part in raw.split(";") if part.strip().split("=", 1)[0] == preview_auth.COOKIE) <= 1


gate_router = APIRouter(prefix="/api/project-preview", tags=["projects"])


def _project(project_id: str, p: AuthPrincipal) -> dict:
    from hydrahive.api.routes._project_route_helpers import check_project_access
    project = project_config.get(project_id)
    if not project:
        raise coded(status.HTTP_404_NOT_FOUND, "project_not_found")
    check_project_access(project, p.username, p.role, "read")
    return project


def _port(project_id: str) -> int:
    try:
        return preview_port.ensure(project_id)
    except preview_port.PreviewPortError as exc:
        raise coded(status.HTTP_503_SERVICE_UNAVAILABLE, exc.code) from None


def _denied(reason: str) -> Response:
    return Response(status_code=status.HTTP_401_UNAUTHORIZED, headers={"X-Preview-Reason": reason})


@router.get("/{project_id}/preview")
def preview_status(project_id: str, request: Request,
                    p: Annotated[AuthPrincipal, Depends(require_principal)]) -> dict:
    """``running``: Dienst antwortet (TCP-Connect). ``browser_reachable``: Zugangs-Modus + Adresse DIESER Anfrage
    erlauben einem Browser mit derselben Adresse den Zugriff auf die Durchreiche (T08: getrennte Zustände)."""
    _project(project_id, p)
    port = _port(project_id)
    return {
        "port": port,
        "running": preview_port.running(port),
        "access": preview_access.preview_access(),
        "proxy_port": preview_access.preview_proxy_port(),
        "browser_reachable": preview_access.browser_reachable(client_ip(request)),
    }


@router.post("/{project_id}/preview/open")
def preview_open(project_id: str, p: Annotated[AuthPrincipal, Depends(require_principal)]) -> dict:
    """Einmal-Ticket (60 s) für die Durchreiche. Den Link baut die Oberfläche (E1c) aus Ticket und Durchreiche."""
    _project(project_id, p)
    port = _port(project_id)
    return {"ticket": preview_auth.new_ticket(p.user_id, project_id), "expires_in": preview_auth.TICKET_TTL,
            "port": port}


@gate_router.get("/login")
def preview_login(request: Request, t: Annotated[str, Query(min_length=1, max_length=128)]) -> Response:
    """Grund steht in ``X-Preview-Reason`` (Header, nicht Body) – Fehler-Wächter W3 lässt im Body nur ``code``
    (keine ``params``) zu; die nginx-Login-Seite (installer/lib/nginx-project-preview.sh) liest ohnehin den Header,
    kein eigener Browser-Request auf diese Route."""
    if (blocked := _gate(request)) is not None:
        return blocked                    # Ticket bleibt unverbraucht – im erlaubten Netz erneut öffnen
    got, reason = preview_auth.redeem_detailed(t)
    if got is None:
        return _denied(reason)
    r = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    r.set_cookie(preview_auth.COOKIE, preview_auth.issue_cookie(*got), max_age=preview_auth.MAX_AGE, path="/",
                 httponly=True, secure=True, samesite="lax")
    return r


@gate_router.get("/auth")
def preview_check(request: Request, hh_project_preview: Annotated[str | None, Cookie()] = None) -> Response:
    """nginx fragt hier vor jeder Anfrage an die Testseite (auth_request, installer/lib/nginx-project-preview.sh).

    Das Projekt kommt aus dem signierten Cookie, nicht aus der Adresse (wie Vibe): Ein Pfad-Präfix bricht Seiten mit
    absoluten Pfaden, Subdomains brauchen DNS, ein Port je Projekt bräuchte bei jedem Projekt ein nginx-Reload.
    Signatur, Ablauf und Mitgliedschaft werden bei jeder Anfrage geprüft. Grenze: pro Browser gilt das zuletzt
    geöffnete Projekt (ein Cookie für alle Projekte auf diesem Port).

    Status bleibt für JEDEN Verweigerungsgrund 401 (nginx kennt nur ``error_page 401`` für diese Prüfstelle) – den
    GRUND trägt ``X-Preview-Reason``: ``net_denied`` | ``session_missing`` | ``session_expired`` | ``access_revoked``
    | ``port_unassigned``. Die erklärende Seite (nginx) liest den Grund und zeigt den passenden Text.

    Netz: nginx meldet per ``X-HH-Preview-Home`` (überschreibend, aus seiner festen ``geo``-Liste), ob die Adresse im
    Heimnetz liegt; die Entscheidung mit der LIVE-Einstellung fällt hier (preview_access.gate_allows).
    """
    if (blocked := _gate(request)) is not None:
        return blocked
    if not _single_cookie(request):
        return _denied("session_missing")
    pid, reason = preview_auth.project_from_detailed(hh_project_preview)
    if pid is None:
        return _denied(reason)
    port = preview_port.stored(project_config.get(pid))
    if port is None:                      # z. B. Bereich geändert: „Testseite öffnen“ vergibt den Port neu
        return _denied("port_unassigned")
    return Response(status_code=status.HTTP_200_OK, headers={"X-Preview-Port": str(port)})
