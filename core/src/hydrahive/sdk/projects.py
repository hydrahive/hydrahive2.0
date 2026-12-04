"""Projekt-Workspaces und lesbare Projektsicht für Module.

seit Kern-Version zwei Punkt eins Punkt null
"""

import re as _re
from dataclasses import dataclass as _dataclass
from pathlib import Path as _Path

from hydrahive.api.middleware.auth import AuthPrincipal as _AuthPrincipal
from hydrahive.projects import _config_io, _members_model, _paths

__all__ = ['ProjectSummary', 'workspace_path', 'ensure_workspace', 'get_project', 'list_projects']
_PROJECT_ID = _re.compile(r'[A-Za-z0-9_-]+')


@_dataclass(frozen=True, slots=True)
class ProjectSummary:
    """Lesesicht ohne Rohkonfiguration oder Zugangsdaten.

    seit Kern-Version zwei Punkt eins Punkt null
    """

    id: str
    name: str
    description: str
    status: str


def _check_principal(principal: _AuthPrincipal) -> None:
    if not isinstance(principal, _AuthPrincipal):
        raise TypeError('principal must be an authenticated AuthPrincipal')
    if not principal.user_id or not principal.username:
        raise ValueError('principal must identify an authenticated user')


def _get_visible(project_id: str, principal: _AuthPrincipal) -> dict | None:
    _check_principal(principal)
    if not _PROJECT_ID.fullmatch(project_id):
        return None
    config = _config_io.get(project_id)
    if config is not None and (principal.role == 'admin' or _members_model.is_member(config, principal.username)):
        return config
    return None


def _summary(config: dict) -> ProjectSummary:
    return ProjectSummary(
        id=config['id'], name=config['name'], description=config['description'], status=config['status'],
    )


def workspace_path(project_id: str) -> _Path:
    """Pfad ohne Anlegen; der Aufrufer muss den Projektzugriff vorher prüfen.

    seit Kern-Version zwei Punkt eins Punkt null
    """
    if not _PROJECT_ID.fullmatch(project_id):
        raise ValueError('invalid project ID')
    return _paths.workspace_path(project_id)


def ensure_workspace(project_id: str) -> _Path:
    """Workspace idempotent anlegen; der Aufrufer prüft den Zugang vorher.

    seit Kern-Version zwei Punkt eins Punkt null
    """
    if not _PROJECT_ID.fullmatch(project_id):
        raise ValueError('invalid project ID')
    return _paths.ensure_workspace(project_id)


def get_project(project_id: str, *, principal: _AuthPrincipal) -> ProjectSummary | None:
    """Sichtbares Projekt oder None; principal kommt aus der Kern-Authentifizierung.

    seit Kern-Version zwei Punkt eins Punkt null
    """
    config = _get_visible(project_id, principal)
    return None if config is None else _summary(config)


def list_projects(*, principal: _AuthPrincipal) -> list[ProjectSummary]:
    """Sichtbare Projekte für einen aus der Kern-Authentifizierung erhaltenen principal.

    seit Kern-Version zwei Punkt eins Punkt null
    """
    _check_principal(principal)
    configs = _config_io.list_all() if principal.role == 'admin' else _config_io.list_for_user(principal.username)
    return [_summary(config) for config in configs]
