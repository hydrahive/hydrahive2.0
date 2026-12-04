"""Projektfilter für bereits erlaubte Werkzeuge.

seit Kern-Version zwei Punkt eins Punkt null
"""

from hydrahive.api.middleware.auth import AuthPrincipal as _AuthPrincipal
from hydrahive.runner import _project_tool_scope

from .projects import _check_principal, _get_visible

__all__ = ['scope_project_tools']


def scope_project_tools(
    project_id: str | None, local_tools: list[str], mcp_servers: list[str], *, principal: _AuthPrincipal,
) -> tuple[list[str], list[str]]:
    """Filtert nur vorhandene Freigaben; ein nicht sichtbares Projekt gibt nichts frei.

    Ohne Projekt (None) bleiben die vom Aufrufer bereits geprüften Listen gleich.
    Der principal kommt aus der Kern-Authentifizierung.

    seit Kern-Version zwei Punkt eins Punkt null
    """
    if project_id is None:
        _check_principal(principal)
        return _project_tool_scope.scope_tools(None, local_tools, mcp_servers)
    project = _get_visible(project_id, principal)
    if project is None:
        return [], []
    return _project_tool_scope.scope_tools(project, local_tools, mcp_servers)
