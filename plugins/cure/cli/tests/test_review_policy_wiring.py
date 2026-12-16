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
def test_the_review_round_points_to_the_roster_and_does_not_restate_it(name):
    text = read(name)
    assert "each round dispatches the agents `review-policy.md` \"Roster\" states" in text
    assert "`review-change` with the `Roster:` line of `review-policy.md`" in text
    assert "--with designer --with architect" not in text
    assert "Every round dispatches `designer` and `architect`" not in text


def test_review_change_step_3_points_to_the_roster_for_the_agents_of_a_full_review():
    step = read("skills/review-change/SKILL.md").split("## 3. Judge in parallel", 1)[1]
    intro = step.split("| Agent |", 1)[0]
    assert "gets the agents of that file's \"Roster\" in a full review" in intro
    assert "always among them" not in intro
    assert "gates `architect` only for a direct `/cure:review-change` with no `Roster:`" in intro


def test_the_delegation_table_points_to_the_roster_and_does_not_restate_it():
    full = next(line for line in read("skills/goal/delegation.md").split(" | ") if "`review-change`" in line)
    assert "with the roster of `review-policy.md`" in full
    assert "in every round" not in full


def test_designer_and_architect_always_running_is_stated_only_in_the_roster():
    owners = [name for name in ("skills/goal/rules.md", "agents/orchestrator.md", "skills/review-change/SKILL.md",
                                "skills/goal/delegation.md")
              if "always dispatches `reviewer`, `designer` and `architect`" in read(name)]
    assert owners == []


def core_rounds_section():
    core = (PLUGIN_ROOT / "knowledge/design-advisor/core.md").read_text(encoding="utf-8")
    return core.split("#### Job review rounds", 1)[1].split("\n#### ", 1)[0]


def test_core_holds_the_job_review_rounds_table_keyed_on_the_full_review_task_line():
    section = core_rounds_section()
    assert "| File | Read | Verdict |\n|---|---|---|" in section
    skill = (PLUGIN_ROOT / "skills/review-change/SKILL.md").read_text(encoding="utf-8")
    task = next(line for line in skill.splitlines() if line.startswith("When `Roster:` is present and the brief has no `Round:` line, the `Task:` line"))
    task_line = task.split("is `", 1)[1].split("` They report", 1)[0]
    assert task_line.startswith("Task: REVIEW.")
    assert task_line in " ".join(section.split())


def test_the_per_file_task_line_is_scoped_to_briefs_without_a_round_line():
    skill = (PLUGIN_ROOT / "skills/review-change/SKILL.md").read_text(encoding="utf-8")
    sentence = next(line for line in skill.splitlines() if "Task: REVIEW. Every changed file" in line)
    assert sentence.startswith("When `Roster:` is present and the brief has no `Round:` line, ")


@pytest.mark.parametrize("sentence", [
    "When the brief carries a `Round:` re-check line, it limits you to your previous findings and the lines their fixes changed.",
    "When the brief carries a `Decision log:` line, ",
])
def test_core_keys_the_recheck_and_decision_log_sentences_on_their_brief_line_outside_the_rounds_section(sentence):
    core = " ".join((PLUGIN_ROOT / "knowledge/design-advisor/core.md").read_text(encoding="utf-8").split())
    review = core.split("### REVIEW", 1)[1].split("### DOCUMENT", 1)[0]
    assert sentence in review
    assert sentence not in " ".join(core_rounds_section().split())


@pytest.mark.parametrize("name", ["agents/designer.md", "agents/architect.md"])
def test_designer_and_architect_point_to_core_for_the_job_review_rounds(name):
    text = read(name)
    assert "## Job review rounds" in text
    assert "`core.md` *Job review rounds* sets the boundary and the per-file table" in text


def coverage_paragraph():
    text = (PLUGIN_ROOT / "skills/review-change/SKILL.md").read_text(encoding="utf-8")
    return " ".join(next(p for p in text.split("\n\n") if p.startswith("With `Roster:` in a full review")).split())


@pytest.mark.parametrize("phrase", [
    "deduplicated set of `diff --git` header paths",
    "a renamed file counts by its new (`b/`) path",
    "resume that agent once with `SendMessage`",
    "when its row is absent, blank, or has a `Read` value other than `read` or `NA: <reason>`",
    "a fresh agent of the same type",
    "its own report path `.notes/<slug>-<agent>-r<N>-coverage-report.md`",
    "non-blocking line `coverage gap: <agent>: <files>`",
])
def test_review_change_step_4_holds_the_coverage_check(phrase):
    assert phrase in coverage_paragraph()


def test_the_orchestrator_may_resume_a_review_agent_for_the_coverage_check():
    row = next(line for line in read("agents/orchestrator.md").split(" | ") if line.startswith("Send the `notify:` line"))
    assert "Resume a review agent for the coverage check of `review-change` step 4" in row
    assert "| `SendMessage` |" in read("agents/orchestrator.md")


def test_merge_rules_carry_each_coverage_gap_line_into_the_agent_section_and_the_close_out():
    text = " ".join(read("skills/review-change/merge-rules.md").split())
    assert "Carry each `coverage gap` line from step 4 into the agent's section and the close-out." in text
