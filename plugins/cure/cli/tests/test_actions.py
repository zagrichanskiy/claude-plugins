"""``actions``: the dispatcher's action table, one test per row, from hand-built records."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from cure_job.actions import STALLED_CONFIRM_SECONDS, Action, actions
from cure_job.claude import SessionStatus
from cure_job.events import Closed, Reported, SessionsRemoved
from cure_job.goal import LAUNCH_AGENTS, LAUNCH_LEASE, LaunchCheck, Start
from cure_job.handoff import Change, Device, Handoff
from cure_job.result import Result, ResultStatus
from cure_job.state import State, derive
from tests.builders import NOW, make_record, result_of, listed
from tests.test_state import A, B, launched

TIMEOUT = "short-hold timeout: device:bench held by " + B


def names(record, sessions=None, row=None):
    view = derive([record], listed(sessions or {}), NOW, frozenset())[0]
    return [action.name for action in actions(view, row or {})]


def finished(status, *extra, **kwargs):
    return make_record(A, events=(launched(A), *extra), result=result_of(status), **kwargs)


def test_invalid_job_gets_repair_with_the_problem():
    assert actions(None, {"problem": "handoff.md: bad"}) == [Action("repair", {"problem": "handoff.md: bad"})]


def test_queued_job_gets_draft():
    assert names(make_record(A)) == ["draft"]


def test_done_unreported_job_gets_report_then_remove_sessions():
    assert names(finished(ResultStatus.DONE)) == ["report", "remove-sessions"]


def test_done_reported_job_gets_remove_sessions_only():
    assert names(finished(ResultStatus.DONE, Reported(1, NOW))) == ["remove-sessions"]


def test_failed_unreported_job_gets_report_then_remove_sessions():
    assert names(finished(ResultStatus.FAILED)) == ["report", "remove-sessions"]


def test_abandoned_job_gets_remove_sessions():
    assert names(make_record(A, events=(Closed("superseded"),))) == ["remove-sessions"]


def test_needs_input_unreported_job_gets_report_then_ask_input():
    assert names(finished(ResultStatus.NEEDS_INPUT)) == ["report", "ask-input"]


def test_needs_input_reported_job_gets_ask_input_only():
    assert names(finished(ResultStatus.NEEDS_INPUT, Reported(1, NOW))) == ["ask-input"]


def test_stalled_job_gets_confirm_stalled_with_the_wait():
    record = make_record(A, events=(launched(A, age=timedelta(minutes=5)),))
    view = derive([record], listed({A: SessionStatus.IDLE}), NOW, frozenset())[0]
    assert actions(view, {}) == [Action("confirm-stalled", {"stalled-confirm-seconds": STALLED_CONFIRM_SECONDS})]


def test_lost_job_gets_ask_relaunch():
    record = make_record(A, events=(launched(A, age=timedelta(minutes=5)),))
    assert names(record, {A: SessionStatus.STOPPED}) == ["ask-relaunch"]


def test_blocked_job_gets_tell_blocked_with_waiting_for():
    record = make_record(A, events=(launched(A),))
    view = derive([record], listed({A: SessionStatus.WAITING}), NOW, frozenset())[0]
    assert view.state is State.BLOCKED
    assert actions(view, {"waiting-for": "a permission"}) == [Action("tell-blocked", {"waiting-for": "a permission"})]


@pytest.mark.parametrize("record, sessions", [
    (make_record(A, events=(launched(A, age=timedelta(seconds=1)),)), {}),
    (make_record(A, events=(launched(A),)), {A: SessionStatus.BUSY}),
    (finished(ResultStatus.DONE, Reported(1, NOW), SessionsRemoved(NOW)), {}),
    (finished(ResultStatus.FAILED, Reported(1, NOW), SessionsRemoved(NOW)), {}),
    (make_record(A, events=(Closed("x"), SessionsRemoved(NOW))), {}),
])
def test_states_with_nothing_to_do_get_no_action(record, sessions):
    assert names(record, sessions) == []


def test_awaiting_approval_job_gets_ask_approval():
    assert names(make_record(A, goal=True)) == ["ask-approval"]


def test_timeout_as_only_question_gets_ask_timeout_with_resource_and_holder():
    record = make_record(A, events=(launched(A), Reported(1, NOW)),
                         result=Result(ResultStatus.NEEDS_INPUT, (), None, (), (TIMEOUT,)))
    view = derive([record], {}, NOW, frozenset())[0]
    assert actions(view, {}) == [Action("ask-timeout",
                                        {"resource": "device:bench", "holder": B, "route": "dispatcher"})]


def _timeout_actions(questions):
    record = make_record(A, events=(launched(A), Reported(1, NOW)),
                         result=Result(ResultStatus.NEEDS_INPUT, (), None, (), questions))
    return actions(derive([record], {}, NOW, frozenset())[0], {})


@pytest.mark.parametrize("question, resource, holder", [
    ("short-hold timeout:", "", None),
    ("short-hold timeout: device:bench", "device:bench", None),
    ("short-hold timeout: device:bench repo:x held by " + A + " " + B, "device:bench repo:x", A + " " + B),
])
def test_timeout_question_without_a_single_holder_still_gets_ask_timeout(question, resource, holder):
    assert _timeout_actions((question,)) == [Action("ask-timeout", {"resource": resource, "holder": holder,
                                                                        "route": "dispatcher"})]


@pytest.mark.parametrize("questions", [
    (TIMEOUT, "another question"),
])
def test_shared_timeout_question_gets_ask_input(questions):
    record = make_record(A, events=(launched(A), Reported(1, NOW)),
                         result=Result(ResultStatus.NEEDS_INPUT, (), None, (), questions))
    assert names(record) == ["ask-input"]


def successor(*, goal=False, approved=False, **kwargs):
    record = make_record(B, goal=goal, approved=approved, **kwargs)
    return replace(record, handoff=Handoff(record.handoff.repos, Device.NONE, after=A))


def successor_names(record, predecessors=(), invalid=frozenset()):
    view = {v.record.id: v for v in derive([*predecessors, record], {}, NOW, invalid)}[B]
    return [action.name for action in actions(view, {})]


def test_job_without_after_gets_draft():
    assert names(make_record(A)) == ["draft"]


def test_held_job_after_a_predecessor_without_a_goal_gets_no_draft():
    assert successor_names(successor(), [make_record(A)]) == []


def test_held_job_after_a_predecessor_with_a_goal_gets_draft():
    assert successor_names(successor(), [make_record(A, goal=True)]) == ["draft"]


def test_held_job_with_an_unapproved_goal_after_a_valid_predecessor_gets_ask_approval():
    assert successor_names(successor(goal=True), [make_record(A)]) == ["ask-approval"]


def test_held_job_with_an_unapproved_goal_after_an_invalid_predecessor_gets_no_ask_approval():
    assert successor_names(successor(goal=True), invalid=frozenset({A})) == []


def test_held_job_with_a_failed_check_run_after_an_invalid_predecessor_gets_no_rerun_check_and_no_ask_approval():
    record = replace(successor(goal=True), launch=FAILED_ONCE)
    assert successor_names(record, invalid=frozenset({A})) == []


def test_held_job_after_an_invalid_predecessor_gets_no_draft():
    assert successor_names(successor(), invalid=frozenset({A})) == []


RERUN_GOAL = {"agents": ["designer"]}


FAILED_ONCE = LaunchCheck(frozenset({"architect"}), (("designer", 1),))


SPENT = LaunchCheck(frozenset(), (("designer", 2), ("architect", 2)))


def with_rerun(record, launch=FAILED_ONCE):
    return replace(record, launch=launch)


def test_awaiting_approval_job_with_one_failed_check_run_gets_rerun_check_and_no_ask_approval():
    record = with_rerun(make_record(A, goal=True))
    view = derive([record], listed({}), NOW, frozenset())[0]
    assert actions(view, {}) == [Action("rerun-check", RERUN_GOAL)]


def test_held_job_with_an_unapproved_goal_and_one_failed_check_run_gets_rerun_check():
    record = with_rerun(successor(goal=True))
    assert successor_names(record, [make_record(A)]) == ["rerun-check"]


def test_awaiting_approval_job_whose_check_is_spent_gets_ask_approval():
    assert names(with_rerun(make_record(A, goal=True), SPENT)) == ["ask-approval"]


def view_of(record):
    return derive([record], listed({}), NOW, frozenset())[0]


@pytest.mark.parametrize("change, launch, agents", [
    (Change.DESIGN, LaunchCheck(), ["designer", "architect"]),
    (Change.WIRING, LaunchCheck(), []),
    (Change.DESIGN, LaunchCheck(frozenset({"architect"})), ["designer"]),
    (Change.DESIGN, LaunchCheck(frozenset(), (), (Start("designer", NOW),)), ["architect"]),
])
def test_draft_carries_the_agents_still_pending(change, launch, agents):
    record = make_record(A, change=change, launch=launch)
    assert actions(view_of(record), {}) == [Action("draft", {"agents": agents})]


def test_a_held_job_without_a_goal_gets_draft_with_its_pending_agents():
    record = successor(launch=LaunchCheck())
    view = {v.record.id: v for v in derive([make_record(A, goal=True), record], {}, NOW, frozenset())}[B]
    assert actions(view, {}) == [Action("draft", {"agents": ["designer", "architect"]})]


def test_rerun_check_names_only_the_pending_agents_and_not_a_running_one():
    launch = LaunchCheck(frozenset(), (("designer", 1),), (Start("designer", NOW - LAUNCH_LEASE), Start("architect", NOW)))
    record = make_record(A, goal=True, launch=launch)
    assert actions(view_of(record), {}) == [Action("rerun-check", {"agents": ["designer"]})]


@pytest.mark.parametrize("started", [("designer",), ("designer", "architect")])
def test_no_action_is_offered_for_a_goal_whose_check_agents_are_running(started):
    launch = LaunchCheck(frozenset(set(LAUNCH_AGENTS) - set(started)), (), tuple(Start(name, NOW) for name in started))
    assert names(make_record(A, goal=True, launch=launch)) == []
