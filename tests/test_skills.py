"""Verify cross-harness sports-coach skill structure and symlinks."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANONICAL = ROOT / ".agents" / "skills" / "sports-coach"

HARNESS_SKILL_DIRS = (
    ".agents/skills/sports-coach",
    ".claude/skills/sports-coach",
    ".cursor/skills/sports-coach",
    ".opencode/skills/sports-coach",
    ".pi/skills/sports-coach",
    ".github/skills/sports-coach",
    ".gemini/skills/sports-coach",
    ".windsurf/skills/sports-coach",
)


def test_canonical_skill_has_frontmatter_and_references():
    skill_md = CANONICAL / "SKILL.md"
    assert skill_md.is_file()
    text = skill_md.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    assert "name: sports-coach" in text
    assert "description:" in text
    assert (CANONICAL / "references" / "sports_science.md").is_file()
    assert (CANONICAL / "references" / "report_schema.md").is_file()
    assert (CANONICAL / "references" / "checkin_schema.md").is_file()
    assert (CANONICAL / "references" / "glossary.json").is_file()
    assert (CANONICAL / "references" / "benchmarks.json").is_file()
    assert "--force" in text
    assert "glossary.json" in text
    assert "benchmarks.json" in text
    assert "garminpy sync" in text
    assert "coach context" in text
    assert "coach checkin" in text


def test_skill_glossary_matches_ui_package_and_is_offline():
    skill_glos = (CANONICAL / "references" / "glossary.json").read_text(encoding="utf-8")
    pkg_glos = (ROOT / "src" / "garminpy" / "ui" / "glossary.json").read_text(encoding="utf-8")
    assert skill_glos == pkg_glos, "Skill glossary.json and src/garminpy/ui/glossary.json must stay in sync"
    assert "http://" not in skill_glos and "https://" not in skill_glos
    parsed = json.loads(skill_glos)
    assert isinstance(parsed, list) and len(parsed) >= 20


def test_skill_benchmarks_matches_ui_package_and_is_offline():
    skill_bm = (CANONICAL / "references" / "benchmarks.json").read_text(encoding="utf-8")
    pkg_bm = (ROOT / "src" / "garminpy" / "ui" / "benchmarks.json").read_text(encoding="utf-8")
    assert skill_bm == pkg_bm, "Skill benchmarks.json and src/garminpy/ui/benchmarks.json must stay in sync"
    assert "http://" not in skill_bm and "https://" not in skill_bm
    parsed = json.loads(skill_bm)
    assert isinstance(parsed, dict) and "metrics" in parsed and "sportiness_tiers" in parsed


def test_all_harness_paths_resolve_to_canonical_skill():
    expected = (CANONICAL / "SKILL.md").resolve()
    for rel in HARNESS_SKILL_DIRS:
        p = ROOT / rel / "SKILL.md"
        assert p.is_file(), f"Missing skill at {rel}"
        assert p.resolve() == expected, f"{rel} does not resolve to canonical skill"


def test_agents_md_and_cursor_rule_present():
    assert (ROOT / "AGENTS.md").resolve() == (ROOT / "CLAUDE.md").resolve()
    mdc = ROOT / ".cursor" / "rules" / "sports-coach.mdc"
    assert mdc.is_file()
    assert ".agents/skills/sports-coach/SKILL.md" in mdc.read_text(encoding="utf-8")
