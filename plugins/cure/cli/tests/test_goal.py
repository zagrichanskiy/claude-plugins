"""``goal.tier``: the tier named in the Rules section of a goal file."""
from __future__ import annotations

from datetime import timedelta

import pytest

from cure_job.goal import (LAUNCH_AGENTS, LAUNCH_LEASE, LaunchCheck, Start, launch_check, missing_paths, newer_writer, open_items,
                           tier, version_key, writer_version)
from tests.builders import NOW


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
BRIEF = "Brief review: d; {agent}; {rest}\n"


def agents(check, name, at=NOW):
    return getattr(check, name)(LAUNCH_AGENTS, at)


@pytest.mark.parametrize("text, complete", [
    ("## Settled\n" + BRIEF.format(agent="designer", rest="findings: 0"), {"designer"}),
    ("Settled:\n- " + BRIEF.format(agent="architect", rest="findings: 0"), {"architect"}),
    ("## Open\n" + BRIEF.format(agent="designer", rest="findings: 0"), set()),
    ("## Done when\n" + BRIEF.format(agent="designer", rest="findings: 0"), set()),
    ("Before the section\n" + BRIEF.format(agent="designer", rest="findings: 0") + "## Settled\n", set()),
    ("## Settled\n## Open\n" + BRIEF.format(agent="designer", rest="findings: 0"), set()),
    ("Settled:\nDecisions:\n" + BRIEF.format(agent="designer", rest="findings: 0"), set()),
])
def test_launch_check_counts_only_lines_in_the_settled_block(text, complete):
    assert launch_check(text).complete == frozenset(complete)


def started(*pairs):
    return LaunchCheck(frozenset(), (), tuple(Start(*pair) for pair in pairs))


@pytest.mark.parametrize("check, now, running, pending, spent", [
    (LaunchCheck(), NOW, (), LAUNCH_AGENTS, ()),
    (started(("designer", NOW - timedelta(minutes=1))), NOW, ("designer",), ("architect",), ()),
    (started(("designer", NOW - LAUNCH_LEASE)), NOW, (), LAUNCH_AGENTS, ()),
    (started(("designer", NOW - LAUNCH_LEASE + timedelta(seconds=1))), NOW, ("designer",), ("architect",), ()),
    (LaunchCheck(frozenset(), (("designer", 1),), (Start("designer", NOW),)), NOW, (), LAUNCH_AGENTS, ()),
    (started(("designer", NOW - timedelta(hours=1)), ("designer", NOW - timedelta(hours=2))), NOW, (),
     ("architect",), ("designer",)),
    (started(("designer", NOW - timedelta(hours=1)), ("designer", NOW)), NOW, ("designer",), ("architect",), ()),
    (LaunchCheck(frozenset({"designer"}), (), (Start("designer", NOW),)), NOW, (), ("architect",), ()),
    (LaunchCheck(frozenset(), (("designer", 2),)), NOW, (), ("architect",), ("designer",)),
])
def test_an_agent_is_running_inside_its_lease_pending_with_runs_left_and_spent_after_two_runs(
        check, now, running, pending, spent):
    assert (agents(check, "running", now), check.pending(LAUNCH_AGENTS, now), check.spent(LAUNCH_AGENTS, now)) == (
        running, pending, spent)


def test_a_started_agent_has_a_run_so_it_is_not_missing_and_a_rerun_waits_for_its_lease():
    check = started(("designer", NOW - timedelta(hours=1)))
    assert check.missing(LAUNCH_AGENTS) == ("architect",)
    assert check.rerun(LAUNCH_AGENTS, NOW) == ("designer",)
    assert started(("designer", NOW)).rerun(LAUNCH_AGENTS, NOW) == ()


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


def test_a_start_after_one_not_completed_line_of_an_older_event_reads_running_with_one_run():
    check = LaunchCheck(frozenset(), (("designer", 1),), (Start("designer", NOW, 1),))
    assert (check.running(LAUNCH_AGENTS, NOW), check.runs("designer")) == (("designer",), 2)


def test_a_start_ended_by_checks_lost_is_not_running_but_still_a_run():
    check = started(("designer", NOW, 0, True))
    assert (check.running(LAUNCH_AGENTS, NOW), check.runs("designer")) == ((), 1)
    assert check.unwritten(LAUNCH_AGENTS, NOW) == ("designer",)


def test_a_run_with_an_expiry_line_and_a_later_failure_line_is_one_run_and_stays_pending():
    check = LaunchCheck(frozenset(), (("designer", 2),), (Start("designer", NOW - timedelta(hours=1), 0),))
    assert (check.runs("designer"), check.pending(LAUNCH_AGENTS, NOW)) == (1, LAUNCH_AGENTS)
    assert check.unwritten(LAUNCH_AGENTS, NOW) == ()


def test_two_not_completed_lines_then_a_restart_read_running():
    check = LaunchCheck(frozenset(), (("designer", 2),), (Start("designer", NOW, 2),))
    assert (check.running(LAUNCH_AGENTS, NOW), check.runs("designer")) == (("designer",), 3)


def test_unwritten_names_an_agent_with_a_run_but_no_line_and_skips_running_complete_and_written():
    old = NOW - timedelta(hours=1)
    check = LaunchCheck(frozenset({"architect"}), (), (Start("designer", old), Start("architect", old)))
    assert check.unwritten(LAUNCH_AGENTS, NOW) == ("designer",)
    assert started(("designer", NOW)).unwritten(LAUNCH_AGENTS, NOW) == ()
    assert LaunchCheck(frozenset(), (("designer", 1),), (Start("designer", old),)).unwritten(LAUNCH_AGENTS, NOW) == ()
