"""Verify cross-harness sports-coach skill structure and symlinks."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANONICAL = ROOT / ".agents" / "skills" / "sports-coach"
CANONICAL_DAILY = ROOT / ".agents" / "skills" / "daily-sync-coach"

HARNESS_ROOTS = (
    ".agents/skills",
    ".claude/skills",
    ".cursor/skills",
    ".opencode/skills",
    ".pi/skills",
    ".github/skills",
    ".gemini/skills",
    ".windsurf/skills",
)
HARNESS_SKILL_DIRS = tuple(f"{h}/sports-coach" for h in HARNESS_ROOTS)
HARNESS_DAILY_SKILL_DIRS = tuple(f"{h}/daily-sync-coach" for h in HARNESS_ROOTS)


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

    daily_mdc = ROOT / ".cursor" / "rules" / "daily-sync-coach.mdc"
    assert daily_mdc.is_file()
    assert ".agents/skills/daily-sync-coach/SKILL.md" in daily_mdc.read_text(encoding="utf-8")


def test_daily_sync_coach_skill_and_symlinks():
    skill_md = CANONICAL_DAILY / "SKILL.md"
    assert skill_md.is_file()
    text = skill_md.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    assert "name: daily-sync-coach" in text
    assert "description:" in text
    assert "garminpy sync --json" in text
    assert "coach context" in text
    assert "coach checkin save" in text
    assert "--ui-from" in text
    assert "--force" in text
    assert (CANONICAL_DAILY / "../sports-coach/references/checkin_schema.md").resolve().is_file()
    assert (CANONICAL_DAILY / "../sports-coach/references/report_schema.md").resolve().is_file()

    expected = skill_md.resolve()
    for rel in HARNESS_DAILY_SKILL_DIRS:
        p = ROOT / rel / "SKILL.md"
        assert p.is_file(), f"Missing skill at {rel}"
        assert p.resolve() == expected, f"{rel} does not resolve to canonical daily-sync-coach skill"
