"""Grundausstattung automatisch für Buddy und Projekt-Agent, nicht für Spezialisten (Task ac6639d6, Till 28.11.2026).

``areas.BASE_TOOLS`` galt nur als „kein Schalter“, wurde aber nie vergeben (Review #802): Ein Projekt-Agent ohne
help_search konnte die HydraHive-Hilfe nicht lesen. Jetzt ergänzt ``effective_tool_names`` sie für Buddy und
Projekt-Agenten – nach Projekt- und Besitzer-Filter, die weiter greifen.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest

BASE = {"list_skills", "load_skill", "help_search", "help_read", "error_report_prepare", "list_prompts", "get_prompt",
        "save_prompt", "todo_write"}


def _eff(agent, project=None, username="till"):
    from hydrahive.agents.effective_tools import effective_tool_names
    with patch("hydrahive.access.tool_filter.filter_tools", side_effect=lambda u, n: list(n)):
        return effective_tool_names(agent, username=username, project=project)


@pytest.mark.parametrize("agent", [
    {"id": "b", "type": "master", "is_buddy": True, "tools": ["file_read"]},
    {"id": "p", "type": "project", "tools": ["file_read"]},
], ids=["buddy", "projekt"])
def test_buddy_und_projekt_bekommen_grundausstattung(agent):
    got = _eff(agent)
    assert BASE <= set(got)
    assert got[0] == "file_read"                                  # eigene Tools zuerst, Reihenfolge stabil


@pytest.mark.parametrize("agent", [
    {"id": "s", "type": "specialist", "tools": ["file_read"]},
    {"id": "m", "type": "master", "is_buddy": False, "tools": ["file_read"]},
], ids=["spezialist", "anderer-master"])
def test_spezialist_und_andere_bekommen_sie_nicht(agent):
    assert _eff(agent) == ["file_read"]


def test_reihenfolge_fest_und_ohne_duplikate():
    agent = {"id": "p", "type": "project", "tools": ["todo_write", "file_read"]}
    a, b = _eff(agent), _eff(dict(agent))
    assert a == b                                                 # Prompt-Cache: gleiche Liste in jedem Lauf
    assert len(a) == len(set(a))
    assert a[:2] == ["todo_write", "file_read"]


def test_besitzer_filter_greift_auch_fuer_grundausstattung():
    from hydrahive.agents.effective_tools import effective_tool_names
    agent = {"id": "p", "type": "project", "tools": ["file_read"]}
    with patch("hydrahive.access.tool_filter.tool_denied",
               side_effect=lambda u, t: "x" if t == "error_report_prepare" else None):
        got = effective_tool_names(agent, username="anna", project=None)
    assert "error_report_prepare" not in got and "help_search" in got


def test_possible_tools_enthaelt_grundausstattung_fuer_projekt():
    from hydrahive.agents.effective_tools import possible_tool_names
    with patch("hydrahive.agents.tool_pools.tool_pool_for", return_value=[]):
        assert BASE <= possible_tool_names({"id": "p", "type": "project", "tools": []})
        assert not BASE & possible_tool_names({"id": "s", "type": "specialist", "tools": []})


def test_container_allowlist_filtert_auch_grundausstattung():
    """Review #804 (sollte): Im Container-Projekt kommt nur durch, was die Allowlist erlaubt – auch bei der
    Grundausstattung (error_report_prepare und save_prompt fehlen dort, help_search ist erlaubt)."""
    from hydrahive.agents.effective_tools import effective_tool_names
    container = {"id": "p", "mcp_server_ids": [], "allowed_plugins": [],
                 "execution": {"mode": "container", "container": "hh-labor-probe", "workdir": "/work", "user": 1000}}
    with patch("hydrahive.access.tool_filter.filter_tools", side_effect=lambda u, n: list(n)):
        got = effective_tool_names({"id": "p", "type": "project", "tools": ["file_read"]}, username="till",
                                   project=container)
    assert "help_search" in got and "todo_write" in got
    assert "error_report_prepare" not in got and "save_prompt" not in got
