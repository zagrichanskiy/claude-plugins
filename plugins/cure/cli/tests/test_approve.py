"""Issue 34: approval of a goal, the state ``approved``, the lock holders of unlaunched jobs, the ``next`` actions.

Each test names the "Done when" item of the issue it pins."""
from __future__ import annotations

import collections
import json
from datetime import timedelta

import pytest

from cure_job.actions import Action, actions
from cure_job.clock import format_local
from cure_job.claude import SessionStatus
from cure_job.config import plugin_version
from cure_job.events import Approved
from cure_job.goal import PLUGIN_ROOT, digest
from cure_job.store import JobStore
from cure_job.state import LAUNCH_GRACE, State, derive
from tests.builders import (CHECKED_GOAL, NEEDS_INPUT_RESULT, NOW, handoff_text, make_record, listed,
                            needs_input_job)
from tests.test_cli import Harness
from tests.test_jobs import Harness as ProviderHarness, new_job
from tests.test_state import A, B, states
from tests.fakes import FakeClaude, FakeClock

DONE_RESULT = "---\nstatus: done\n---\n"


@pytest.fixture
def h(root):
    return Harness(root)


def rows(h):
    h.lines.clear()
    assert h.run("list", "--json") == 0
    return {row["id"]: row for row in json.loads(h.lines[0])}


def goal_file(h, job_id):
    return h.root / "jobs" / job_id / "goal.md"


def event_lines(h, job_id):
    path = h.root / "jobs" / job_id / "dispatch.jsonl"
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


# --- Done when 1 ---------------------------------------------------------------------------------------

def test_done_when_1_blocked_job_with_a_goal_lists_held_with_goal_true(h, tmp_path):
    first = h.new(tmp_path)
    h.approve(first)
    second = h.new(tmp_path, after=first)
    goal_file(h, second).write_text("goal", encoding="utf-8")
    row = rows(h)[second]
    assert (row["state"], row["goal"], row["approved"]) == ("held", True, False)


def test_done_when_1_blocked_job_without_a_goal_lists_held_with_goal_false(h, tmp_path):
    first = h.new(tmp_path)
    h.approve(first)
    second = h.new(tmp_path, after=first)
    row = rows(h)[second]
    assert (row["state"], row["goal"], row["approved"]) == ("held", False, False)


# --- Done when 2 ---------------------------------------------------------------------------------------

def test_done_when_2_approve_then_launch_succeeds(h, tmp_path):
    job_id = h.new(tmp_path)
    h.approve(job_id)
    assert h.run("launch", job_id) == 0
    assert rows(h)[job_id]["state"] == "running"


def test_done_when_2_launch_without_approve_exits_one_naming_approve(h, tmp_path, capsys):
    job_id = h.new(tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("launch", job_id) == 1
    assert f"cure-job approve {job_id}" in capsys.readouterr().err
    assert h.claude.started == []


def test_done_when_2_launch_of_a_queued_job_exits_one(h, tmp_path):
    job_id = h.new(tmp_path)
    assert h.run("launch", job_id) == 1
    assert h.claude.started == []


# --- Done when 3 ---------------------------------------------------------------------------------------

def test_done_when_3_editing_the_goal_after_approve_returns_to_awaiting_approval(h, tmp_path):
    job_id = h.new(tmp_path)
    h.approve(job_id)
    assert rows(h)[job_id]["state"] == "approved"
    goal_file(h, job_id).write_text("goal, edited", encoding="utf-8")
    row = rows(h)[job_id]
    assert (row["state"], row["approved"]) == ("awaiting-approval", False)


def test_done_when_3_edited_goal_cannot_be_launched(h, tmp_path):
    job_id = h.new(tmp_path)
    h.approve(job_id)
    goal_file(h, job_id).write_text("goal, edited", encoding="utf-8")
    assert h.run("launch", job_id) == 1
    assert h.claude.started == []


def test_done_when_3_editing_the_goal_of_a_held_approved_job_revokes_the_approval(h, tmp_path):
    first = h.new(tmp_path)
    h.approve(first)
    second = h.new(tmp_path, after=first)
    h.approve(second)
    assert (rows(h)[second]["state"], rows(h)[second]["approved"]) == ("held", True)
    goal_file(h, second).write_text("goal, edited", encoding="utf-8")
    row = rows(h)[second]
    assert (row["state"], row["approved"]) == ("held", False)


def test_done_when_3_restoring_the_goal_bytes_restores_the_approval(h, tmp_path):
    job_id = h.new(tmp_path)
    h.approve(job_id)
    goal_file(h, job_id).write_text("goal, edited", encoding="utf-8")
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert rows(h)[job_id]["state"] == "approved"


# --- Done when 4 ---------------------------------------------------------------------------------------

def test_done_when_4_held_approved_job_lists_approved_after_the_blocker_is_done_with_no_new_event(h, tmp_path):
    first = h.new(tmp_path)
    h.approve(first)
    assert h.run("launch", first) == 0
    second = h.new(tmp_path, after=first)
    h.approve(second)
    assert rows(h)[second]["state"] == "held"
    before = event_lines(h, second)
    (h.root / "jobs" / first / "result.md").write_text(DONE_RESULT, encoding="utf-8")
    row = rows(h)[second]
    assert (row["state"], row["approved"]) == ("approved", True)
    assert event_lines(h, second) == before


def test_done_when_4_held_approved_job_lists_approved_after_the_blocker_is_closed(h, tmp_path):
    first = h.new(tmp_path)
    h.approve(first)
    second = h.new(tmp_path)
    h.approve(second)
    assert h.run("close", first) == 0
    assert rows(h)[second]["state"] == "approved"


def test_done_when_4_held_unapproved_job_lists_awaiting_approval_after_the_blocker_is_done(h, tmp_path):
    first = h.new(tmp_path)
    h.approve(first)
    assert h.run("launch", first) == 0
    second = h.new(tmp_path)
    goal_file(h, second).write_text("goal", encoding="utf-8")
    (h.root / "jobs" / first / "result.md").write_text(DONE_RESULT, encoding="utf-8")
    assert rows(h)[second]["state"] == "awaiting-approval"


# --- Done when 5 ---------------------------------------------------------------------------------------

def test_done_when_5_launch_of_a_needs_input_job_needs_no_approval(h, tmp_path):
    job_id, session = needs_input_job(h, tmp_path)
    del h.claude.statuses[session]
    assert rows(h)[job_id]["approved"] is False
    assert h.run("launch", job_id) == 0
    assert len(h.claude.started) == 2


def test_done_when_5_resume_of_a_needs_input_job_needs_no_approval(h, tmp_path):
    job_id, session = needs_input_job(h, tmp_path)
    h.claude.statuses[session] = SessionStatus.IDLE
    assert rows(h)[job_id]["approved"] is False
    assert h.run("resume", job_id) == 0
    assert len(h.claude.resumed) == 1


def test_done_when_5_relaunch_of_a_lost_job_needs_no_approval(h, tmp_path):
    job_id = h.new(tmp_path)
    h.approve(job_id)
    assert h.run("launch", job_id) == 0
    goal_file(h, job_id).write_text("goal, edited", encoding="utf-8")
    h.claude.statuses[h.lines[-1]] = SessionStatus.STOPPED
    h.clock.advance(LAUNCH_GRACE + timedelta(seconds=1))
    assert rows(h)[job_id]["state"] == "lost"
    assert h.run("launch", job_id) == 0


# --- Done when 6 ---------------------------------------------------------------------------------------

def test_done_when_6_lower_id_regains_its_place_when_the_approval_of_the_higher_id_is_revoked():
    result = states([make_record(A, goal=True), make_record(B, goal=True)])
    assert result == {A: State.AWAITING_APPROVAL, B: State.AWAITING_APPROVAL}


# --- Done when 9 ---------------------------------------------------------------------------------------

X, Y = "/work/x", "/work/y"


def test_done_when_9_derive_does_not_raise_when_a_resource_is_unheld():
    views = derive([make_record(A, repos=(X, Y), goal=True)], {}, NOW, frozenset())
    assert views[0].state is State.AWAITING_APPROVAL


def test_done_when_9_launch_after_the_holder_ends_succeeds_with_resources_unheld(tmp_path):
    claude, clock = FakeClaude(), FakeClock(NOW)
    jobs = ProviderHarness(JobStore(tmp_path / "state"), claude, clock)
    holder = new_job(jobs, clock, repos=(X,), approved=True)
    jobs.launch(holder)
    wide = new_job(jobs, clock, repos=(X, Y), approved=True)
    (jobs.store.job_dir(holder) / "result.md").write_text(DONE_RESULT, encoding="utf-8")
    assert jobs.launch(wide) == wide


# --- Done when 10 --------------------------------------------------------------------------------------

def _names(records, job_id, sessions=None):
    view = {v.record.id: v for v in derive(records, listed(sessions or {}), NOW, frozenset())}[job_id]
    return [action.name for action in actions(view, {})]


def test_done_when_10_held_job_without_a_goal_gets_draft():
    assert _names([make_record(A, approved=True), make_record(B)], B) == ["draft"]


def test_done_when_10_held_job_with_an_unapproved_goal_gets_ask_approval():
    assert _names([make_record(A, approved=True), make_record(B, goal=True)], B) == ["ask-approval"]


def test_done_when_10_approved_job_gets_launch():
    assert _names([make_record(A, approved=True)], A) == ["launch"]


def test_done_when_10_next_json_reports_the_actions_through_the_command(h, tmp_path):
    first = h.new(tmp_path)
    h.approve(first)
    second = h.new(tmp_path)
    third = h.new(tmp_path, repos=("/work/other",))
    goal_file(h, third).write_text(CHECKED_GOAL, encoding="utf-8")
    h.lines.clear()
    assert h.run("next", "--json") == 0
    by_id = {entry["id"]: entry["actions"] for entry in json.loads(h.lines[0])}
    assert by_id[first] == ["launch"]
    assert by_id[second] == ["draft"]
    assert by_id[third] == ["ask-approval"]


# --- Done when 12 --------------------------------------------------------------------------------------

def test_done_when_12_approve_writes_one_approved_event_with_the_goal_digest(h, tmp_path):
    job_id = h.new(tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "user") == 0
    events = [json.loads(line) for line in event_lines(h, job_id)]
    assert len(events) == 1
    assert events[0]["event"] == "approved"
    assert events[0]["goal"] == digest(b"goal")
    assert events[0]["by"] == "user"
    assert "at" in events[0]


def test_done_when_12_the_same_digest_again_writes_nothing(h, tmp_path):
    job_id = h.new(tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "user") == 0
    before = event_lines(h, job_id)
    assert h.run("approve", job_id, "--by", "user") == 0
    assert h.run("approve", job_id, "--by", "auto") == 0
    assert event_lines(h, job_id) == before


def test_done_when_12_a_changed_goal_gets_a_new_approved_event(h, tmp_path):
    job_id = h.new(tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    h.run("approve", job_id, "--by", "user")
    goal_file(h, job_id).write_text("goal, edited", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "user") == 0
    digests = [json.loads(line)["goal"] for line in event_lines(h, job_id)]
    assert len(digests) == 2 and digests[0] != digests[1]
    assert rows(h)[job_id]["state"] == "approved"


def test_done_when_12_by_auto_is_recorded(h, tmp_path):
    job_id = h.new(tmp_path)
    goal_file(h, job_id).write_text(
        CHECKED_GOAL,
        encoding="utf-8")
    assert h.run("approve", job_id, "--by", "auto") == 0
    assert json.loads(event_lines(h, job_id)[0])["by"] == "auto"


def test_done_when_12_by_rejects_an_unknown_approver(h, tmp_path):
    job_id = h.new(tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    with pytest.raises(SystemExit) as caught:
        h.run("approve", job_id, "--by", "robot")
    assert caught.value.code != 0
    assert event_lines(h, job_id) == []


def test_done_when_12_approve_without_a_goal_exits_one_and_writes_nothing(h, tmp_path, capsys):
    job_id = h.new(tmp_path)
    assert h.run("approve", job_id, "--by", "user") == 1
    assert "goal" in capsys.readouterr().err
    assert event_lines(h, job_id) == []


def test_done_when_12_approve_of_a_launched_closed_or_finished_job_exits_one(h, tmp_path):
    launched_id = h.new(tmp_path, repos=("/work/a",))
    h.approve(launched_id)
    h.run("launch", launched_id)
    closed_id = h.new(tmp_path, repos=("/work/b",))
    goal_file(h, closed_id).write_text("goal", encoding="utf-8")
    h.run("close", closed_id)
    for job_id in (launched_id, closed_id):
        before = event_lines(h, job_id)
        assert h.run("approve", job_id, "--by", "user") == 1
        assert event_lines(h, job_id) == before


def test_done_when_12_list_json_shows_goal_and_approved_for_each_stage(h, tmp_path):
    queued = h.new(tmp_path, repos=("/work/a",))
    awaiting = h.new(tmp_path, repos=("/work/b",))
    goal_file(h, awaiting).write_text("goal", encoding="utf-8")
    approved = h.new(tmp_path, repos=("/work/c",))
    h.approve(approved)
    data = rows(h)
    assert [(data[j]["goal"], data[j]["approved"]) for j in (queued, awaiting, approved)] == [
        (False, False), (True, False), (True, True)]


CACHE = "/home/u/.claude/plugins/cache/zagrichanskiy/cure"
OWN = plugin_version(PLUGIN_ROOT)
RUNNING = "is running; apply its report first"
UNWRITTEN = "has a run with no line; write its `not completed` line"


def written_by(version):
    return f"Before work item 1, read {CACHE}/{version}/skills/goal/rules.md in full.\n"


def queue_job(h, tmp_path, change=None):
    h.clock.advance(timedelta(minutes=1))
    source = tmp_path / "handoff.md"
    source.write_text(handoff_text(change=change), encoding="utf-8")
    h.lines.clear()
    assert h.run("new", "--slug", "x", str(source)) == 0
    return h.lines[0]


def next_actions(h):
    h.lines.clear()
    assert h.run("next", "--json") == 0
    return collections.defaultdict(list, {entry["id"]: entry["actions"] for entry in json.loads(h.lines[0])})


def error_of(capsys):
    return capsys.readouterr().err


def test_check_started_appends_the_agents_once_and_the_time(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    assert h.run("check-started", job_id, "architect", "architect") == 0
    event = json.loads(event_lines(h, job_id)[0])
    assert (event["event"], event["agents"], event["at"]) == ("check-started", ["architect"],
                                                             format_local(h.clock()))


def test_check_started_refuses_a_job_that_is_not_waiting_for_its_approval(h, tmp_path, capsys):
    job_id = queue_job(h, tmp_path)
    h.approve(job_id)
    assert h.run("check-started", job_id, "architect") == 1
    assert "check-started needs queued, held or awaiting-approval" in error_of(capsys)
    assert event_lines(h, job_id)[0].startswith('{"event":"approved"')


@pytest.mark.parametrize("agent", ["reviewer", "designer"])
def test_check_started_refuses_an_agent_outside_the_launch_check(h, tmp_path, agent):
    job_id = queue_job(h, tmp_path)
    with pytest.raises(SystemExit):
        h.run("check-started", job_id, agent)
    assert event_lines(h, job_id) == []


def test_next_offers_rerun_check_before_a_start_and_not_for_an_agent_inside_its_lease(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert next_actions(h)[job_id] == ["rerun-check"]
    assert h.run("check-started", job_id, "architect") == 0
    assert next_actions(h)[job_id] == []
    h.clock.advance(timedelta(minutes=16))
    assert next_actions(h)[job_id] == ["rerun-check"]


def test_next_offers_ask_approval_once_the_architect_has_a_line(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    assert h.run("check-started", job_id, "architect") == 0
    goal_file(h, job_id).write_text(CHECKED_GOAL, encoding="utf-8")
    assert next_actions(h)[job_id] == ["ask-approval"]


def test_a_job_with_no_start_events_and_a_not_completed_line_is_still_offered_one_rerun(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    goal_file(h, job_id).write_text("## Settled\nBrief review: d; architect; not completed: x\n", encoding="utf-8")
    assert next_actions(h)[job_id] == ["rerun-check"]


def test_approve_by_auto_waits_for_a_running_check_before_any_other_refusal(h, tmp_path, capsys):
    job_id = queue_job(h, tmp_path)
    assert h.run("check-started", job_id, "architect") == 0
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "auto") == 1
    assert f"the launch check of architect {RUNNING}" in error_of(capsys)


def test_approve_by_auto_asks_for_the_line_of_a_run_that_has_none_before_the_missing_check(h, tmp_path, capsys):
    job_id = queue_job(h, tmp_path)
    assert h.run("check-started", job_id, "architect") == 0
    h.clock.advance(timedelta(minutes=16))
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "auto") == 1
    assert f"the launch check of architect {UNWRITTEN}" in error_of(capsys)


def test_approve_by_auto_passes_once_the_unwritten_runs_have_their_lines(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    assert h.run("check-started", job_id, "architect") == 0
    h.clock.advance(timedelta(minutes=16))
    goal_file(h, job_id).write_text(CHECKED_GOAL, encoding="utf-8")
    assert h.run("approve", job_id, "--by", "auto") == 0


def test_approve_by_auto_passes_a_wiring_goal_without_check_lines_and_refuses_a_design_goal(h, tmp_path, capsys):
    wiring, design = queue_job(h, tmp_path, "wiring"), queue_job(h, tmp_path)
    for job_id in (wiring, design):
        goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert next_actions(h)[wiring] == ["ask-approval"]
    assert h.run("approve", wiring, "--by", "auto") == 0
    assert h.run("approve", design, "--by", "auto") == 1
    assert "no launch check line for architect" in error_of(capsys)


@pytest.mark.parametrize("version, code", [("9999.0.0", 1), (OWN, 0), ("0.0.1", 0), ("main", 0)])
def test_approve_refuses_a_goal_written_by_a_newer_cure(h, tmp_path, capsys, version, code):
    job_id = queue_job(h, tmp_path)
    goal_file(h, job_id).write_text(written_by(version), encoding="utf-8")
    assert h.run("approve", job_id, "--by", "user") == code
    if code:
        assert error_of(capsys).strip() == (f"error: job {job_id}: goal.md was written by cure {version}; "
                                           f"this cure-job is {OWN}; restart the dispatcher")


def test_approve_ignores_a_newer_path_quoted_outside_the_rules_line(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    goal_file(h, job_id).write_text(f"goal\n{CACHE}/9999.0.0/skills/goal/rules.md\n", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "user") == 0


def test_launch_refuses_an_approved_goal_that_names_a_newer_cure_before_any_start(h, tmp_path, capsys):
    job_id = queue_job(h, tmp_path)
    text = written_by("9999.0.0")
    goal_file(h, job_id).write_text(text, encoding="utf-8")
    JobStore(h.root).append_event(job_id, Approved(digest(text.encode()), "user", h.clock()))
    assert h.run("launch", job_id) == 1
    assert "was written by cure 9999.0.0" in error_of(capsys)
    assert h.claude.started == []


def test_resume_refuses_a_goal_that_names_a_newer_cure_before_any_resume(h, tmp_path, capsys):
    job_id, session = needs_input_job(h, tmp_path)
    h.claude.statuses[session] = SessionStatus.IDLE
    goal_file(h, job_id).write_text(written_by("9999.0.0"), encoding="utf-8")
    assert h.run("resume", job_id) == 1
    assert "was written by cure 9999.0.0" in error_of(capsys)
    assert h.claude.resumed == []


LOST_LINES = "## Settled\nBrief review: d; architect; not completed: no report before the dispatcher restarted\n"


def start_lines(h, job_id):
    return [json.loads(line) for line in event_lines(h, job_id) if '"check-started"' in line]


def test_check_started_records_the_not_completed_lines_written_so_far_per_agent(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    goal_file(h, job_id).write_text("## Settled\nBrief review: d; architect; not completed: x\n", encoding="utf-8")
    assert h.run("check-started", job_id, "architect") == 0
    assert start_lines(h, job_id)[0]["failures"] == [1]


def test_checks_lost_ends_every_running_start_once_and_a_new_start_reads_running_again(h, tmp_path, capsys):
    job_id = queue_job(h, tmp_path)
    idle = queue_job(h, tmp_path)
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("check-started", job_id, "architect") == 0
    h.lines.clear()
    assert h.run("checks-lost") == 0
    assert h.lines == [job_id]
    assert next_actions(h)[job_id] == ["rerun-check"]
    lines = event_lines(h, job_id)
    h.lines.clear()
    assert h.run("checks-lost") == 0
    assert (h.lines, event_lines(h, job_id), event_lines(h, idle)) == ([], lines, [])
    goal_file(h, job_id).write_text(LOST_LINES, encoding="utf-8")
    assert h.run("check-started", job_id, "architect") == 0
    assert next_actions(h)[job_id] == []
    h.clock.advance(timedelta(minutes=1))
    assert h.run("approve", job_id, "--by", "auto") == 1
    assert f"the launch check of architect {RUNNING}" in error_of(capsys)


def test_approve_by_auto_asks_for_a_line_for_a_start_that_checks_lost_ended(h, tmp_path, capsys):
    job_id = queue_job(h, tmp_path)
    assert h.run("check-started", job_id, "architect") == 0
    assert h.run("checks-lost") == 0
    goal_file(h, job_id).write_text("goal", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "auto") == 1
    assert f"the launch check of architect {UNWRITTEN}" in error_of(capsys)


def test_check_started_refuses_an_agent_whose_lost_run_has_no_line_and_writes_nothing(h, tmp_path, capsys):
    job_id = queue_job(h, tmp_path)
    assert h.run("check-started", job_id, "architect") == 0
    assert h.run("checks-lost") == 0
    before = event_lines(h, job_id)
    assert h.run("check-started", job_id, "architect") == 1
    assert (f"job {job_id}: the launch check of architect has a run with no line; write its `not completed` line "
            "before starting it again") in error_of(capsys)
    assert event_lines(h, job_id) == before


def test_a_restart_after_the_line_is_written_reads_running_and_approve_by_auto_refuses_it(h, tmp_path, capsys):
    job_id = queue_job(h, tmp_path)
    assert h.run("check-started", job_id, "architect") == 0
    assert h.run("checks-lost") == 0
    goal_file(h, job_id).write_text(LOST_LINES, encoding="utf-8")
    assert h.run("check-started", job_id, "architect") == 0
    assert start_lines(h, job_id)[-1]["failures"] == [1]
    assert h.run("approve", job_id, "--by", "auto") == 1
    assert f"the launch check of architect {RUNNING}" in error_of(capsys)


DESIGNER_LINE = "## Settled\nBrief review: d; designer; findings: 0\n"


def waiting_job(h, tmp_path, state):
    if state == "awaiting-approval":
        return queue_job(h, tmp_path)
    blocker = h.new(tmp_path)
    h.approve(blocker)
    return h.new(tmp_path, after=blocker)


def old_designer_start(h, job_id):
    line = {"event": "check-started", "agents": ["designer"], "failures": [0], "at": format_local(h.clock())}
    with (h.root / "jobs" / job_id / "dispatch.jsonl").open("a", encoding="utf-8") as events:
        events.write(json.dumps(line, separators=(",", ":")) + "\n")


def test_approve_by_auto_passes_a_goal_with_only_the_architect_line(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    goal_file(h, job_id).write_text(CHECKED_GOAL, encoding="utf-8")
    assert next_actions(h)[job_id] == ["ask-approval"]
    assert h.run("approve", job_id, "--by", "auto") == 0


@pytest.mark.parametrize("state", ["held", "awaiting-approval"])
def test_a_waiting_job_with_only_the_designer_line_is_offered_architect_and_then_approved(h, tmp_path, state):
    job_id = waiting_job(h, tmp_path, state)
    goal_file(h, job_id).write_text(DESIGNER_LINE, encoding="utf-8")
    assert rows(h)[job_id]["state"] == state
    h.lines.clear()
    assert h.run("next", "--json") == 0
    item = next(entry for entry in json.loads(h.lines[0]) if entry["id"] == job_id)
    assert (item["actions"], item["args"][0]["agents"]) == (["rerun-check"], ["architect"])
    assert h.run("approve", job_id, "--by", "auto") == 1
    goal_file(h, job_id).write_text(DESIGNER_LINE + "Brief review: d; architect; findings: 0\n", encoding="utf-8")
    assert h.run("approve", job_id, "--by", "auto") == 0


@pytest.mark.parametrize("minutes, lost", [(5, False), (16, False), (5, True)])
def test_a_designer_start_of_an_older_cure_does_not_keep_a_job_refused(h, tmp_path, minutes, lost):
    job_id = queue_job(h, tmp_path)
    old_designer_start(h, job_id)
    if lost:
        assert h.run("checks-lost") == 0
    h.clock.advance(timedelta(minutes=minutes))
    goal_file(h, job_id).write_text(CHECKED_GOAL, encoding="utf-8")
    assert next_actions(h)[job_id] == ["ask-approval"]
    assert h.run("approve", job_id, "--by", "auto") == 0


def test_a_designer_line_that_says_not_completed_asks_for_no_rerun(h, tmp_path):
    job_id = queue_job(h, tmp_path)
    goal_file(h, job_id).write_text("## Settled\nBrief review: d; designer; not completed: x\n"
                                    + "Brief review: d; architect; findings: 0\n", encoding="utf-8")
    assert next_actions(h)[job_id] == ["ask-approval"]
    assert h.run("approve", job_id, "--by", "auto") == 0
