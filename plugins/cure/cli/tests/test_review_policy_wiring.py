"""The review policy file exists and the files that depend on it name it."""
from __future__ import annotations

import pytest

from cure_job.goal import PLUGIN_ROOT

KINDS = ["CI", "tests", "manifests and build", "documents", "UI", "code", "security-relevant"]


def read(name):
    return " ".join((PLUGIN_ROOT / name).read_text(encoding="utf-8").split())


@pytest.mark.parametrize("kind", KINDS)
def test_the_roster_table_names_each_kind(kind):
    assert f"| {kind} |" in read("skills/goal/review-policy.md")


def test_the_policy_holds_the_range_and_the_decisions_key():
    policy = read("skills/goal/review-policy.md")
    assert "--first-parent --no-merges" in policy
    assert "decisions:" in policy


@pytest.mark.parametrize("name", ["skills/goal/rules.md", "agents/orchestrator.md"])
def test_rules_hold_the_pointer_bullet(name):
    assert "- Review policy: at work item 1" in read(name)


def test_git_holds_the_update_branch_and_restore_rows():
    git = read("skills/goal/git.md")
    assert "| `update-branch` |" in git and "expected_head_sha" in git
    assert "| `restore` |" in git and "--source=HEAD" in git


def test_review_change_names_the_roster_line():
    assert "`Roster: <path>`" in read("skills/review-change/SKILL.md")
