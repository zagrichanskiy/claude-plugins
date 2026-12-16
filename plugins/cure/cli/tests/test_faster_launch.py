"""The launch check by kind of change, the writer version guard and the wiring of the brief review text."""
from __future__ import annotations

import json
import re
from datetime import timedelta

import pytest

from cure_job.actions import Action, actions
from cure_job.config import plugin_version
from cure_job.errors import HandoffError
from cure_job.claude import SessionStatus
from cure_job.goal import LAUNCH_AGENTS, PLUGIN_ROOT, LaunchCheck, digest, version_key, writer_version
from cure_job.events import Approved
from cure_job.handoff import Change, parse_handoff
from cure_job.state import derive
from cure_job.store import JobStore
from tests.builders import CHECKED_GOAL, handoff_text
from tests.test_approve import _needs_input_job, goal_file
from tests.test_cli import Harness

CACHE = "/home/u/.claude/plugins/cache/zagrichanskiy/cure"
OWN = plugin_version(PLUGIN_ROOT)


@pytest.fixture
def h(root):
    return Harness(root)


def new_job(h, tmp_path, change=None):
    h.clock.advance(timedelta(minutes=1))
    source = tmp_path / "handoff.md"
    source.write_text(handoff_text(change=change), encoding="utf-8")
    h.lines.clear()
    assert h.run("new", "--slug", "x", str(source)) == 0
    return h.lines[0]


def next_actions(h):
    h.lines.clear()
    assert h.run("next", "--json") == 0
    return {entry["id"]: entry["actions"] for entry in json.loads(h.lines[0])}


def newer(version="9999.0.0"):
    return f"goal\n{CACHE}/{version}/skills/goal/rules.md\n"


@pytest.mark.parametrize("change, expected", [(None, Change.DESIGN), ("design", Change.DESIGN),
                                              ("wiring", Change.WIRING)])
def test_handoff_change_defaults_to_design(change, expected):
    assert parse_handoff(handoff_text(change=change)).change is expected


def test_handoff_change_outside_design_and_wiring_is_refused():
    with pytest.raises(HandoffError, match="change is 'other'; expected design or wiring"):
        parse_handoff(handoff_text(change="other"))


def test_draft_carries_the_launch_agents_of_the_change(h, tmp_path):
    design, wiring = new_job(h, tmp_path), new_job(h, tmp_path, "wiring")
    views = {v.record.id: v for v in derive(JobStore(h.root).load_all(), h.claude.sessions(), h.clock(), frozenset())}
    assert actions(views[design], {}) == [Action("draft", {"agents": ["designer", "architect"]})]
    assert actions(views[wiring], {}) == [Action("draft", {"agents": []})]


@pytest.mark.parametrize("complete, failed, pending", [
    (frozenset(), (), ("designer", "architect")),
    (frozenset(LAUNCH_AGENTS), (), ()),
    (frozenset({"architect"}), (("designer", 1),), ("designer",)),
    (frozenset({"architect"}), (("designer", 2),), ()),
])
def test_pending_agents_have_no_complete_line_and_runs_left(complete, failed, pending):
    assert LaunchCheck(complete, failed).pending(LAUNCH_AGENTS) == pending


def test_next_returns_rerun_check_before_ask_approval_while_a_line_is_pending(h, tmp_path):
    job_id = new_job(h, tmp_path)
    goal_file(h, job_id).write_text("goal\nBrief review: d; designer; findings: 0\n", encoding="utf-8")
    assert next_actions(h)[job_id] == ["rerun-check"]
    goal_file(h, job_id).write_text(CHECKED_GOAL, encoding="utf-8")
    assert next_actions(h)[job_id] == ["ask-approval"]


def test_a_wiring_job_without_check_lines_goes_to_ask_approval(h, tmp_path):
    job_id = new_job(h, tmp_path, "wiring")
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert next_actions(h)[job_id] == ["ask-approval"]


def test_approve_by_auto_passes_a_wiring_goal_without_check_lines(h, tmp_path):
    job_id = new_job(h, tmp_path, "wiring")
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "auto") == 0


def test_approve_by_auto_still_refuses_a_design_goal_without_check_lines(h, tmp_path, capsys):
    job_id = new_job(h, tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "auto") == 1
    assert "no launch check line for designer, architect" in capsys.readouterr().err


@pytest.mark.parametrize("text, expected", [
    (f"{CACHE}/1.2.3/a and {CACHE}/1.10.0/b", "1.10.0"),
    (f"{CACHE}/latest/a", None),
    (f"{CACHE}/1.x/a {CACHE}/2.0/b", "2.0"),
    ("no root", None),
])
def test_writer_version_is_the_newest_numeric_root(text, expected):
    assert writer_version(text) == expected


def test_version_key_reads_only_dotted_numbers():
    assert version_key("1.10.2") == (1, 10, 2) and version_key("1.a") is None and version_key(None) is None


@pytest.mark.parametrize("version, code", [("9999.0.0", 1), (OWN, 0), ("0.0.1", 0), ("main", 0)])
def test_approve_refuses_a_goal_written_by_a_newer_cure(h, tmp_path, capsys, version, code):
    job_id = new_job(h, tmp_path)
    goal_file(h, job_id).write_text(newer(version), encoding="utf-8")
    assert h.run("approve", job_id, "--by", "user") == code
    if code:
        err = capsys.readouterr().err
        assert f"goal.md was written by cure {version}; this cure-job is {OWN}; run " in err
        assert err.rstrip().endswith("and restart the dispatcher")


def test_launch_refuses_an_approved_goal_that_names_a_newer_cure(h, tmp_path, capsys):
    job_id = new_job(h, tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "user") == 0
    text = newer()
    goal_file(h, job_id).write_text(text, encoding="utf-8")
    JobStore(h.root).append_event(job_id, Approved(digest(text.encode()), "user", h.clock()))
    assert h.run("launch", job_id) == 1
    assert "was written by cure 9999.0.0" in capsys.readouterr().err
    assert h.claude.started == []


def test_resume_refuses_a_goal_that_names_a_newer_cure(h, tmp_path, capsys):
    job_id, session = _needs_input_job(h, tmp_path)
    h.claude.statuses[session] = SessionStatus.IDLE
    goal_file(h, job_id).write_text(newer(), encoding="utf-8")
    assert h.run("resume", job_id) == 1
    assert "was written by cure 9999.0.0" in capsys.readouterr().err
    assert h.claude.resumed == []


def test_brief_review_task_appears_only_in_the_core_and_the_flows():
    holders = sorted(str(path.relative_to(PLUGIN_ROOT)) for path in PLUGIN_ROOT.rglob("*")
                     if path.is_file() and "cli" not in path.relative_to(PLUGIN_ROOT).parts[:1]
                     and "BRIEF REVIEW" in path.read_text(encoding="utf-8", errors="ignore"))
    assert holders == ["knowledge/design-advisor/core.md", "knowledge/dispatcher/flows.md"]


@pytest.mark.parametrize("name", ["skills/goal/rules.md", "agents/orchestrator.md"])
def test_goal_rules_hold_no_launch_check_not_completed_bullet(name):
    text = (PLUGIN_ROOT / name).read_text(encoding="utf-8")
    assert not re.search(r"^\s*- .*Launch check not completed", text, re.MULTILINE)
