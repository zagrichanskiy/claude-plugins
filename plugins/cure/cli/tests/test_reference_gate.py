"""The deterministic steps of the reference gate: the handoff grammar, ``reference-brief`` and ``approve --by auto``."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cure_job.goal import departures, reference_checked
from cure_job.handoff import reference_brief
from cure_job.ledger import est_lines
from tests.test_cli import Harness

CASE = Path(__file__).parent / "fixtures" / "reference_case_handoff.md"
HEAD = "---\nrepos:\n  - /work/service-config\ndevice: none\n---\n"
REFERENCE = "## Reference\n- Pattern: standard action, https://example.org/p\n- Unchanged: the steps\n- Differs: the apply. Reason: r\n"
HIDDEN = ("helper script", "locking", "unreliable on shared runners", "repeats the production", "The cluster is deleted")


@pytest.fixture
def h(root):
    return Harness(root)


def submit(h, tmp_path, text):
    source = tmp_path / "submitted.md"
    source.write_text(text, encoding="utf-8")
    h.lines.clear()
    return h.run("new", "--slug", "x", str(source))


def goal_file(h, job_id):
    return h.root / "jobs" / job_id / "goal.md"


def test_new_accepts_the_case_handoff(h, tmp_path):
    assert submit(h, tmp_path, CASE.read_text(encoding="utf-8")) == 0
    job_id = h.lines[0]
    assert (h.root / "jobs" / job_id / "handoff.md").exists()


def assert_brief_of_the_case(brief):
    lines = brief.splitlines()
    assert lines[0].startswith("Outcome: A check that the deployment configuration")
    assert "Repositories: /work/service-config" in lines
    assert "- The check runs in CI on every pull request. Source: TASK-1" in lines
    assert any(line.startswith("- The check runs on a developer machine") for line in lines)
    assert "- Pattern: the Flux kustomize-helm example's end-to-end workflow, https://github.com/fluxcd/flux2-kustomize-helm-example" in lines
    assert any(line.startswith("- Differs: a script in the repository") for line in lines)
    assert "Estimate" not in brief
    for hidden in HIDDEN:
        assert hidden not in brief


def test_reference_brief_function_keeps_only_the_outcome_sourced_decisions_and_reference():
    assert_brief_of_the_case(reference_brief(CASE.read_text(encoding="utf-8")))


def test_reference_brief_command_prints_the_same_brief(h):
    assert h.run("reference-brief", str(CASE)) == 0
    assert_brief_of_the_case("\n".join(h.lines))


def test_reference_brief_command_reports_an_unreadable_file(h, tmp_path, capsys):
    assert h.run("reference-brief", str(tmp_path / "missing.md")) == 1
    assert "cannot read" in capsys.readouterr().err


OLD_SETTLED = "# Outcome\n\n## Settled\n\n- Estimate: ~40 changed lines\n- Use a helper script for the cluster\n"


def test_old_form_is_rejected_naming_the_three_sections(h, tmp_path, capsys):
    assert submit(h, tmp_path, HEAD + OLD_SETTLED + REFERENCE) == 1
    err = capsys.readouterr().err
    assert all(name in err for name in ("## Settled", "## Decisions", "## Proposals"))
    assert not (h.root / "jobs").exists() or not list((h.root / "jobs").iterdir())


@pytest.mark.parametrize("settled", ["- Estimate: ~40 changed lines\n- Branch: feature/x\n", "* Split: none\n* Resource risk: low\n"])
def test_run_lines_alone_under_settled_pass(h, tmp_path, settled):
    assert submit(h, tmp_path, HEAD + "## Settled\n" + settled + REFERENCE) == 0


@pytest.mark.parametrize("heading, line", [
    ("Settled", "- Base image: alpine"),
    ("Settled", "- Split the parser into two modules: a and b"),
    ("Settled", "- Base the new tool on a hand-written script: it is short"),
    ("Settled (run lines)", "- We decided to use Z."),
    ("SETTLED", "- We decided to use Z."),
    (" Settled", "- We decided to use Z."),
])
def test_a_non_run_line_under_a_settled_heading_is_the_old_form(h, tmp_path, capsys, heading, line):
    assert submit(h, tmp_path, HEAD + f"## {heading}\n{line}\n" + REFERENCE) == 1
    err = capsys.readouterr().err
    assert "old form" in err and "Split cap" in err


@pytest.mark.parametrize("body", ["## Work\n### Settled\n- Use Z.\n", "## Settled interface\n- Use Z.\n",
                                  "## Settled\n- Estimate: ~40 changed lines\n## Work\n- Use Z.\n"])
def test_prose_outside_the_level_two_settled_section_is_accepted(h, tmp_path, capsys, body):
    assert submit(h, tmp_path, HEAD + body + REFERENCE) == 0
    assert "old form" not in capsys.readouterr().err


def test_a_level_three_heading_stays_inside_the_settled_section(h, tmp_path, capsys):
    body = "## Settled\n- Estimate: ~40 changed lines\n### Notes\n- Use Z.\n"
    assert submit(h, tmp_path, HEAD + body + REFERENCE) == 1
    assert "old form" in capsys.readouterr().err


@pytest.mark.parametrize("heading, line", [
    ("Settled", "- Estimate: ~40 changed lines in /work/a"),
    ("Settled", "- Split: part 2 of 3"),
    ("Settled", "- Split cap: 500"),
    ("Settled", "- Base: the PR branch of split part 1"),
    ("Settled", "- Stacked on 261213-1200-repo-x: overlapping files"),
    ("Settled", "- Stacked on `261213-1200-repo-x`: overlapping files"),
    ("Settled", "- Branch: reuse the PR branch"),
    ("Settled", "- Resource risk: bench: any action on it is approved"),
    ("Settled (run lines)", "- Estimate: ~40 changed lines"),
    ("SETTLED", "- Estimate: ~40 changed lines"),
    (" Settled", "- Estimate: ~40 changed lines"),
])
def test_each_real_run_line_form_is_accepted(h, tmp_path, heading, line):
    assert submit(h, tmp_path, HEAD + f"## {heading}\n{line}\n" + REFERENCE) == 0


def test_estimate_under_a_level_three_settled_heading_is_not_read():
    text = ("## Work\n### Settled size\n- Estimate: ~900 changed lines\n"
            "## Settled\n- Estimate: ~40 changed lines\n")
    assert est_lines(text) == 40


def test_estimate_under_a_settled_interface_heading_is_not_read():
    assert est_lines("## Settled interface\n- Estimate: ~40 changed lines\n") is None


def test_estimate_is_read_from_a_second_settled_section():
    text = "## Settled\n- Branch: x\n## Work\n- Use Z.\n## Settled\n- Estimate: ~40 changed lines\n"
    assert est_lines(text) == 40


@pytest.mark.parametrize("settled", ["- Estimate: ~40 changed lines\n", "- Estimate: ~40 changed lines\n- Use a helper script\n"])
def test_estimate_is_read_from_both_forms(settled):
    assert est_lines(HEAD + "## Settled\n" + settled) == 40


@pytest.mark.parametrize("heading, expected", [("Settled (run lines)", 40), ("Settledness", None),
                                                      ("SETTLED", 40), (" Settled", 40)])
def test_estimate_is_read_under_a_heading_that_starts_with_the_word_settled(heading, expected):
    assert est_lines(f"## {heading}\n- Estimate: ~40 changed lines\n") == expected


@pytest.mark.parametrize("body, message", [
    ("", 'no "## Reference" section'),
    ("## Reference\n\n", "has no"),
    ("## Reference\n- Pattern: the standard action\n- Unchanged: a\n- Differs: b\n", "has no URL"),
    ("## Reference\n- Pattern: x, https://example.org/p\n- Differs: b\n", 'no "Unchanged:"'),
    ("## Reference\n- Pattern: x, https://example.org/p\n- Unchanged: a\n", 'no "Differs:"'),
])
def test_an_invalid_reference_field_is_rejected(h, tmp_path, capsys, body, message):
    assert submit(h, tmp_path, HEAD + body) == 1
    assert message in capsys.readouterr().err


@pytest.mark.parametrize("line", ["- None: searched the vendor documentation and two public repositories",
                                  "- Not applicable: a one-line change"])
def test_a_reference_of_none_or_not_applicable_passes(h, tmp_path, line):
    assert submit(h, tmp_path, HEAD + f"## Reference\n{line}\n") == 0


def stored_old_form_job(h, tmp_path):
    job_id = h.new(tmp_path)
    (h.root / "jobs" / job_id / "handoff.md").write_text(HEAD + OLD_SETTLED, encoding="utf-8")
    return job_id


def test_a_stored_old_form_handoff_stays_queued_with_the_draft_action(h, tmp_path):
    job_id = stored_old_form_job(h, tmp_path)
    h.lines.clear()
    assert h.run("list", "--json") == 0
    assert {row["id"]: row["state"] for row in json.loads(h.lines[0])}[job_id] != "invalid"
    h.lines.clear()
    assert h.run("next", "--json") == 0
    assert {entry["id"]: entry["actions"] for entry in json.loads(h.lines[0])}[job_id] == ["draft"]


def test_reference_brief_of_a_stored_old_form_handoff_names_the_form_and_omits_settled(h, tmp_path):
    stored_old_form_job(h, tmp_path)
    path = next((h.root / "jobs").iterdir()) / "handoff.md"
    assert h.run("reference-brief", str(path)) == 0
    brief = "\n".join(h.lines)
    assert "Decisions: none (old-form handoff)" in brief
    assert "Reference: none given (old-form handoff)" in brief
    assert "helper script" not in brief


def approve_by_auto(h, tmp_path, goal, by="auto"):
    job_id = h.new(tmp_path)
    goal_file(h, job_id).write_text(goal, encoding="utf-8")
    return job_id, h.run("approve", job_id, "--by", by)


@pytest.mark.parametrize("goal, message", [
    ("Reference check: standard\n## Departures\n- departure: uses a script\n", "--by user"),
    ("goal without the line\n", "Reference check"),
])
def test_approve_by_auto_is_refused_and_by_user_accepted(h, tmp_path, capsys, goal, message):
    job_id, code = approve_by_auto(h, tmp_path, goal)
    assert code == 1
    assert message in capsys.readouterr().err
    assert h.run("approve", job_id, "--by", "user") == 0


def test_approve_by_auto_is_accepted_when_the_goal_is_clean(h, tmp_path):
    assert approve_by_auto(h, tmp_path, "Reference check: standard\n")[1] == 0


NOT_RUN = "## Settled\n- Reference check: 2026-12-14; not run: no web tool; tools: Read, Grep, Glob\n"


@pytest.mark.parametrize("by", ["auto", "user"])
def test_approve_accepts_a_check_not_run_for_want_of_web_tools(h, tmp_path, by):
    assert approve_by_auto(h, tmp_path, NOT_RUN, by)[1] == 0
    assert departures(NOT_RUN) == 0 and reference_checked(NOT_RUN)


@pytest.mark.parametrize("text, count", [
    ("- departure: a\n* departure: b\n  - departure: c\n", 3),
    ("## Open\n- departure: a\n## Rules\n- departure: answered by the user\n", 2),
    ("departure: not an item\n- a departure: not an item\n", 0),
])
def test_departures_counts_the_items_anywhere(text, count):
    assert departures(text) == count


@pytest.mark.parametrize("text, found", [
    ("Reference check: clean\n", True),
    ("- Reference check: clean\n", True),
    ("  * Reference check: clean\n", True),
    ("See the Reference check: later\n", False),
    ("", False),
])
def test_reference_checked_needs_the_line(text, found):
    assert reference_checked(text) is found
