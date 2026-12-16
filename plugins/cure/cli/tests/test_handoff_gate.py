"""The handoff grammar and the launch check that ``approve --by auto`` reads."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cure_job.goal import LAUNCH_AGENTS, LAUNCH_RUNS, launch_check
from cure_job.handoff import RUN_LINES, check_body, HandoffError
from cure_job.ledger import est_lines
from tests.test_cli import Harness

HEAD = "---\nrepos:\n  - /work/service-config\ndevice: none\n---\n"


@pytest.fixture
def h(root):
    return Harness(root)


def submit(h, tmp_path, text):
    source = tmp_path / "submitted.md"
    source.write_text(text, encoding="utf-8")
    h.lines.clear()
    return h.run("new", "--slug", "x", str(source))


REFERENCE_SECTION = "## " + "Reference" + "\n- " + "Pat" + "tern: standard action\n- Unchanged: the steps\n"


@pytest.mark.parametrize("body", ["# Outcome\n", "# Outcome\n\n" + REFERENCE_SECTION])
def test_new_accepts_a_handoff_with_or_without_the_removed_section_and_stores_it_verbatim(h, tmp_path, body):
    assert submit(h, tmp_path, HEAD + body) == 0
    stored = (h.root / "jobs" / h.lines[0] / "handoff.md").read_text(encoding="utf-8")
    assert body in stored


def goal_file(h, job_id):
    return h.root / "jobs" / job_id / "goal.md"


OLD_SETTLED = "# Outcome\n\n## Settled\n\n- Estimate: ~40 changed lines\n- Use a helper script for the cluster\n"


def test_old_form_is_rejected_naming_the_three_sections(h, tmp_path, capsys):
    assert submit(h, tmp_path, HEAD + OLD_SETTLED) == 1
    err = capsys.readouterr().err
    assert all(name in err for name in ("## Settled", "## Decisions", "## Proposals"))
    assert not (h.root / "jobs").exists() or not list((h.root / "jobs").iterdir())


@pytest.mark.parametrize("settled", ["- Estimate: ~40 changed lines\n- Branch: feature/x\n", "* Split: none\n* Resource risk: low\n"])
def test_run_lines_alone_under_settled_pass(h, tmp_path, settled):
    assert submit(h, tmp_path, HEAD + "## Settled\n" + settled) == 0


@pytest.mark.parametrize("heading, line", [
    ("Settled", "- Base image: alpine"),
    ("Settled", "- Split the parser into two modules: a and b"),
    ("Settled", "- Base the new tool on a hand-written script: it is short"),
    ("Settled (run lines)", "- We decided to use Z."),
    ("SETTLED", "- We decided to use Z."),
    (" Settled", "- We decided to use Z."),
])
def test_a_non_run_line_under_a_settled_heading_is_the_old_form(h, tmp_path, capsys, heading, line):
    assert submit(h, tmp_path, HEAD + f"## {heading}\n{line}\n") == 1
    err = capsys.readouterr().err
    assert "old form" in err and "Split cap" in err


@pytest.mark.parametrize("body", ["## Work\n### Settled\n- Use Z.\n", "## Settled interface\n- Use Z.\n",
                                  "## Settled\n- Estimate: ~40 changed lines\n## Work\n- Use Z.\n"])
def test_prose_outside_the_level_two_settled_section_is_accepted(h, tmp_path, capsys, body):
    assert submit(h, tmp_path, HEAD + body) == 0
    assert "old form" not in capsys.readouterr().err


def test_a_level_three_heading_stays_inside_the_settled_section(h, tmp_path, capsys):
    body = "## Settled\n- Estimate: ~40 changed lines\n### Notes\n- Use Z.\n"
    assert submit(h, tmp_path, HEAD + body) == 1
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
    assert submit(h, tmp_path, HEAD + f"## {heading}\n{line}\n") == 0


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


def approve_by_auto(h, tmp_path, goal, by="auto"):
    job_id = h.new(tmp_path)
    goal_file(h, job_id).write_text(goal, encoding="utf-8")
    return job_id, h.run("approve", job_id, "--by", by)


NOT_COMPLETED = "Brief review: 2026-12-15; {agent}; not completed: timeout\n"
REVIEWED = "Brief review: 2026-12-15; designer; findings: 0\nBrief review: 2026-12-15; architect; findings: 1\n"


@pytest.mark.parametrize("goal, message", [
    ("goal without the line\n", "no launch check line for designer, architect"),
    ("Brief review: 2026-12-15; architect; findings: 0\n", "no launch check line for designer"),
    ("Brief review: 2026-12-15; designer; findings: 0\n", "no launch check line for architect"),
    ("Brief review: 2026-12-15; designer; not completed: timeout\n"
     "- Brief review: 2026-12-15; architect; not completed: no report\n", "did not complete; run it once more (rerun-check)"),
])
def test_approve_by_auto_is_refused_and_by_user_accepted(h, tmp_path, capsys, goal, message):
    job_id, code = approve_by_auto(h, tmp_path, goal)
    assert code == 1
    assert message in capsys.readouterr().err
    assert h.run("approve", job_id, "--by", "user") == 0


@pytest.mark.parametrize("goal", [
    REVIEWED,
    NOT_COMPLETED.format(agent="designer") * LAUNCH_RUNS + "- " + NOT_COMPLETED.format(agent="architect") * LAUNCH_RUNS,
])
def test_approve_by_auto_accepts_a_goal_with_a_brief_review_line_for_each_agent(h, tmp_path, goal):
    assert approve_by_auto(h, tmp_path, goal)[1] == 0


OLD_CHECK = "Reference" + " check: "


@pytest.mark.parametrize("old", [OLD_CHECK + "standard\n", OLD_CHECK + "2026-12-14; not completed: x\n",
                                 "- " + OLD_CHECK + "2026-12-14; not run: no web tool\n"])
def test_launch_check_ignores_a_leftover_line_of_the_removed_check(old):
    check = launch_check(old)
    assert check.missing() == ("designer", "architect") and check.rerun() == () and check.spent() == ()
    assert launch_check(old + REVIEWED).missing() == ()


@pytest.mark.parametrize("by", ["auto", "user"])
def test_approve_ignores_a_leftover_line_of_the_removed_check(h, tmp_path, by):
    assert approve_by_auto(h, tmp_path, OLD_CHECK + "standard\n" + REVIEWED, by)[1] == 0


def solo_pr_goal(tier="Solo", delivery="pr"):
    return f"## Rules\n\n- Tier: {tier}\n\n## Settled\n\n- Delivery: {delivery}\n" + REVIEWED


@pytest.mark.parametrize("by", ["auto", "user"])
def test_approve_refuses_a_solo_goal_with_delivery_pr(h, tmp_path, capsys, by):
    job_id, code = approve_by_auto(h, tmp_path, solo_pr_goal(), by)
    assert code == 1
    assert "tier Solo with delivery pr" in capsys.readouterr().err
    assert rows_state(h, job_id) != "approved"


@pytest.mark.parametrize("tier, delivery", [("Solo", "commit"), ("Light", "pr"), ("Full", "pr")])
@pytest.mark.parametrize("by", ["auto", "user"])
def test_approve_accepts_solo_with_commit_and_light_or_full_with_pr(h, tmp_path, tier, delivery, by):
    assert approve_by_auto(h, tmp_path, solo_pr_goal(tier, delivery), by)[1] == 0


def rows_state(h, job_id):
    h.lines.clear()
    assert h.run("list", "--json") == 0
    return {row["id"]: row["state"] for row in json.loads(h.lines[0])}[job_id]


def brief(agent, rest="findings: 2", prefix=""):
    return f"Brief review: 2026-12-15; {prefix}{agent}; {rest}\n"


@pytest.mark.parametrize("text, agent", [
    (brief("designer"), "designer"),
    (brief("architect", prefix="cure:"), "architect"),
    ("- " + brief("architect", "findings: 0"), "architect"),
    ("* " + brief("designer"), "designer"),
])
def test_launch_check_counts_a_line_as_a_complete_run(text, agent):
    check = launch_check(text)
    assert agent in check.complete and check.failures(agent) == 0
    assert agent not in check.rerun() + check.spent() + check.missing()


@pytest.mark.parametrize("text", [
    "See the " + brief("designer"), "Brief review: designer\n",
    brief("reviewer"), "",
])
def test_launch_check_ignores_a_line_in_prose_or_of_another_agent(text):
    assert launch_check(text).complete == frozenset()
    assert launch_check(text).missing() == LAUNCH_AGENTS


def test_launch_check_asks_for_one_rerun_after_one_failed_run_and_none_after_two():
    one = launch_check(brief("designer", "not completed: x") + brief("architect", "findings: 0"))
    assert one.rerun() == ("designer",) and one.spent() == () and one.missing() == ()
    two = launch_check(brief("designer", "not completed: x") * 2 + brief("designer", "not completed: y", "cure:"))
    assert two.rerun() == () and two.spent() == ("designer",) and two.failures("designer") == 3


def test_launch_check_complete_line_after_a_failed_run_settles_the_agent():
    check = launch_check(brief("designer", "not completed: x") + brief("designer"))
    assert "designer" in check.complete
    assert not check.rerun() and not check.spent()


def test_launch_check_runs_are_two_per_agent():
    assert LAUNCH_RUNS == 2 and LAUNCH_AGENTS == ("designer", "architect")


CHECKED = "## Settled\n- Checked: the folder is empty; command: `ls d`; at 2026-12-15T10:00:00Z\n"


def test_a_checked_run_line_under_settled_is_accepted(h, tmp_path):
    assert submit(h, tmp_path, HEAD + CHECKED) == 0


@pytest.mark.parametrize("item, accepted", [
    ("- Use Z. Scope: this job. Source: user message \"use Z\"", True),
    ("- Use Z. Source: user message \"use Z\"\n  Scope: this job", True),
    ("- Use Z. Source: user message \"use Z\"", False),
    ("- Use Z. Scope: this job", True),
])
def test_a_decision_with_a_source_needs_a_scope(h, tmp_path, capsys, item, accepted):
    assert submit(h, tmp_path, HEAD + f"## Decisions\n{item}\n") == (0 if accepted else 1)
    err = capsys.readouterr().err
    assert ("Scope:" in err) is (not accepted)


@pytest.mark.parametrize("name", [name for name in RUN_LINES if name != "Stacked on"])
def test_every_run_line_name_passes_the_run_line_check(name):
    line = "- Checked: x; command: `ls`; at 2026-12-15T10:00:00Z" if name == "Checked" else f"- {name}: x"
    check_body(HEAD + f"## Settled\n{line}\n")


def test_a_checked_line_without_its_command_and_time_is_refused():
    with pytest.raises(HandoffError, match="command"):
        check_body("## Settled\n- Checked: the folder is empty\n")


@pytest.mark.parametrize("goal, agents", [("", "designer, architect"),
                                          ("" + NOT_COMPLETED.format(agent="designer")
                                           + brief("architect", "findings: 0"), "designer")])
def test_the_approve_refusals_read_as_cli_md_documents_them(h, tmp_path, capsys, goal, agents):
    cli = " ".join((Path(__file__).parents[2] / "knowledge/dispatcher/cli.md").read_text(encoding="utf-8").split())
    job_id, code = approve_by_auto(h, tmp_path, goal)
    assert code == 1
    error = capsys.readouterr().err.strip().removeprefix("error: ")
    documented = error.replace(job_id, "<id>").replace(agents, "<agents>")
    assert f"`{documented}`" in cli
