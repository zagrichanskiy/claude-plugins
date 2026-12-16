"""Builders for hand-made job records and job directories, shared by the state and provider tests."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cure_job.claude import Session, SessionStatus
from cure_job.events import Approved, Event
from cure_job.goal import digest
from cure_job.goal import LAUNCH_AGENTS, PLUGIN_ROOT, LaunchCheck
from cure_job.handoff import Change, Device, Handoff
from cure_job.job import JobRecord
from cure_job.kinds import JobDirectories, job_rules
from cure_job.result import Result, ResultStatus

NOW = datetime(2026, 10, 13, 18, 0, 0, tzinfo=timezone.utc)
REPO = "/work/video-core"
GOAL_DIGEST = digest(b"goal")
CHECKED_GOAL = "goal\nBrief review: d; designer; findings: 0\nBrief review: d; architect; findings: 0\n"


def settings_args(job_id: str, plugin_root: Path = PLUGIN_ROOT, branch: str | None = None,
                  allow_rules: tuple[str, ...] = (), directories: JobDirectories | None = None) -> tuple[str, ...]:
    """The ``--settings`` pair ``launch`` and ``resume`` add: allow rules for the worker's job and the read commands,
    the job rules of ``kinds.job_rules``, ``CURE_JOB_ID`` and the acceptance of messages from other sessions."""
    cure_job = f"{plugin_root}/bin/cure-job"
    allow = [f"Bash({cure_job} {command} {job_id} *)" for command in ("finish", "claim", "release", "ask", "answered")]
    allow.append(f"Bash({cure_job} await-answer {job_id})")
    allow += [f"Bash({cure_job} {command} *)" for command in ("config get", "list")]
    allow.append(f"Bash({cure_job} finish --help)")
    allow.append(f"Bash({cure_job} review-log *)")
    work, read = (directories.work, directories.read) if directories else ((), ())
    job_allow, job_deny = job_rules(branch, allow_rules, work=work, read=read)
    return ("--settings", json.dumps({"permissions": {"allow": allow + job_allow, "deny": job_deny}, "env": {"CURE_JOB_ID": job_id},
                                      "crossSessionInbound": "accept"}, separators=(",", ":")))


def worktree_directories(home: Path, job_id: str, repos=(REPO,)) -> JobDirectories:
    """The directories of a worktree job whose worktree root is ``home/dev/worktrees``."""
    checkouts = tuple(str(home / "dev" / "worktrees" / os.path.basename(repo) / job_id) for repo in repos)
    return JobDirectories(checkouts[0], checkouts, tuple(repos))


def listed(statuses: dict[str, SessionStatus]) -> dict[str, Session]:
    """A session listing that lists each name with its status."""
    return {name: Session(status) for name, status in statuses.items()}


def handoff_text(repos=(REPO,), device="none", after: str | None = None, branch: str | None = None,
                 change: str | None = None) -> str:
    lines = ["---", "repos:"] + [f"  - {repo}" for repo in repos] + [f"device: {device}"]
    if after is not None:
        lines.append(f"after: {after}")
    if branch is not None:
        lines.append(f"branch: {branch}")
    if change is not None:
        lines.append(f"change: {change}")
    lines += ["---", "", "# Outcome", ""]
    return "\n".join(lines)


def make_record(job_id: str, *, repos=(REPO,), device: Device = Device.NONE, goal: bool = False,
                approved: bool = False, events: tuple[Event, ...] = (), result: Result | None = None,
                result_mtime: datetime | None = None, events_mtime: datetime | None = None,
                change: Change = Change.DESIGN, launch: LaunchCheck | None = None) -> JobRecord:
    """``approved`` implies ``goal`` and puts an approval of the goal before ``events``. A record without ``launch``
    carries a complete launch check line for each agent."""
    if approved:
        events = (Approved(GOAL_DIGEST, "user", NOW),) + tuple(events)
    return JobRecord(
        id=job_id, dir=Path("/state/jobs") / job_id, handoff=Handoff(tuple(repos), device, change=change),
        launch=launch if launch is not None else LaunchCheck(frozenset(LAUNCH_AGENTS)),
        goal_digest=GOAL_DIGEST if goal or approved else None, events=tuple(events), result=result,
        result_mtime=result_mtime if result is not None else None, events_mtime=events_mtime,
    )


def result_of(status: ResultStatus, unproven: tuple[str, ...] = (), problem: str | None = None) -> Result:
    return Result(status, unproven, problem)


def set_age(path: Path, now: datetime, age: timedelta) -> None:
    """Back-date ``path`` so that its mtime is ``age`` before ``now``."""
    stamp = (now - age).timestamp()
    os.utime(path, (stamp, stamp))
