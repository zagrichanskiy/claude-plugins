"""The brief rules and the autonomous settling are wired into the prompts that hold them."""
from __future__ import annotations

import re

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


def test_no_prompt_keeps_the_leave_auto_mode_question():
    for path in PLUGIN_ROOT.rglob("*.md"):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert "leave-auto-mode" not in text and "auto-mode no verdict:" not in text, path


def test_the_dispatcher_starts_the_brief_review_by_the_task_line_core_md_selects():
    assert "Task: BRIEF REVIEW." in read("knowledge/dispatcher/flows.md")
    core = read("knowledge/design-advisor/core.md")
    assert "Choose **BRIEF REVIEW** when the caller's `Task:` line says so" in core
    assert "Brief review: <date>; architect; findings: <n>" in core
    assert "Task: CONSULT, first design step." in read("agents/architect.md")


def test_the_dispatcher_completes_a_report_by_its_terminator_and_asks_route_origin_blockers_as_questions():
    flows = read("knowledge/dispatcher/flows.md")
    assert "`Brief review: <date>; architect;`" in flows
    assert "description `brief review architect <job id>`" in flows and "`model: sonnet`" in flows
    assert "kind `question`" in read("knowledge/dispatcher/actions.md")


def test_review_change_takes_the_designer_flag_as_it_takes_the_architect_flag():
    text = read("skills/review-change/SKILL.md")
    assert "[--with architect] [--with designer]" in text and "`--with designer`" in text


@pytest.mark.parametrize("marker", ["## Form", "## Side effects", "## Live facts",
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


def test_brief_review_task_appears_only_in_the_architect_the_core_and_the_flows():
    holders = sorted(str(path.relative_to(PLUGIN_ROOT)) for path in PLUGIN_ROOT.rglob("*")
                     if path.is_file() and "cli" not in path.relative_to(PLUGIN_ROOT).parts[:1]
                     and "BRIEF REVIEW" in path.read_text(encoding="utf-8", errors="ignore"))
    assert holders == ["agents/architect.md", "knowledge/design-advisor/core.md", "knowledge/dispatcher/flows.md"]


@pytest.mark.parametrize("name", RULES)
def test_goal_rules_hold_no_launch_check_not_completed_bullet(name):
    text = (PLUGIN_ROOT / name).read_text(encoding="utf-8")
    assert not re.search(r"^\s*- .*Launch check not completed", text, re.MULTILINE)


def test_the_dispatcher_starts_agents_through_check_started_and_never_runs_an_absolute_cure_job():
    text = read("agents/dispatcher.md")
    assert ("Run `cure-job check-started <id> <agents>` for each surviving element and read its exit. Then, in one "
            "message, make every Agent call, all with `run_in_background: true` and `model: sonnet`, only for the agents a "
            "`check-started` that exited 0 recorded.") in text
    assert "`args.agents` absent (an older `cure-job`) means `architect`" in text
    assert ("print `restart the dispatcher: goal.md of <id> was written by cure <v>`. "
            "Never run a `cure-job` by absolute path.") in text


def test_cli_md_documents_check_started_and_the_newer_writer_refusal():
    text = read("knowledge/dispatcher/cli.md")
    assert "| `cure-job check-started <id> <agent>...` |" in text
    assert "`job <id>: goal.md was written by cure <v>; this cure-job is <own>; restart the dispatcher`" in text
    assert "write its `not completed` line first" in text


def test_flows_split_the_launch_check_into_start_job_mode_and_one_edit_for_the_reports():
    text = read("knowledge/dispatcher/flows.md")
    assert all(marker in text for marker in ("1a. Gate and start", "1b. Run `cure:goal` in job mode", "1c. When every agent"))
    assert "Deliver the findings with SubagentHandback." in text


def test_the_wave_2_brief_gives_the_deviation_sentence_to_the_designer_only():
    text = read("skills/review-change/cpp-change.md")
    assert text.count("The cg-* deviation findings in these reports are yours to decide.") == 1


def test_the_handoff_template_and_the_dispatch_skill_state_change_the_same_way():
    assert "change: <wiring; omit for design>" in read("skills/dispatch/template.md")
    assert "`design` or `wiring`; omit for `design`" in read("skills/dispatch/SKILL.md")


def test_the_dispatcher_runs_checks_lost_once_on_start_before_the_first_next():
    text = read("agents/dispatcher.md")
    assert "On start only, run `cure-job checks-lost` once, before the first `next`" in text
    assert "| `cure-job checks-lost` |" in read("knowledge/dispatcher/cli.md")


def test_flows_pin_the_two_line_expiry_the_drop_rule_and_the_running_skip():
    text = read("knowledge/dispatcher/flows.md")
    assert "; not completed: no report within 15 minutes` for an expired start" in text
    assert "; not completed: no report before the dispatcher restarted` for a start ended by `checks-lost`" in text
    assert ("Drop a report for a job that is not `queued`, `held` or `awaiting-approval`, a report of an agent whose "
            "line in `goal.md` is complete, and a report of a run whose `not completed` line is already written") in text
    assert "On exit 1 with `is running`, skip the job for this wake" in text


def test_the_check_started_refusal_for_a_run_with_no_line_is_documented_in_cli_md_and_the_dispatcher():
    assert ("Exit 1, recording nothing, for an agent that has a run with no line (`has a run with no line; write its "
            "`not completed` line before starting it again`)") in read("knowledge/dispatcher/cli.md")
    assert ("Before `check-started` for an agent whose earlier start is lost or older than 15 minutes, write that "
            "run's `not completed` line (`flows.md` step 1c)") in read("agents/dispatcher.md")


FIRST_LINE = ("user choice: job <id>; show each line to the user, quoted; do not settle it; send only the user's "
              "own words back, first line \"answer: job <id>\"")


@pytest.mark.parametrize("name", RULES)
def test_the_user_choice_message_opens_with_its_fixed_first_line(name):
    assert f"first line is exactly `{FIRST_LINE}`" in read(name)


@pytest.mark.parametrize("name", ["agents/dispatcher.md", "skills/dispatch/SKILL.md"])
def test_the_user_choice_message_prefix_is_named_by_its_receivers(name):
    assert "`user choice: job <id>`" in read(name)


@pytest.mark.parametrize("name", ["skills/goal/rules.md", "agents/dispatcher.md", "knowledge/dispatcher/messages.md",
                                  "knowledge/dispatcher/actions.md", "skills/dispatch/SKILL.md"])
def test_the_not_built_line_kind_is_named(name):
    assert "not built:" in read(name)


QUESTION_FILES = ["knowledge/design-advisor/core.md", *RULES]


@pytest.mark.parametrize("name", QUESTION_FILES)
def test_the_user_choice_question_rule_is_the_same_in_each_prompt_that_holds_it(name):
    text = read(name)
    assert ("whole component, service, program, store or role that has its own upkeep, or a large share of the "
            "job's work, about a third or more. Wording, the number of diagrams, document placement, names and "
            "settings never qualify") in text
    assert ("`user choice: <the user's words>; smaller: <the solution>; saves: <what>; loses: <what>; "
            "options: <a> | <b>; recommended: <a>`") in text
    assert ("`not built: <the smaller solution>; kept: <the element or the user's words>; saves: <what>; "
            "loses: <what>`") in text
    assert re.search(r"at most three[^.]*the largest saving first", text, re.I)


def test_ask_input_never_forwards_shows_or_settles_a_user_choice_or_not_built_line():
    text = read("knowledge/dispatcher/actions.md")
    assert text.count("never forward, show or settle it here") >= 2
    assert "`user choice:` or `not built:` item was shown by `report`" in text


@pytest.mark.parametrize("name", RULES)
def test_the_user_choice_rule_counts_every_run_and_records_the_not_built_line(name):
    text = read(name)
    assert 'by a word such as "accepted" in any language, is not such a choice; a reply to a `user choice:` question is' in text
    assert "Every consult, review round and run of the job counts toward the three" in text
    assert "A later run that no longer has the earlier runs' record sends none" in text
    assert "recorded in the ledger (Solo: the transcript) when it is settled" in text


def test_core_md_says_an_approval_is_not_the_users_own_choice():
    assert 'by a word such as "accepted" in any language, is not the user\'s own choice' in read(
        "knowledge/design-advisor/core.md")


def test_a_question_message_leaves_out_user_choice_and_not_built_items():
    assert "except a `user choice:` or `not built:` item" in read("knowledge/dispatcher/messages.md")


def test_awaiting_answer_shows_a_user_choice_line_and_never_settles_it():
    assert "for `awaiting-answer` show it to the user, quoted, with the job id, and never settle it" in read(
        "knowledge/dispatcher/actions.md")


def test_a_misplaced_user_choice_line_is_answered_at_once_only_when_no_other_line_is_held():
    assert ("When the message holds no other line, send that answer at once and say that the job goes on; "
            "otherwise it goes in the one answer that carries the other lines") in read("skills/dispatch/SKILL.md")
