"""Verträge der ersten Backend-SDK-Oberfläche."""
from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import pkgutil
import re
import uuid
from pathlib import Path

import pytest

from hydrahive import sdk
from hydrahive.api.middleware.auth import AuthPrincipal
from hydrahive.db import _utils
from hydrahive.llm import _config
from hydrahive.projects import _config_io, _paths
from hydrahive.runner import _project_tool_scope


@pytest.fixture
def project_data(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths.settings, 'data_dir', tmp_path)
    for key, creator, members in (
        ('mine', 'alice', []), ('shared', 'bob', ['alice']), ('foreign', 'bob', []),
    ):
        path = _paths.config_path(key)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({
            'id': key, 'name': key.title(), 'created_by': creator, 'members': members,
            'git_token': 'fixture-only', 'git_repos': {'repo': {'git_token': 'fixture-only'}},
            'metadata': {'internal': 'fixture-only'},
        }))
    return tmp_path


@pytest.fixture
def alice():
    return AuthPrincipal(user_id='alice-id', username='alice', role='user')


def test_uuid7_shares_legacy_sequence(monkeypatch):
    monkeypatch.setattr(_utils.time, 'time', lambda: 1700000000.0)
    monkeypatch.setattr(_utils, '_last_ms', 0)
    monkeypatch.setattr(_utils, '_last_seq', 0)
    values = [_utils.uuid7(), sdk.ids.uuid7(), _utils.uuid7(), sdk.ids.uuid7()]
    parsed = [uuid.UUID(value) for value in values]
    assert all(value.version == 7 for value in parsed)
    assert values == sorted(set(values))
    assert all(b.int >> 64 == (a.int >> 64) + 1 for a, b in zip(parsed, parsed[1:]))


def test_now_iso_matches_legacy_timestamp(monkeypatch):
    from datetime import datetime

    class FixedClock:
        @staticmethod
        def now(tz):
            return datetime(2030, 1, 2, 3, 4, 5, 678900, tzinfo=tz)

    monkeypatch.setattr(_utils, 'datetime', FixedClock)
    assert sdk.time.now_iso() == _utils.now_iso() == '2030-01-02T03:04:05.678+00:00'


def test_workspace_path_does_not_create(project_data):
    path = sdk.projects.workspace_path('mine')
    assert path == _paths.workspace_path('mine') == project_data / 'workspaces/projects/mine'
    assert not path.exists()


def test_ensure_workspace_is_idempotent_and_keeps_permissions(project_data):
    path = sdk.projects.ensure_workspace('mine')
    assert path.is_dir()
    assert path.stat().st_mode & 0o7777 == 0o2775
    assert path == sdk.projects.ensure_workspace('mine') == _paths.ensure_workspace('mine')
    assert path.stat().st_mode & 0o7777 == 0o2775


@pytest.mark.parametrize('bad_id', ['', '.', '..', '../mine', '/mine', 'foo/bar', 'foo\\bar'])
def test_workspace_and_project_reads_reject_unsafe_ids(project_data, alice, bad_id):
    with pytest.raises(ValueError):
        sdk.projects.workspace_path(bad_id)
    with pytest.raises(ValueError):
        sdk.projects.ensure_workspace(bad_id)
    assert sdk.projects.get_project(bad_id, principal=alice) is None


def test_get_project_returns_typed_public_view(project_data, alice):
    summary = sdk.projects.get_project('mine', principal=alice)
    legacy = _config_io.get('mine')
    assert isinstance(summary, sdk.projects.ProjectSummary)
    assert dataclasses.asdict(summary) == {key: legacy[key] for key in ('id', 'name', 'description', 'status')}
    assert 'git_token' not in {field.name for field in dataclasses.fields(summary)}
    assert not hasattr(summary, 'git_token')


def test_get_project_hides_foreign_and_missing_projects(project_data, alice):
    assert sdk.projects.get_project('foreign', principal=alice) is None
    assert sdk.projects.get_project('missing', principal=alice) is None
    assert sdk.projects.get_project('shared', principal=alice).id == 'shared'


def test_list_projects_matches_legacy_membership_and_admin(project_data, alice):
    admin = AuthPrincipal(user_id='admin-id', username='admin', role='admin')
    assert [p.id for p in sdk.projects.list_projects(principal=alice)] == [
        p['id'] for p in _config_io.list_for_user('alice')
    ] == ['mine', 'shared']
    assert [p.id for p in sdk.projects.list_projects(principal=admin)] == [
        p['id'] for p in _config_io.list_all()
    ] == ['foreign', 'mine', 'shared']
    assert sdk.projects.get_project('foreign', principal=admin).id == 'foreign'


def test_project_reads_require_principal(project_data):
    with pytest.raises(TypeError):
        sdk.projects.list_projects()
    with pytest.raises(TypeError):
        sdk.projects.get_project('mine', principal=('alice', 'admin'))
    with pytest.raises(TypeError):
        sdk.projects.list_projects(principal=None)
    with pytest.raises(ValueError):
        sdk.projects.list_projects(principal=AuthPrincipal(user_id='', username='', role='admin'))


def test_scope_project_tools_matches_legacy_filter_and_fails_closed(project_data, alice):
    config = _config_io.get('mine')
    path = _paths.config_path('mine')
    local = ['file_read', 'plugin__extra__tool']
    servers = ['one', 'two']
    for execution, expected in (
        ({'mode': 'host'}, (local, ['one'])),
        ({'mode': 'container', 'container': 'sandbox', 'user': 1000}, (['file_read'], [])),
        ({'mode': 'broken'}, ([], [])),
    ):
        config.update(execution=execution, mcp_server_ids=['one'])
        path.write_text(json.dumps(config))
        assert sdk.tools.scope_project_tools('mine', local, servers, principal=alice) == (
            _project_tool_scope.scope_tools(config, local, servers)
        ) == expected
    assert sdk.tools.scope_project_tools('foreign', local, servers, principal=alice) == ([], [])
    assert sdk.tools.scope_project_tools(None, local, servers, principal=alice) == (local, servers)


def test_get_default_model_matches_legacy_and_rejects_bad_purpose(tmp_path, monkeypatch):
    path = tmp_path / 'llm.json'
    monkeypatch.setattr(_config.settings, 'llm_config', path)
    monkeypatch.setattr(_config, '_config_cache', None)
    path.write_text(json.dumps({'default_model': 'fixture-model'}))
    assert sdk.llm.get_default_model('chat') == _config.get_default('chat') == 'fixture-model'
    assert sdk.llm.get_default_model('embed') == _config.get_default('embed') == ''
    with pytest.raises(ValueError, match='unbekannter Zweck'):
        sdk.llm.get_default_model('unknown')


def test_sdk_public_names_match_spec_and_backend_scope():
    # Spec D1 benennt Pfade direkt oder als Kurzform in derselben Tabellenzeile.
    root = Path(__file__).resolve().parents[2]
    spec = (root / 'docs/specs/modul-sdk.md').read_text(encoding='utf-8')
    table = spec.split('### Backend: `hydrahive.sdk`', 1)[1].split('### Frontend:', 1)[0]
    declared = set()
    for row in table.splitlines():
        columns = row.split('|')
        if len(columns) < 4 or '`hydrahive.sdk.' not in columns[2]:
            continue
        for group in re.findall(r'`hydrahive\.sdk\.[\w.]+`(?:, `[\w]+`)*', columns[2]):
            first, *short_names = re.findall(r'`([\w.]+)`', group)
            area, name = first.removeprefix('hydrahive.sdk.').split('.')
            declared.update(f'{area}.{item}' for item in (name, *short_names))
    assert '`ProjectSummary`' in table
    declared.add('projects.ProjectSummary')
    deferred = {'llm.resolve_media_workflow', 'llm.list_media_backends', 'llm.generate_media'}
    assert deferred <= declared
    expected = declared - deferred
    modules = {name for _, name, _ in pkgutil.iter_modules(sdk.__path__) if not name.startswith('_')}
    assert modules == set(sdk.__all__) == {name.split('.')[0] for name in expected}
    assert {name for name in vars(sdk) if not name.startswith('_')} == modules
    actual = set()
    for area in modules:
        module = importlib.import_module(f'hydrahive.sdk.{area}')
        assert set(module.__all__) == {name for name in vars(module) if not name.startswith('_')}
        for name in module.__all__:
            actual.add(f'{area}.{name}')
            assert 'seit Kern-Version zwei Punkt eins Punkt null' in inspect.getdoc(getattr(module, name)).splitlines()
    assert actual == expected


def test_sdk_does_not_define_a_numeric_core_version():
    for path in Path(sdk.__file__).parent.rglob('*.py'):
        assert not re.search(r'\b[0-9]+\.[0-9]+\.[0-9]+\b', path.read_text(encoding='utf-8')), path
