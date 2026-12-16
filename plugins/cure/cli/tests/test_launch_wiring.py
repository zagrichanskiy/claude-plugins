"""The launch check starts designer and architect, none of the removed names remains, and size never stops a job."""
from __future__ import annotations

import re

import pytest

from cure_job.goal import PLUGIN_ROOT

REPO_ROOT = PLUGIN_ROOT.parents[1]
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


def test_dispatcher_may_start_only_the_two_brief_reviewers():
    line = next(line for line in read("agents/dispatcher.md").splitlines() if line.startswith("tools:"))
    match = re.search(r"Agent\(([^)]*)\)", line)
    assert match and match.group(1).replace(" ", "").split(",") == ["cure:designer", "cure:architect"]
    assert not re.search(r"\bAgent\b(?!\()", line)


RETIRED_NAMES = ["reference" + "-check", "reference" + "-brief", "reference" + "-review", "launch" + "-check"]
RETIRED_FORMS = [re.compile(r"\b" + re.escape(name) + r"\b") for name in RETIRED_NAMES] + [
    re.compile("^## " + "Reference" + r"\s*$", re.MULTILINE),
    re.compile(r"^\s*-?\s*" + "Pat" + "tern:", re.MULTILINE),
    re.compile(r"^\s*-?\s*" + "depar" + "ture:", re.MULTILINE),
    re.compile("Proposal" + "-blind"),
]
RETIRED_FILES = ["agents/" + "reference" + "-check.md", "hooks/" + "reference" + "-check-web-allow.sh"]


@pytest.mark.parametrize("text, retired", [
    ("see reference" + "-check now\n", True),
    ("## " + "Reference" + "\n", True),
    ("## " + "Reference" + "s\n", False),
    ("- " + "Pat" + "tern: standard\n", True),
    ("    compiled: re.Pat" "tern\n", False),
    ("  depar" + "ture: x\n", True),
    ("the departure: x\n", False),
])
def test_the_sweep_matches_only_the_exact_retired_forms(text, retired):
    assert any(form.search(text) for form in RETIRED_FORMS) is retired


def test_the_plugin_holds_none_of_the_removed_names():
    def found(text):
        return any(form.search(text) for form in RETIRED_FORMS)

    for path in PLUGIN_ROOT.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts and ".pytest_cache" not in path.parts:
            assert not found(path.read_text(encoding="utf-8", errors="ignore")), path
    for path in [REPO_ROOT / "README.md", REPO_ROOT / "AGENTS.md", *(REPO_ROOT / "docs").rglob("*.md")]:
        assert not found(path.read_text(encoding="utf-8")), path
    for name in RETIRED_FILES:
        assert not (PLUGIN_ROOT / name).exists(), name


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


def test_size_check_item_needs_no_estimate():
    line = next(line for line in read("skills/goal/SKILL.md").splitlines() if line.startswith("K-1."))
    assert "estimate" not in line
    assert "With no estimate, skip only the `split.factor` comparison" in " ".join(
        read("skills/goal/size-check.md").split())


def test_the_start_of_a_brief_review_is_not_its_report():
    assert "that start is not the report" in read("knowledge/dispatcher/flows.md")


@pytest.mark.parametrize("name", ["knowledge/dispatcher/flows.md", "agents/dispatcher.md"])
def test_caller_accepts_the_report_as_the_agent_call_result(name):
    assert re.search(r"returns (?:the|its) report itself", " ".join(read(name).split()))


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
