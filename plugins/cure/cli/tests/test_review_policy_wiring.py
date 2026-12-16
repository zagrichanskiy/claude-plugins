from __future__ import annotations

import pytest

from cure_job.goal import PLUGIN_ROOT

KINDS = ["CI", "tests", "manifests and build", "documents", "UI", "code"]


def read(name):
    return " ".join((PLUGIN_ROOT / name).read_text(encoding="utf-8").split())


@pytest.mark.parametrize("kind", KINDS)
def test_the_roster_table_names_each_kind(kind):
    assert f"| {kind} |" in read("skills/goal/review-policy.md")


def test_the_policy_holds_the_range_and_the_decisions_key():
    policy = read("skills/goal/review-policy.md")
    assert "--first-parent --no-merges" in policy
    assert "review-log decide" in policy


@pytest.mark.parametrize("name", ["skills/goal/rules.md", "agents/orchestrator.md"])
def test_rules_hold_the_pointer_bullet(name):
    assert "- Review policy: at work item 1" in read(name)


def test_git_holds_the_update_branch_and_restore_rows():
    git = read("skills/goal/git.md")
    assert "| `update-branch` |" in git and "merge --no-edit origin/<base>" in git
    assert "| `restore` |" in git and "-outside-<n>.patch" in git


def test_review_change_names_the_roster_line():
    assert "`Roster: <path>`" in read("skills/review-change/SKILL.md")


def roster_section():
    policy = read("skills/goal/review-policy.md")
    return policy.split("## Roster", 1)[1].split("## Review log", 1)[0]


def test_the_roster_always_holds_designer_and_architect_and_no_kind_gates_them():
    roster = roster_section()
    assert "always dispatches `reviewer`, `designer` and `architect`" in roster
    assert "no kind gates either of them" in roster


def test_no_kind_row_adds_designer_or_architect():
    table = [line for line in (PLUGIN_ROOT / "skills/goal/review-policy.md").read_text(encoding="utf-8").splitlines()
             if line.startswith("| ") and any(f"| {kind} |" in line for kind in KINDS)]
    assert len(table) == len(KINDS)
    for row in table:
        added = row.rstrip("|").rsplit("|", 1)[1]
        assert "designer" not in added and "architect" not in added, row


@pytest.mark.parametrize("name", ["skills/goal/rules.md", "agents/orchestrator.md"])
def test_the_review_round_passes_both_agents_to_review_change(name):
    assert "`review-change` with `--with designer --with architect`" in read(name)


def test_review_change_step_3_names_both_agents_as_always_in_a_roster():
    step = read("skills/review-change/SKILL.md").split("## 3. Judge in parallel", 1)[1]
    assert "`designer` and `architect` always among them" in step.split("| Agent |", 1)[0]
    assert "gates `architect` only for a direct `/cure:review-change` with no `Roster:`" in step
