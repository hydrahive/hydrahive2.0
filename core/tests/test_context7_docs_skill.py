from pathlib import Path

from hydrahive.skills.models import parse

SKILL = Path(__file__).resolve().parent.parent / "src/hydrahive/skills/system_defaults/context7-docs.md"


def test_context7_docs_skill_is_parseable_and_requires_tools():
    skill = parse(SKILL.read_text(encoding="utf-8"), scope="system", owner="system")

    assert skill.name == "context7-docs"
    assert skill.tools_required == ["context7_search", "context7_docs"]
    assert "gilt die im Repo installierte Version" in skill.body
    assert "keine geheimnisse" in skill.body.lower()
    assert "context7_api" in skill.body
