"""Migrationshinweise gemäß docs/specs/modul-sdk.md, keine Importumschreibung."""

PYTHON = {
    'hydrahive.projects._paths': {
        'workspace_path': 'projects.workspace_path',
        'ensure_workspace': 'projects.ensure_workspace',
        'WORKSPACE_DIR_MODE': 'projects.ensure_workspace (statt direkter Modusprüfung)',
    },
    'hydrahive.db._utils': {'uuid7': 'ids.uuid7', 'now_iso': 'time.now_iso'},
    'hydrahive.llm._config': {'get_default_model': 'llm.get_default_model'},
    'hydrahive.projects._config_io': {'get_project': 'projects.get_project', 'list_projects': 'projects.list_projects'},
    'hydrahive.runner._project_tool_scope': {
        'scope_project_tools': 'tools.scope_project_tools',
        'CONTAINER_ALLOWED': 'tools.scope_project_tools (statt Zugriff auf die interne Liste)',
    },
}

# Kein stabiler Export versprochen: das Frontend-SDK ist hier erst geplant.
FRONTEND = {
    '@/shared/api-client': 'api',
    '@/shared/files': 'Datei-Funktionen (konkreten Vertrag prüfen)',
    '@/features/auth/useAuthStore': 'useSession für Lesesicht; api für Requests',
    '@/features/cockpit/CockpitTopbar': 'CockpitTopbar',
    '@/features/cockpit/CockpitShell': 'CockpitShell',
    '@/features/cockpit/admin/ui/AdminDialog': 'AdminDialog',
    '@/modules/types': 'benötigte Modultypen',
}


def sdk_hint(hit) -> str:
    if hit.kind.startswith('frontend:'):
        feature = FRONTEND.get(hit.target)
        component = hit.target.rsplit('/', 1)[-1]
        if not feature and component in {'HelpButton', 'moduleIcon'}:
            feature = component
        return f'SDK-Ersatz: @/sdk (geplant: {feature})' if feature else 'kein SDK-Ersatz'
    exports = PYTHON.get(hit.target, {})
    names = hit.names
    whole_module = not names or names == ('*',) or (len(names) == 1 and hit.target.endswith('.' + names[0]))
    if whole_module:
        names = tuple(exports)
    if not names or not exports:
        return 'kein SDK-Ersatz'
    return '; '.join(
        f'SDK-Ersatz: hydrahive.sdk.{exports[name]}' if name in exports else f'{name}: kein SDK-Ersatz'
        for name in names
    )
