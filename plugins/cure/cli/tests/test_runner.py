"""``SessionRunner`` and the kind declarations: settings bytes, start order and the stop of ended sessions."""
from __future__ import annotations

import itertools
import json
from dataclasses import replace
from pathlib import Path

import pytest

from cure_job.claude import SessionStatus
from cure_job.errors import ClaudeError, PluginError
from cure_job.events import SessionStarted
from cure_job.kinds import WORK, End, JobDirectories, StartContext, job_rules, settings_arguments
from cure_job.providers.jobs import JobsProvider
from cure_job.runner import SessionRunner
from cure_job.store import JobStore
from tests.builders import NOW, handoff_text, make_record
from tests.fakes import FakeClaude, FakeClock, fake_id

JOB = "261013-1000-video-core-a"
PLUGIN = Path("/plugins/cure")
NEEDS_INPUT = "---\nstatus: needs-input\nquestion: which?\n---\n"

#: ``WorkerSettings(Path("/plugins/cure"), JOB).arguments()[1]`` as commit c0eee6f prints it, with the ``ask``,
#: ``answered`` and ``await-answer`` rules and ``crossSessionInbound``.
MAIN_WORK_SETTINGS = (
    '{"permissions":{"allow":["Bash(/plugins/cure/bin/cure-job finish 261013-1000-video-core-a *)",'
    '"Bash(/plugins/cure/bin/cure-job claim 261013-1000-video-core-a *)",'
    '"Bash(/plugins/cure/bin/cure-job release 261013-1000-video-core-a *)",'
    '"Bash(/plugins/cure/bin/cure-job ask 261013-1000-video-core-a *)",'
    '"Bash(/plugins/cure/bin/cure-job answered 261013-1000-video-core-a *)",'
    '"Bash(/plugins/cure/bin/cure-job await-answer 261013-1000-video-core-a)",'
    '"Bash(/plugins/cure/bin/cure-job config get *)","Bash(/plugins/cure/bin/cure-job list *)",'
    '"Bash(/plugins/cure/bin/cure-job finish --help)","Bash(/plugins/cure/bin/cure-job review-log *)"]},"env":{"CURE_JOB_ID":"261013-1000-video-core-a"},'
    '"crossSessionInbound":"accept"}'
)
DIRECTORIES = JobDirectories("/job/a", ("/job/a", "/job/b"), ("/user/a",))
_JOB_ALLOW, _JOB_DENY = job_rules(None, work=DIRECTORIES.work, read=DIRECTORIES.read)
MAIN_WORK_SETTINGS = json.dumps(
    {**(base := json.loads(MAIN_WORK_SETTINGS)),
     "permissions": {"allow": base["permissions"]["allow"] + _JOB_ALLOW, "deny": _JOB_DENY}},
    separators=(",", ":"))


def context() -> StartContext:
    return StartContext(make_record(JOB), None, PLUGIN, "launch", 1, JOB, {})


def test_work_settings_are_main_settings_plus_the_job_rules():
    assert settings_arguments(WORK, context(), DIRECTORIES) == ["--settings", MAIN_WORK_SETTINGS]


@pytest.mark.parametrize("changes", [{"name": "probe"}, {"end": End.EVENT}])
def test_only_work_ends_with_the_result(changes):
    with pytest.raises(ValueError, match="only work ends with result.md"):
        replace(WORK, **changes)


@pytest.mark.parametrize("deny, expected_deny", [
    ((), None),
    (("Bash(rm {job_dir} *)",), [f"Bash(rm /state/jobs/{JOB} *)"]),
])
@pytest.mark.parametrize("summary_lines, bare", [(0, [f"Bash(/plugins/cure/bin/cure-job end {JOB} probe)"]), (1, [])])
def test_an_event_kind_gets_its_end_rule_and_its_own_deny_rules_before_the_job_rules(deny, expected_deny,
                                                                                    summary_lines, bare):
    kind = replace(WORK, name="probe", end=End.EVENT, allow=("Bash({cure_job} list *)",), deny=deny,
                   summary_lines=summary_lines)
    settings = json.loads(settings_arguments(kind, context(), DIRECTORIES)[1])
    assert list(settings) == ["permissions", "env"]
    job_allow, job_deny = _JOB_ALLOW, _JOB_DENY
    assert settings["permissions"]["allow"] == ["Bash(/plugins/cure/bin/cure-job list *)", *bare,
                                                f"Bash(/plugins/cure/bin/cure-job end {JOB} probe *)", *job_allow]
    assert settings["permissions"]["deny"] == [*(expected_deny or []), *job_deny]


@pytest.fixture
def store(tmp_path):
    return JobStore(tmp_path / "state")


@pytest.fixture
def claude():
    return FakeClaude()


def needs_input_job(store, claude, clock) -> str:
    """A job whose run 1 ended needs-input while its session is still listed live."""
    job_id = JobsProvider(store, claude, clock).new(handoff_text(), "x")
    store.goal_path(job_id).write_text("goal", encoding="utf-8")
    store.append_event(job_id, SessionStarted("work", 1, job_id, NOW, 1))
    store.result_path(job_id).write_text(NEEDS_INPUT, encoding="utf-8")
    claude.statuses[job_id] = SessionStatus.IDLE
    return job_id


def test_a_refused_resume_stops_nothing_and_archives_nothing(store, claude, tmp_path):
    clock = FakeClock(NOW)
    job_id = needs_input_job(store, claude, clock)
    jobs = JobsProvider(store, claude, clock, plugin_root=tmp_path / "no-plugin")
    with pytest.raises(PluginError):
        jobs.resume(job_id)
    assert claude.stopped == [] and claude.resumed == []
    assert store.result_path(job_id).read_text(encoding="utf-8") == NEEDS_INPUT


@pytest.mark.parametrize("resumable", [True, False])
def test_a_start_stops_a_live_ended_session_only_of_a_kind_that_is_not_resumable(store, claude, resumable):
    clock = FakeClock(NOW)
    job_id = needs_input_job(store, claude, clock)
    kind = replace(WORK, resumable=resumable, prepare=lambda ctx: "prompt", agent=lambda ctx: None,
                   session_name=lambda job_id, n: f"{job_id}-run-{n}")
    runner = SessionRunner(store, claude, clock, PLUGIN, lambda seconds: None, lambda: 0.0, kinds={"work": kind})
    assert runner.start(store.load(job_id), kind, "launch") == f"{job_id}-run-2"
    assert claude.stopped == ([] if resumable else [fake_id(job_id)])
    assert store.job_dir(job_id).joinpath("result-1.md").read_text(encoding="utf-8") == NEEDS_INPUT


def test_a_start_under_the_name_of_an_earlier_session_still_listed_after_claude_rm_starts_nothing(store, claude):
    clock = FakeClock(NOW)
    job_id = needs_input_job(store, claude, clock)
    claude.statuses[job_id] = SessionStatus.STOPPED
    claude.remove = claude.removed.append
    kind = replace(WORK, prepare=lambda ctx: "prompt", agent=lambda ctx: None)
    ticks = itertools.count()
    runner = SessionRunner(store, claude, clock, PLUGIN, lambda seconds: None, lambda: float(next(ticks)),
                           kinds={"work": kind})
    with pytest.raises(ClaudeError, match=f"session {job_id} still listed after claude rm"):
        runner.start(store.load(job_id), kind, "launch")
    assert claude.started == [] and claude.removed == [fake_id(job_id)]
    assert store.result_path(job_id).is_file()


@pytest.mark.parametrize("listed, expected", [("listed-uuid", "listed-uuid"), (None, None)])
def test_a_start_records_the_session_id_the_listing_reports_after_it_and_none_when_it_reports_none(store, claude,
                                                                                                   listed, expected):
    clock = FakeClock(NOW)
    job_id = needs_input_job(store, claude, clock)
    kind = replace(WORK, prepare=lambda ctx: "prompt", agent=lambda ctx: None,
                   session_name=lambda job_id, n: f"{job_id}-run-{n}")
    name = f"{job_id}-run-2"
    start = claude.start

    def start_listed_without_an_id(*args):
        start(*args)
        claude.uuids[name] = None

    claude.start = start_listed_without_an_id
    ticks = itertools.count()
    runner = SessionRunner(store, claude, clock, PLUGIN, lambda seconds: claude.uuids.update({name: listed}),
                           lambda: float(next(ticks)), kinds={"work": kind})
    assert runner.start(store.load(job_id), kind, "launch") == name
    assert store.load(job_id).latest("work").uuid == expected


def test_a_start_records_the_new_session_id_not_that_of_a_stopped_session_of_the_same_name(store, claude):
    clock = FakeClock(NOW)
    job_id = needs_input_job(store, claude, clock)
    kind = replace(WORK, prepare=lambda ctx: "prompt", agent=lambda ctx: None,
                   session_name=lambda job_id, n: f"{job_id}-run-{n}")
    name = f"{job_id}-run-2"
    claude.statuses[name] = SessionStatus.STOPPED
    claude.uuids[name] = "stale-uuid"
    start = claude.start

    def start_not_yet_listed(*args):
        start(*args)
        claude.statuses[name] = SessionStatus.STOPPED
        claude.uuids[name] = "stale-uuid"

    claude.start = start_not_yet_listed
    ticks = itertools.count()
    runner = SessionRunner(store, claude, clock, PLUGIN, lambda seconds: claude.uuids.update({name: "new-uuid"}),
                           lambda: float(next(ticks)), kinds={"work": kind})
    assert runner.start(store.load(job_id), kind, "launch") == name
    assert store.load(job_id).latest("work").uuid == "new-uuid"
    assert claude.removed == []


def test_a_start_records_the_session_without_an_id_when_the_listing_fails_after_the_start(store, claude):
    clock = FakeClock(NOW)
    job_id = needs_input_job(store, claude, clock)
    kind = replace(WORK, prepare=lambda ctx: "prompt", agent=lambda ctx: None,
                   session_name=lambda job_id, n: f"{job_id}-run-{n}")
    name = f"{job_id}-run-2"
    start = claude.start

    def start_then_fail_listing(*args):
        start(*args)
        claude.fail_sessions = ClaudeError("claude agents is down")

    claude.start = start_then_fail_listing
    runner = SessionRunner(store, claude, clock, PLUGIN, lambda seconds: None, lambda: 0.0, kinds={"work": kind})
    assert runner.start(store.load(job_id), kind, "launch") == name
    latest = store.load(job_id).latest("work")
    assert (latest.name, latest.uuid) == (name, None)
