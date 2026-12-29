"""The handoff grammar and the delivery that ``approve`` checks against the tier."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cure_job.cli import Cli
from cure_job.goal import PLUGIN_ROOT
from tests.builders import NO_SESSION_WARNING
from cure_job.handoff import RUN_LINES, check_body, HandoffError, has_user_words, parse_handoff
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


def test_old_form_is_rejected_pointing_to_understanding(h, tmp_path, capsys):
    assert submit(h, tmp_path, HEAD + OLD_SETTLED) == 1
    err = capsys.readouterr().err
    assert all(name in err for name in ("## Settled", "## Understanding"))
    assert "## Decisions" not in err and "## Proposals" not in err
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


@pytest.mark.parametrize("body", ["## Understanding\n### Settled\n- Use Z.\n", "## Settled interface\n- Use Z.\n",
                                  "## Settled\n- Estimate: ~40 changed lines\n## Understanding\n- Use Z.\n"])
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


def tier_goal(tier):
    return f"## Rules\n\n- Tier: {tier}\n\n## Settled\n\n- Delivery: commit\n"


def approve_with_delivery(h, tmp_path, tier, by, handoff_delivery=None, config_delivery=None):
    if config_delivery is not None:
        h.root.mkdir(parents=True, exist_ok=True)
        (h.root / "config.json").write_text(json.dumps({"handoff": {"delivery": config_delivery}}), encoding="utf-8")
        h.cli = Cli(root=h.root, config_path=h.root / "config.json", claude=h.claude, clock=h.clock, out=h.lines.append)
    job_id = h.new(tmp_path)
    if handoff_delivery is not None:
        path = h.root / "jobs" / job_id / "handoff.md"
        path.write_text(path.read_text(encoding="utf-8").replace("device: none\n", f"device: none\ndelivery: {handoff_delivery}\n"),
                        encoding="utf-8")
    goal_file(h, job_id).write_text(tier_goal(tier), encoding="utf-8")
    return job_id, h.run("approve", job_id, "--by", by)


SOLO_PR_ERROR = "goal.md is tier Solo with delivery pr; a job that opens a pull request is Light or Full, so rewrite the goal"


@pytest.mark.parametrize("by", ["auto", "user"])
@pytest.mark.parametrize("handoff_delivery, config_delivery", [("pr", None), (None, "pr"), ("pr", "commit")])
def test_approve_refuses_a_solo_goal_when_the_delivery_is_pr(h, tmp_path, capsys, by, handoff_delivery, config_delivery):
    job_id, code = approve_with_delivery(h, tmp_path, "Solo", by, handoff_delivery, config_delivery)
    assert code == 1
    assert f"job {job_id}: {SOLO_PR_ERROR}" in capsys.readouterr().err
    assert rows_state(h, job_id) != "approved"


@pytest.mark.parametrize("by", ["auto", "user"])
@pytest.mark.parametrize("handoff_delivery, config_delivery", [("commit", "pr"), (None, None), (None, "commit")])
def test_approve_accepts_a_solo_goal_when_the_delivery_is_commit(h, tmp_path, by, handoff_delivery, config_delivery):
    job_id, code = approve_with_delivery(h, tmp_path, "Solo", by, handoff_delivery, config_delivery)
    assert code == 0
    assert rows_state(h, job_id) == "approved"


@pytest.mark.parametrize("tier", ["Light", "Full"])
@pytest.mark.parametrize("by", ["auto", "user"])
@pytest.mark.parametrize("handoff_delivery, config_delivery", [("pr", None), (None, "pr")])
def test_approve_accepts_light_and_full_goals_with_delivery_pr(h, tmp_path, tier, by, handoff_delivery, config_delivery):
    assert approve_with_delivery(h, tmp_path, tier, by, handoff_delivery, config_delivery)[1] == 0


@pytest.mark.parametrize("delivery", ["commit", "pr"])
def test_new_accepts_a_delivery_of_commit_or_pr(h, tmp_path, delivery):
    assert submit(h, tmp_path, HEAD.replace("device: none\n", f"device: none\ndelivery: {delivery}\n")) == 0


@pytest.mark.parametrize("delivery", ["Pr", "PR", "Commit", "push"])
def test_new_refuses_a_delivery_that_is_not_exactly_commit_or_pr(h, tmp_path, capsys, delivery):
    assert submit(h, tmp_path, HEAD.replace("device: none\n", f"device: none\ndelivery: {delivery}\n")) == 1
    err = capsys.readouterr().err
    assert f"delivery is {delivery!r}; expected commit or pr" in err
    assert not (h.root / "jobs").exists() or not list((h.root / "jobs").iterdir())


def test_new_refuses_an_empty_delivery_value_with_its_message(h, tmp_path, capsys):
    assert submit(h, tmp_path, HEAD.replace("device: none\n", "device: none\ndelivery:\n")) == 1
    assert "delivery is ''; expected commit or pr" in capsys.readouterr().err


def test_new_accepts_a_handoff_without_a_delivery_entry(h, tmp_path):
    assert submit(h, tmp_path, HEAD) == 0


def test_a_stored_handoff_with_an_invalid_delivery_still_loads(h, tmp_path):
    job_id = h.new(tmp_path)
    path = h.root / "jobs" / job_id / "handoff.md"
    path.write_text(HEAD.replace("device: none\n", "device: none\ndelivery: Pr\n"), encoding="utf-8")
    assert parse_handoff(path.read_text(encoding="utf-8")).delivery == "Pr"
    assert rows_state(h, job_id) != "invalid"


def rows_state(h, job_id):
    h.lines.clear()
    assert h.run("list", "--json") == 0
    return {row["id"]: row["state"] for row in json.loads(h.lines[0])}[job_id]


CHECKED = "## Settled\n- Checked: the folder is empty; command: `ls d`; at 2026-12-15T10:00:00Z\n"


def test_a_checked_run_line_under_settled_is_accepted(h, tmp_path):
    assert submit(h, tmp_path, HEAD + CHECKED) == 0


@pytest.mark.parametrize("heading", ["{}", "{} (from the user)", " {}", "{}  ", "{}:", "{} ##", "{} (x): ##"])
@pytest.mark.parametrize("change_case", [str, str.upper, str.lower])
@pytest.mark.parametrize("name", ["Decisions", "Proposals", "Work", "Done when"])
def test_a_retired_section_is_refused_in_each_heading_variant(h, tmp_path, capsys, name, change_case, heading):
    assert submit(h, tmp_path, HEAD + f"## {heading.format(change_case(name))}\n- Use Z.\n") == 1
    err = capsys.readouterr().err
    assert f'"## {name}"' in err and '"## Understanding"' in err
    assert not (h.root / "jobs").exists() or not list((h.root / "jobs").iterdir())


@pytest.mark.parametrize("body", ["## Understanding\n### Work\n- Use Z.\n", "## Workflow\n- Use Z.\n",
                                  "## Understanding\nThe ## Work section is gone.\n"])
def test_a_heading_that_only_resembles_a_retired_section_is_accepted(h, tmp_path, body):
    assert submit(h, tmp_path, HEAD + body) == 0


@pytest.mark.parametrize("body", ["```\n## Work\n```\n", "~~~~ text\n## Work\n~~~\n## Done when\n~~~~\n",
                                  "- item\n  ```md\n## Work\n  ```\n"])
def test_a_heading_in_a_code_fence_is_no_section(h, tmp_path, body):
    assert submit(h, tmp_path, HEAD + "## Understanding\n" + body) == 0


@pytest.mark.parametrize("body", ["```\ncode\n```\n## Work\n", "```\nnever closed\n## Work\n", "```a``` b\n## Work\n```\nx\n```\n"])
def test_a_retired_section_outside_a_code_fence_is_refused(h, tmp_path, body):
    assert submit(h, tmp_path, HEAD + "## Understanding\n" + body) == 1


@pytest.mark.parametrize("body, expected", [
    ("> use Z\n", True), ('- "use Z" (chat)\n', True), ("1. \u201cuse Z\u201d\n", True), ("* \u00abuse Z\u00bb\n", True),
    ("The chat of today:\n\n  > use Z\n", True), ('> "use Z"\n', True),
    ('- user: "use Z"\n', True), ('user (chat, 08:47): \u00abuse Z\u00bb\n', True), ("- 'don't use Z' (chat)\n", True),
    ("- \u2018use Z\u2019\n", True), ("- \u201euse Z\u201c\n", True), ("- user: '5'\n", True),
    ("- user: use Z\n", False), ("- user: \"\"\n", False), ("'tis what the user said\n", False), ("- ''\n", False),
    ("None in this session.\n", False), ("- the user said use Z\n", False), (">\n", False), ('""\n', False), ("", False),
])
def test_user_words_need_a_quoted_line(body, expected):
    assert has_user_words(f"## User's words\n\n{body}\n## Understanding\n\n> quoted elsewhere\n") is expected


def test_the_handoff_template_passes_the_body_check():
    check_body((PLUGIN_ROOT / "skills/dispatch/template.md").read_text(encoding="utf-8"))


def test_a_review_rounds_run_line_is_accepted_under_settled(h, tmp_path):
    assert submit(h, tmp_path, HEAD + "## Settled\n- Review rounds: 5\n") == 0


def test_a_stored_handoff_with_each_retired_section_still_loads(h, tmp_path):
    job_id = h.new(tmp_path)
    body = "## Decisions\n- Use Z. Source: x\n## Proposals\n- y\n## Work\n- z\n## Done when\n- w\n"
    (h.root / "jobs" / job_id / "handoff.md").write_text(HEAD + OLD_SETTLED + body, encoding="utf-8")
    assert h.cli.jobs.store.load(job_id).handoff.repos == ("/work/service-config",)
    assert rows_state(h, job_id) == "queued"


@pytest.mark.parametrize("name", [name for name in RUN_LINES if name != "Stacked on"])
def test_every_run_line_name_passes_the_run_line_check(name):
    line = "- Checked: x; command: `ls`; at 2026-12-15T10:00:00Z" if name == "Checked" else f"- {name}: x"
    check_body(HEAD + f"## Settled\n{line}\n")


def test_a_checked_line_without_its_command_and_time_is_refused():
    with pytest.raises(HandoffError, match="command"):
        check_body("## Settled\n- Checked: the folder is empty\n")


def test_the_solo_pr_refusal_reads_as_cli_md_documents_it(h, tmp_path, capsys):
    cli = " ".join((Path(__file__).parents[2] / "knowledge/dispatcher/cli.md").read_text(encoding="utf-8").split())
    job_id, code = approve_with_delivery(h, tmp_path, "Solo", "auto", handoff_delivery="pr")
    assert code == 1
    error = capsys.readouterr().err.removeprefix(NO_SESSION_WARNING + "\n").strip().removeprefix("error: ")
    assert f"`{error.replace(job_id, '<id>')}`" in cli
