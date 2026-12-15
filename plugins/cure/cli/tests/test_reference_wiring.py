"""The reference check is started as a subagent, a check without web tools ends at one line, and size never stops a job."""
from __future__ import annotations

import re

import pytest

from cure_job.goal import PLUGIN_ROOT

REPO_ROOT = PLUGIN_ROOT.parents[1]
STARTERS = ["knowledge/dispatcher/flows.md", "skills/goal/rules.md", "agents/orchestrator.md",
            "skills/review-change/SKILL.md", "skills/goal/direct.md"]
CALLERS = STARTERS + ["skills/goal/job.md", "skills/goal/SKILL.md"]
EXITS = ["skills/goal/job.md", "skills/goal/direct.md"]
NO_RULE = "No size, estimated or measured, takes the failure exit or the `needs-input` exit."


def read(name):
    return (PLUGIN_ROOT / name).read_text(encoding="utf-8")


def block(text, start, bullet=False):
    lines = text.splitlines()
    first = next((i for i, line in enumerate(lines) if start in line), len(lines))
    end = next((i for i in range(first + 1, len(lines))
                if not lines[i].strip() or (bullet and lines[i].startswith("- "))), len(lines))
    return "\n".join(lines[first:end])


def test_no_skill_forks_the_reference_check():
    for skill in PLUGIN_ROOT.glob("skills/*/SKILL.md"):
        text = skill.read_text(encoding="utf-8")
        assert not ("context: fork" in text and "agent: cure:reference-check" in text), skill
        if skill.parent.name in ("launch-check", "reference-review"):
            assert "context: fork" not in text, skill


def test_no_document_names_a_removed_skill():
    paths = [*PLUGIN_ROOT.rglob("*.md"), REPO_ROOT / "README.md", REPO_ROOT / "AGENTS.md"]
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "cure:launch-check" not in text and "cure:reference-review" not in text, path


@pytest.mark.parametrize("name", STARTERS)
def test_caller_starts_the_check_with_the_agent_tool(name):
    text = read(name)
    assert "cure:reference-check" in text and "`Agent` tool" in text


def test_dispatcher_may_start_only_the_check_and_the_two_brief_reviewers():
    line = next(line for line in read("agents/dispatcher.md").splitlines() if line.startswith("tools:"))
    match = re.search(r"Agent\(([^)]*)\)", line)
    assert match and match.group(1).replace(" ", "").split(",") == ["cure:reference-check", "cure:designer",
                                                                    "cure:architect"]
    assert not re.search(r"\bAgent\b(?!\()", line)


def test_check_without_web_tools_returns_one_not_run_line():
    text = read("agents/reference-check.md")
    assert "neither WebFetch nor WebSearch" not in text and "When you do not hold WebFetch" in text
    assert "return only the line `Reference check: <date>; not run: no web tool; tools: <names>`" in text


@pytest.mark.parametrize("name", CALLERS)
def test_caller_records_not_run_and_never_starts_the_check_again(name):
    text = read(name)
    assert "not run: no web tool" in text and "never start the check again for it" in text


@pytest.mark.parametrize("name", EXITS)
def test_failure_exit_names_no_size(name):
    paragraph = block(read(name), "Also done when (a)")
    assert paragraph and not any(word in paragraph for word in ("<lines>", "diff passes", "line estimate"))


@pytest.mark.parametrize("name", EXITS)
def test_needs_input_paragraphs_name_no_size(name):
    for paragraph in read(name).split("\n\n"):
        if "needs-input" in paragraph:
            assert not re.search(r"<lines>|\bsize\b|\bcap\b|estimate", paragraph.lower()), paragraph


@pytest.mark.parametrize("name", ["skills/goal/rules.md", "agents/orchestrator.md"])
def test_run_rules_hold_no_line_cap(name):
    assert "<lines>" not in read(name)


def test_consult_estimate_over_the_cap_leads_to_a_split():
    bullet = block(read("skills/goal/rules.md"), "- After a `designer` or `architect` consult", bullet=True)
    assert "cure:split" in bullet and NO_RULE in " ".join(bullet.split())
    assert "failure exit" not in " ".join(bullet.split()).replace(NO_RULE, "")


def test_sizing_has_no_stop_signal():
    assert "stop signal" not in read("skills/goal/sizing.md")


def test_size_check_splits_when_the_pr_diff_passes_the_cap():
    bullet = block(read("skills/goal/size-check.md"), "- Call `cure:split`", bullet=True)
    assert "the PR diff" in bullet and "passes the cap" in bullet


def test_not_run_line_holds_no_departure():
    text = read("agents/reference-check.md")
    line = next(part for part in text.split("`") if "not run: no web tool" in part)
    assert line.startswith("Reference check:") and "departure:" not in line


def test_dispatcher_forms_no_question_and_no_departure_for_not_run():
    assert "form no question and no `departure:` item" in read("knowledge/dispatcher/flows.md")


def test_size_check_item_needs_no_estimate():
    line = next(line for line in read("skills/goal/SKILL.md").splitlines() if line.startswith("K-1."))
    assert "estimate" not in line
    assert "With no estimate, skip only the `split.factor` comparison" in " ".join(
        read("skills/goal/size-check.md").split())


@pytest.mark.parametrize("held", ["cure-job reference-brief", "launch check <job id>", "that start is not the report"])
def test_launch_check_runs_cure_job_by_name_and_waits_for_the_report(held):
    assert held in read("knowledge/dispatcher/flows.md")


@pytest.mark.parametrize("name", ["knowledge/dispatcher/flows.md", "skills/goal/direct.md", "agents/dispatcher.md"])
def test_caller_accepts_the_report_as_the_agent_call_result(name):
    assert re.search(r"returns (?:the|its) report itself", " ".join(read(name).split()))


@pytest.mark.parametrize("name", ["skills/goal/rules.md", "agents/orchestrator.md", "skills/review-change/SKILL.md"])
def test_run_session_takes_the_report_from_the_result_or_the_notification(name):
    assert "the call's result, or the completion notification" in " ".join(read(name).split())


@pytest.mark.parametrize("name", ["knowledge/dispatcher/flows.md", "agents/dispatcher.md"])
def test_dispatcher_prints_a_running_check_and_starts_no_second_one_on_a_timeout(name):
    text = " ".join(read(name).split())
    assert "launch check running: <job id>" in text
    assert not any(gone in text for gone in ["30 minutes", "Run `date`", "`date` at the start"])


def test_launch_check_runs_cure_job_by_no_full_path():
    assert "CLAUDE_PLUGIN_ROOT}/bin/cure-job" not in read("knowledge/dispatcher/flows.md")


@pytest.mark.parametrize("path", [PLUGIN_ROOT / "agents/dispatcher.md", REPO_ROOT / "README.md",
                                  PLUGIN_ROOT / "skills/dispatch/wake-failure.md"])
def test_dispatcher_start_line_grants_no_web_tool(path):
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if "--agent cure:dispatcher --settings" in line]
    assert lines and not any("WebFetch" in line for line in lines)


def test_dispatcher_checks_require_no_web_rule():
    assert "WebFetch" not in read("knowledge/dispatcher/checks.md")


def test_dispatcher_never_runs_approve_by_user():
    assert "Never run `cure-job approve --by user`: it is the user's own command." in " ".join(
        read("agents/dispatcher.md").split())
