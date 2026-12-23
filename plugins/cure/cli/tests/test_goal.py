"""``goal.tier``: the tier named in the Rules section of a goal file."""
from __future__ import annotations

import pytest

from cure_job.goal import missing_paths, newer_writer, open_items, tier, version_key, writer_version


def goal(*rules: str, before: str = "") -> str:
    return f"# Goal\n\n{before}## Rules\n\n" + "\n".join(rules) + "\n\n## Done when\n\n- x\n"


@pytest.mark.parametrize("line, expected", [
    ("- Tier: Light.", "Light"),
    ("Tier: Full", "Full"),
    ("- Tier: Solo", "Solo"),
])
def test_tier_reads_the_word_with_or_without_a_dash(line, expected):
    assert tier(goal(line)) == expected


def test_tier_ignores_a_line_outside_the_rules_section():
    text = "# Goal\n\nTier: Full\n\n## Rules\n\n- other\n\n## Done when\n\n- Tier: Light\n"
    assert tier(text) is None


def test_tier_is_none_without_a_rules_section():
    assert tier("# Goal\n\n- Tier: Full\n") is None


def test_tier_is_none_for_an_unknown_word():
    assert tier(goal("- Tier: Huge.")) is None


def test_tier_is_none_for_a_lowercase_word():
    assert tier(goal("- Tier: light")) is None


def test_tier_takes_the_first_tier_line():
    assert tier(goal("- Tier: Light.", "- Tier: Full.")) == "Light"


def test_tier_does_not_skip_an_unknown_first_line():
    assert tier(goal("- Tier: Huge.", "- Tier: Full.")) is None


def test_missing_paths_ignores_a_trailing_glob_star_on_an_existing_file(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "cure-job").touch()
    (tmp_path / "rules.md").touch()
    text = f"Bash({tmp_path}/bin/cure-job:*) and {tmp_path}/rules.md**"
    assert missing_paths(text, tmp_path) == []


def test_open_items_counts_a_non_empty_open_section_after_an_empty_openapi_section():
    assert open_items("# Goal\n\n## OpenAPI\n\n## Open questions\n\n- one\n") == 1


CACHE = "/home/u/.claude/plugins/cache/zagrichanskiy/cure"
RULES_LINE = "Before work item 1, read {root}/{version}/skills/goal/rules.md in full."


@pytest.mark.parametrize("text, expected", [
    (RULES_LINE.format(root=CACHE, version="1.10.0"), "1.10.0"),
    ("  " + RULES_LINE.format(root="`" + CACHE, version="2.0.1"), "2.0.1"),
    (RULES_LINE.format(root=CACHE, version="latest"), None),
    ("no root", None),
    (f"{CACHE}/9999.0.0/skills/goal/rules.md quoted elsewhere", None),
    (f"see {CACHE}/9999.0.0/x\n" + RULES_LINE.format(root=CACHE, version="1.2.3"), "1.2.3"),
])
def test_writer_version_is_read_only_from_the_read_first_rules_line(text, expected):
    assert writer_version(text) == expected


@pytest.mark.parametrize("text, own, newer", [
    (RULES_LINE.format(root=CACHE, version="9999.0.0"), "1.2.3", "9999.0.0"),
    (RULES_LINE.format(root=CACHE, version="1.2.3"), "1.2.3", None),
    (RULES_LINE.format(root=CACHE, version="1.2.2"), "1.2.3", None),
    (RULES_LINE.format(root=CACHE, version="9999.0.0"), None, None),
    (RULES_LINE.format(root=CACHE, version="9999.0.0"), "main", None),
    (f"{CACHE}/9999.0.0/skills/goal/rules.md", "1.2.3", None),
])
def test_newer_writer_names_a_newer_version_only_when_both_versions_read(text, own, newer):
    assert newer_writer(text, own) == newer


def test_version_key_reads_only_dotted_numbers():
    assert version_key("1.10.2") == (1, 10, 2) and version_key("1.a") is None and version_key(None) is None
