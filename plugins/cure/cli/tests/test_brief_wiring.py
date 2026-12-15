"""The brief rules and the autonomous settling are wired into the prompts that hold them."""
from __future__ import annotations

import pytest

from cure_job.goal import PLUGIN_ROOT

REPO_ROOT = PLUGIN_ROOT.parents[1]
RULES = ["skills/goal/rules.md", "agents/orchestrator.md"]


def read(name):
    return " ".join((PLUGIN_ROOT / name).read_text(encoding="utf-8").split())


def test_the_delivery_agent_is_gone_and_no_prompt_starts_it():
    assert not (PLUGIN_ROOT / "agents/delivery.md").exists()
    for path in [*PLUGIN_ROOT.rglob("*.md"), REPO_ROOT / "README.md", REPO_ROOT / "AGENTS.md"]:
        text = path.read_text(encoding="utf-8")
        assert "cure:delivery" not in text, path
        assert "dispatch `delivery`" not in text and "`delivery` runs" not in text, path


def test_no_prompt_keeps_the_leave_auto_mode_question_or_sends_a_departure_to_the_user():
    for path in PLUGIN_ROOT.rglob("*.md"):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert "leave-auto-mode" not in text and "auto-mode no verdict:" not in text, path
        assert "`departure:` goes to the user" not in text, path


def test_reference_check_treats_a_none_line_that_a_source_answers_as_a_departure():
    assert "a `None: <kind>:` line that a source you open answers" in read("agents/reference-check.md")


def test_the_dispatcher_starts_the_brief_review_by_the_task_line_core_md_selects():
    assert "Task: BRIEF REVIEW." in read("knowledge/dispatcher/flows.md")
    core = read("knowledge/design-advisor/core.md")
    assert "Choose **BRIEF REVIEW** when the caller's `Task:` line says so" in core
    assert "Brief review: <date>; <designer|architect>; findings: <n>" in core


def test_the_dispatcher_completes_a_report_by_its_terminator_and_asks_route_origin_blockers_as_questions():
    flows = read("knowledge/dispatcher/flows.md")
    assert "`Brief review: <date>; <designer|architect>;` for `cure:designer` and `cure:architect`" in flows
    assert "kind `question`" in read("knowledge/dispatcher/actions.md")


def test_review_change_takes_the_designer_flag_as_it_takes_the_architect_flag():
    text = read("skills/review-change/SKILL.md")
    assert "[--with architect] [--with designer]" in text and "`--with designer`" in text


@pytest.mark.parametrize("marker", ["## Reference per artifact kind", "## Form", "## Method", "## Live facts",
                                    "`Scope:` and `Source:`", "`Checked: <fact>; command:"])
def test_the_dispatch_fields_hold_the_brief_rule_sections(marker):
    assert marker in read("skills/dispatch/fields.md")


@pytest.mark.parametrize("name", RULES)
def test_the_run_rules_hold_the_asking_blocker_list(name):
    text = read(name)
    assert "A blocker is a question no option the job or the dispatcher may take lets go on" in text
    assert "a short-hold timeout" in text and "`(recommended)`" in text


def test_the_branch_operation_spells_switch_create_and_no_prompt_spells_switch_c():
    for name in ("skills/goal/git.md", *RULES):
        assert "switch --create" in read(name) and "switch -c" not in read(name), name


def test_the_dispatcher_has_a_rerun_check_row_and_flows_name_the_action():
    assert "| `rerun-check` |" in read("agents/dispatcher.md")
    assert "`cure-job next` returns `rerun-check`" in read("knowledge/dispatcher/flows.md")


def test_the_design_criteria_hold_a_done_when_row():
    core = read("knowledge/design-advisor/core.md")
    assert "| `done when` | a `## Done when` item names no command, observable result or threshold" in core


@pytest.mark.parametrize("name", ["skills/goal/git.md", "skills/split/git.md"])
def test_the_git_operation_files_exist(name):
    assert (PLUGIN_ROOT / name).is_file()


def test_a_departure_settled_by_option_one_is_recorded_as_applied_to_the_work():
    job = read("skills/goal/job.md")
    assert "Settled: option <n> (recommended); applied.`" in job
    assert "apply its change as a `brief:` fix is applied, to the Work or Proposal text it names" in job


@pytest.mark.parametrize("name", RULES)
def test_asking_settles_a_destructive_option_against_the_recommendation_and_takes_the_exit_on_an_auto_mode_denial(name):
    text = read(name)
    assert "the one that deletes and overwrites nothing, even against the recommendation" in text
    assert "except an auto-mode denial or no verdict, which takes the `needs-input:` exit at once" in text


def test_the_design_advisor_core_names_the_dispatch_fields_file_through_the_plugin_root():
    assert "`${CLAUDE_PLUGIN_ROOT}/skills/dispatch/fields.md`" in read("knowledge/design-advisor/core.md")


def test_solo_runs_the_pr_skill_whole():
    git = read("skills/goal/git.md")
    assert "In Solo run the skill whole." in git
    assert "in Solo, run it whole" in git


def test_the_dispatch_template_has_a_method_line():
    assert "- Method: <the tool, rule or effect>; <source URL>." in read("skills/dispatch/template.md")
