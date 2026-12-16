"""The twenty job operations.

Every operation except ``new``, ``approve``, ``finish``, ``end``, ``reported``, ``release``, ``ask``, ``answered``,
``await_answer`` and ``requested`` reads one snapshot of the state root, derives the job states from it and makes its
writes. ``approve``, ``finish``, ``end``, ``reported``, ``release``, ``ask``, ``answered``, ``await_answer`` and
``requested`` read only their own job; ``ask`` also reads the session list.
``claim``, ``check_started`` and ``checks_lost`` run their check and their write under :meth:`JobStore.locked` and read
no session list. No other operation holds the lock, so their check and write
are not atomic across processes.

A job whose stored files do not read is invalid. ``list`` shows it, ``prune``
skips it, and every other operation refuses it by id. Its resources and its
launched events are unknown, so it may hold any resource whatever its id:
``launch``, ``resume`` and ``claim`` of every other job refuse while it exists.
The other operations name no resource, so they do not.
"""
from __future__ import annotations

import functools
import os
import time
from datetime import timedelta
from pathlib import Path
from typing import Callable, Mapping, NamedTuple, NoReturn, Sequence

from .. import ledger, slot, worktree
from ..claude import Claude, Session
from ..clock import Clock, format_local
from ..config import Config
from ..errors import (ClaudeError, CureJobError, GitError, HandoffError, JobStateError, ResourceHeld, StoreError,
                      UnknownJob)
from ..events import (Answered, Approved, Asked, CheckStarted, ChecksLost, Claim, Closed, Origin, Release, Reported,
                      Requested)
from ..goal import PLUGIN_ROOT, tier
from ..handoff import check_body, parse_submitted, stamp
from ..job_id import make_id, slug_of
from ..result import Report, render_result
from ..job import JobRecord
from ..events import WORK
from ..kinds import KINDS, SessionKind, refuse_newer_writer
from ..kinds import WORK as WORK_KIND
from ..rules import Check, Op, check
from ..runner import Continuation, SessionRunner, Stopped
from ..state import (HALF_CREATED_AGE, JobView, State, derive, expired, holders, needs_liveness, needs_sessions,
                     retention)
from ..store import InvalidJob, JobStore, Snapshot


class Listing(NamedTuple):
    views: list[JobView]
    invalid: list[InvalidJob]


#: The longest ``claim --wait`` fits one foreground Bash call under its 600 s
#: cap. A waiting claim polls the store this often.
CLAIM_WAIT_MAX_SECONDS = 540
CLAIM_POLL_SECONDS = 10.0
#: ``await-answer`` reads the job this often.
ANSWER_POLL_SECONDS = 10.0


class JobsProvider:
    def __init__(self, store: JobStore, claude: Claude, clock: Clock, plugin_root: Path = PLUGIN_ROOT,
                 sleep: Callable[[float], None] = time.sleep, monotonic: Callable[[], float] = time.monotonic,
                 config: Config = Config(), kinds: Mapping[str, SessionKind] = KINDS,
                 projects_root: Path | None = None, version: str | None = None):
        self.store = store
        # The Claude Code projects directory that holds the session transcripts; without it no tokens are read.
        self.projects_root = projects_root
        self.kinds = kinds
        self.config = config
        self.claude = claude
        self.clock = clock
        self.version = version
        # The wait of ``claim --wait``; a test passes a fake pair so that it never waits.
        self.sleep = sleep
        self.monotonic = monotonic
        self.runner = SessionRunner(store, claude, clock, plugin_root, sleep, monotonic, kinds, config["worktree.root"],
                                    config["slots.root"], config["slots.count"], config["launch.allow-rules"], version)

    def new(self, text: str, slug: str, origin: str | None = None, ticket_summary: str | None = None) -> str:
        """Queue the handoff ``text`` as a new job reporting back to ``origin`` and return the job id.
        ``ticket_summary``, when given, replaces the handoff's ``ticket-summary``."""
        handoff = parse_submitted(text)
        check_body(text)
        if handoff.after is not None:
            snapshot = self.store.snapshot()
            if handoff.after not in {job.id for job in [*snapshot.records, *snapshot.invalid]}:
                raise UnknownJob(f"after: unknown job {handoff.after}: "
                                 f"{self.store.job_dir(handoff.after)} holds no handoff.md")
        created = self.clock()
        try:
            base = make_id(created, os.path.basename(handoff.launch_dir), slug, handoff.ticket)
        except ValueError as e:
            raise HandoffError(f"cannot build a job id: {e}") from e
        return self.store.create(base, lambda job_id: stamp(text, job_id, created, origin, ticket_summary))

    def views(self) -> list[JobView]:
        return self.listing().views

    def job_records(self) -> list[dict]:
        """The last ledger record of each job, current or removed; it holds the totals of every run."""
        last = {}
        for text in self.store.ledgers():
            for row in ledger.records(text):
                last[row.get("job")] = row
        return list(last.values())

    def listing(self) -> Listing:
        """The views of the readable jobs and the invalid jobs, from one snapshot."""
        snapshot = self.store.snapshot()
        # The session list costs one run of the binary, so it is read only
        # when the view of some job depends on it.
        sessions: Mapping[str, Session] = {}
        if needs_liveness(snapshot.records):
            sessions = self.claude.sessions()
        elif needs_sessions(snapshot.records):
            try:
                sessions = self.claude.sessions()
            except ClaudeError:  # ClaudeOutcomeUnknown included
                # Only reachability reads the list: every origin reads unreachable, so the dispatcher asks.
                pass
        return self._listing(snapshot, sessions)

    def _listing(self, snapshot: Snapshot, sessions: Mapping[str, Session]) -> Listing:
        invalid_ids = {job.id for job in snapshot.invalid}
        return Listing(derive(snapshot.records, sessions, self.clock(), invalid_ids,
                              timedelta(seconds=self.config["launch-grace-seconds"])), snapshot.invalid)

    def launch(self, job_id: str, claude_args: Sequence[str] = ()) -> str:
        """Start the next run of ``job_id`` and return the session name."""
        listing = self.listing()
        view = self._find(listing, job_id)
        record = view.record
        check(Op.START, self._check(listing, view, "launch", functools.cache(self.claude.sessions), WORK_KIND))
        return self.runner.start(record, WORK_KIND, "launch", claude_args)

    def resume(self, job_id: str, claude_args: Sequence[str] = (), caller_job: str | None = None) -> str:
        """Continue the session of a needs-input job as its next run and return the session name.

        The session keeps its name, so the new run records the same session. A
        session that is no longer listed raises :class:`SessionGone`: the caller
        starts a new run with ``launch`` instead. ``caller_job`` is the job of the
        calling session; a job's own session is refused.
        """
        snapshot = self.store.snapshot()
        sessions = self.claude.sessions()
        listing = self._listing(snapshot, sessions)
        view = self._find(listing, job_id)
        record = view.record
        check(Op.CONTINUE, self._check(listing, view, "resume", lambda: sessions, WORK_KIND, caller_job=caller_job))
        name = record.session
        return self.runner.start(record, WORK_KIND, "resume", claude_args,
                                 continuation=Continuation(name, sessions[name]))

    def start(self, job_id: str, kind: SessionKind, claude_args: Sequence[str] = (),
              input_text: str | None = None) -> str:
        """Start the next session of ``kind`` for ``job_id`` and return the session name."""
        listing = self.listing()
        view = self._find(listing, job_id)
        check(Op.START, self._check(listing, view, "start", functools.cache(self.claude.sessions), kind,
                                    has_input=input_text is not None))
        return self.runner.start(view.record, kind, "start", claude_args, input_text)

    def end(self, job_id: str, kind: SessionKind, summary: Sequence[str] = ()) -> None:
        """Record the end of the open session of ``kind`` with ``summary``. Reads only this job."""
        record = self.store.load(job_id)
        check(Op.END, Check(record, "end", kind=kind, summary=summary))
        self.runner.end(record, kind, summary)

    def _check(self, listing: Listing, view: JobView, operation: str,
               sessions: Callable[[], Mapping[str, Session]] | None = None, kind: SessionKind | None = None,
               has_input: bool = False, caller_job: str | None = None) -> Check:
        return Check(view.record, operation, view=view, views=listing.views, invalid=listing.invalid,
                     sessions=sessions, kind=kind, kinds=self.kinds, has_input=has_input, caller_job=caller_job)

    def approve(self, job_id: str, by: str) -> None:
        """Record the approval of the current ``goal.md`` of an unlaunched job without open items.

        Reads only this job. A second call for the same goal writes nothing.
        """
        record = self.store.load(job_id)
        check(Op.APPROVE, Check(record, "approve"))
        if record.approved:
            return
        text = self.store.read_goal(job_id)
        refuse_newer_writer(job_id, text, self.version)
        if tier(text) == "Solo" and (record.handoff.delivery or self.config["handoff.delivery"]) == "pr":
            raise JobStateError(f"job {job_id}: goal.md is tier Solo with delivery pr; a job that opens a pull "
                                "request is Light or Full, so rewrite the goal")
        if by == "auto":
            now, agents = self.clock(), record.launch_agents
            running, missing = record.launch_running(now), record.launch.missing(agents)
            rerun = record.launch.rerun(agents, now)
            if running:
                raise JobStateError(f"job {job_id}: the launch check of {', '.join(running)} is running; apply its "
                                    "report first")
            unwritten = record.launch.unwritten(agents, now)
            if unwritten:
                raise JobStateError(f"job {job_id}: the launch check of {', '.join(unwritten)} has a run with no "
                                    "line; write its `not completed` line")
            if missing:
                raise JobStateError(f"job {job_id}: goal.md has no launch check line for "
                                    f"{', '.join(missing)}; run the launch check first")
            if rerun:
                raise JobStateError(f"job {job_id}: the launch check of {', '.join(rerun)} did not "
                                    "complete; run it once more (rerun-check)")
        self.store.append_event(job_id, Approved(record.goal_digest, by, self.clock()))

    def check_started(self, job_id: str, agents: Sequence[str]) -> None:
        with self.store.locked():
            view = self._find(self._listing(self.store.snapshot(), {}), job_id)
            if view.state not in (State.QUEUED, State.HELD, State.AWAITING_APPROVAL):
                raise JobStateError(f"job {job_id} is {view.state.value}; check-started needs "
                                    f"{State.QUEUED.value}, {State.HELD.value} or {State.AWAITING_APPROVAL.value}")
            agents, now, launch = tuple(dict.fromkeys(agents)), self.clock(), view.record.launch
            unwritten = launch.unwritten(agents, now)
            if unwritten:
                raise JobStateError(f"job {job_id}: the launch check of {', '.join(unwritten)} has a run with no "
                                    "line; write its `not completed` line before starting it again")
            failures = tuple(launch.failures(agent) for agent in agents)
            self.store.append_event(job_id, CheckStarted(agents, now, failures))

    def checks_lost(self) -> list[str]:
        with self.store.locked():
            now = self.clock()
            ended = [record.id for record in self.store.snapshot().records if record.launch_running(now)]
            for job_id in ended:
                self.store.append_event(job_id, ChecksLost(now))
        return ended

    def claim(self, job_id: str, names: Sequence[str], wait: float = 0) -> None:
        """Add ``names`` to the resources ``job_id`` names. Returns when the job holds every one.

        Every name is granted or none. A held resource is polled for up to ``wait`` seconds, then raises
        :class:`ResourceHeld`. Each poll takes and drops the store lock; no sleep runs under it.
        Every name is a short hold, and a run that holds a short hold claims nothing new,
        so no two runs wait for each other.
        """
        if not 0 <= wait <= CLAIM_WAIT_MAX_SECONDS:
            raise ValueError(f"wait {wait} is outside 0..{CLAIM_WAIT_MAX_SECONDS}")
        deadline = self.monotonic() + wait
        while True:
            with self.store.locked():
                held = self._claim_once(job_id, names)
            if held is None:
                return
            remaining = deadline - self.monotonic()
            if remaining <= 0:
                raise ResourceHeld(*held)
            self.sleep(min(CLAIM_POLL_SECONDS, remaining))

    def _claim_once(self, job_id: str, names: Sequence[str]) -> tuple[str, str] | None:
        """Append the claims and return ``None``, or return the first held resource and its holder."""
        snapshot = self.store.snapshot()
        record = self._find_record(snapshot, job_id)
        check(Op.CLAIM, Check(record, "claim", invalid=snapshot.invalid, names=names))
        # Holders need only the records: a lost holder keeps its holds.
        held = holders(snapshot.records)
        for name in names:
            holder = held.get(name)
            if holder not in (None, job_id):
                return name, holder
        self.store.append_events(job_id, [Claim(name, record.run) for name in dict.fromkeys(names)
                                          if name not in record.resources])
        return None

    def release(self, job_id: str, name: str) -> None:
        """End the short hold of ``job_id`` on ``name``. Returns when the job does not hold it.

        Reads only this job. An abandoned job holds nothing, so a release has nothing to end and gets no write.
        """
        record = self.store.load(job_id)
        if record.closed is None and name in record.resources:
            self.store.append_event(job_id, Release(name))

    def close(self, job_id: str, reason: str = "") -> None:
        """Abandon ``job_id``. A job with a session must be stopped first."""
        listing = self.listing()
        check(Op.CLOSE, self._check(listing, self._find(listing, job_id), "close"))
        self.store.append_event(job_id, Closed(reason))

    def set_origin(self, job_id: str, address: str) -> None:
        """Record ``address`` as the session ``job_id`` reports back to.

        Refused once the job has an origin, and once it has a launched run: the run reads its origin at start.
        """
        listing = self.listing()
        check(Op.ORIGIN, self._check(listing, self._find(listing, job_id), "origin"))
        self.store.append_event(job_id, Origin(address, self.clock()))

    def stop(self, job_id: str, kind: SessionKind | None = None) -> list[Stopped]:
        """Stop the latest session of ``kind`` of ``job_id``, or without ``kind`` that of every kind
        the job has, work first.

        Returns when the binary lists no live entry under any of the session names. A
        session that is already not live is not an error: relaunch and abandon
        of a lost job start with ``stop``.
        """
        snapshot = self.store.snapshot()
        # Always read: the answer is about the session, whatever the job state.
        sessions = self.claude.sessions()
        listing = self._listing(snapshot, sessions)
        view = self._find(listing, job_id)
        check(Op.STOP, self._check(listing, view, "stop", lambda: sessions, kind))
        if kind is not None:
            kinds = [kind.name]
        else:
            kinds = sorted(dict.fromkeys(session.kind for session in view.record.sessions),
                           key=lambda name: name != WORK)
        return self.runner.stop(view.record, kinds, sessions)

    def remove_sessions(self, job_id: str) -> list[str]:
        """Stop and delete the session of every run of a done, failed or abandoned job and return the deleted names.

        An open job may still use them. Records ``sessions-removed`` once no session of the job is listed.
        """
        snapshot = self.store.snapshot()
        sessions = self.claude.sessions()
        listing = self._listing(snapshot, sessions)
        view = self._find(listing, job_id)
        check(Op.REMOVE_SESSIONS, self._check(listing, view, "remove-sessions", lambda: sessions))
        return self.runner.remove_all(view.record, sessions)

    def mark_reported(self, job_id: str) -> None:
        """Record that the origin session was told of the latest run's result.

        Reads only this job. A second call for the same run writes nothing.
        """
        record = self.store.load(job_id)
        check(Op.REPORTED, Check(record, "reported"))
        if record.reported:
            return
        self.store.append_event(job_id, Reported(record.run, self.clock()))

    def ask(self, job_id: str, question: Sequence[str], caller_job: str | None) -> str:
        """Record that the run session of ``job_id`` asks its origin ``question`` and return the origin.

        Reads this job and the session list. Refused unless ``caller_job`` is the job and its origin is a live session.
        """
        record = self.store.load(job_id)
        check(Op.ASK, Check(record, "ask", sessions=functools.cache(self.claude.sessions), caller_job=caller_job))
        self.store.append_event(job_id, Asked(record.run, tuple(question), self.clock()))
        return record.origin

    def answered(self, job_id: str, answer: Sequence[str], caller_job: str | None) -> None:
        """Record ``answer`` to the latest question of the job's run. Reads only this job.

        A question already answered gets no write.
        """
        record = self.store.load(job_id)
        check(Op.ANSWERED, Check(record, "answered", caller_job=caller_job))
        if record.question is None:
            return
        self.store.append_event(job_id, Answered(record.run, tuple(answer), self.clock()))

    def await_answer(self, job_id: str, caller_job: str | None) -> None:
        """Return once the pending question of the job's run is answered. Reads only this job, every
        :data:`ANSWER_POLL_SECONDS`.

        Refused unless ``caller_job`` is the job and its run asked a question; refused as soon as the run has a
        result or the job is abandoned.
        """
        while True:
            record = self.store.load(job_id)
            check(Op.AWAIT_ANSWER, Check(record, "await-answer", caller_job=caller_job))
            if record.question is None:
                return
            self.sleep(ANSWER_POLL_SECONDS)

    def requested(self, job_id: str, action: str) -> None:
        """Record that the dispatcher sent ``action`` of the job's latest run to the origin. Reads only this job."""
        record = self.store.load(job_id)
        self.store.append_event(job_id, Requested(record.run, action, self.clock(), record.request_goal(action)))

    def finish(self, job_id: str, report: Report) -> Path:
        """Write ``report`` as the ``result.md`` of a launched job, then append its job record to ``ledger.jsonl``,
        and return the ``result.md`` path.

        Reads this job, the session list only for a session recorded without its uuid, and no other job's files.
        """
        record = self.store.load(job_id)
        path = self.store.result_path(job_id)
        check(Op.END, Check(record, "finish", kind=WORK_KIND))
        if not self.store.write_result(job_id, render_result(report)):
            raise JobStateError(f"job {job_id} already has {path}")
        try:
            self.store.append_ledger(job_id, self._job_record(record, report))
        except StoreError as e:
            raise StoreError(f"job {job_id}: {path} is written; its ledger record is not: {e}") from e
        return path

    def _job_record(self, record: JobRecord, report: Report) -> dict:
        """The ledger record of ``record``. A value that does not read is ``None``."""
        try:
            handoff_text = self.store.read_handoff(record.id)
        except CureJobError:
            handoff_text = None
        try:
            goal_text = self.store.read_goal(record.id)
        except CureJobError:
            goal_text = None
        repo = os.path.basename(record.handoff.launch_dir)
        orchestrator, subagents = [], []
        for uuid in self._session_uuids(record):
            main, found = ledger.locate(self.projects_root, uuid)
            orchestrator.extend([main] if main is not None else [])
            subagents.extend(found)
        return ledger.job_record(
            job_id=record.id, date=format_local(self.clock()), repo=repo,
            slug=slug_of(record.id, repo),
            tier=tier(goal_text) if goal_text is not None else None, outcome=report.status.value,
            est_lines=ledger.est_lines(handoff_text) if handoff_text is not None else None,
            lines=self._changed_lines(record), orchestrator=ledger.read_usage(orchestrator),
            subagents=ledger.read_usage(subagents))

    def _session_uuids(self, record: JobRecord) -> list[str]:
        """The recorded uuid of each session, else the uuid listed under its name."""
        if self.projects_root is None:
            return []
        unrecorded = [session.name for session in record.sessions if session.uuid is None]
        listed: Mapping[str, Session] = {}
        if unrecorded:
            try:
                listed = self.claude.sessions()
            except ClaudeError:
                pass
        found = [session.uuid for session in record.sessions if session.uuid is not None]
        found += [listed[name].uuid for name in unrecorded if name in listed and listed[name].uuid]
        return list(dict.fromkeys(found))

    def _changed_lines(self, record: JobRecord) -> dict[str, int | None] | None:
        """The changed lines of the checkout of the first repository in each git toplevel since its start commit."""
        repos = record.handoff.repos
        try:
            if record.slot is None:
                checkouts = worktree.paths(record.worktree_root or self.config["worktree.root"], repos, record.id)
            else:
                workspace = slot.find_workspace(repos[0])
                if workspace is None:
                    return None
                checkouts = {repo: Path(record.slot) / os.path.relpath(repo, workspace)
                             for repo in worktree.firsts(repos).values()}
        except GitError:
            return None
        lines: dict[str, int | None] = {}
        for repo, checkout in checkouts.items():
            start = record.start_commits.get(repo)
            try:
                lines[repo] = worktree.git.changed_lines(checkout, start) if start is not None else None
            except GitError:
                lines[repo] = None
        return lines

    def prune_half_created(self) -> list[Path]:
        """Remove the directories an interrupted ``new`` left, after one day. Return their paths."""
        now = self.clock()
        return [entry.path for entry in self.store.half_created()
                if now - entry.mtime > HALF_CREATED_AGE and self.store.remove_half_created(entry)]

    def prune(self, failed: Callable[[str, GitError], None] | None = None,
              left: Callable[[str, Path, GitError], None] | None = None) -> list[str]:
        """Remove every :func:`expired` job that no open job names as ``after``, with its worktrees but not
        its branches or its slot. Return the removed ids. A job whose worktrees cannot be found stays and goes to
        ``failed``. A worktree git refuses to remove stays on disk, goes to ``left``, and its job is removed."""
        now = self.clock()
        kept_for = retention(self.config)
        views = self.views()
        predecessors = {view.after.id for view in views if view.after is not None and view.state.is_open}
        removed = []
        for view in views:
            if expired(view, now, kept_for) and view.record.id not in predecessors:
                record = view.record
                try:
                    kept = [] if record.slot is not None else worktree.remove_all(
                        record.worktree_root or self.config["worktree.root"], record.handoff.repos, record.id)
                except GitError as e:
                    if failed is None:
                        raise
                    failed(record.id, e)
                    continue
                for path, error in kept:
                    if left is None:
                        raise error
                    left(record.id, path, error)
                self.store.remove(view.record.id)
                removed.append(view.record.id)
        return removed

    def _find(self, listing: Listing, job_id: str) -> JobView:
        for view in listing.views:
            if view.record.id == job_id:
                return view
        self._refuse_missing(listing.invalid, job_id)

    def _find_record(self, snapshot: Snapshot, job_id: str) -> JobRecord:
        for record in snapshot.records:
            if record.id == job_id:
                return record
        self._refuse_missing(snapshot.invalid, job_id)

    def _refuse_missing(self, invalid_jobs: Sequence[InvalidJob], job_id: str) -> NoReturn:
        for invalid in invalid_jobs:
            if invalid.id == job_id:
                raise StoreError(f"job {job_id} is invalid: {invalid.problem}")
        raise UnknownJob(f"unknown job {job_id}: {self.store.job_dir(job_id)} holds no handoff.md")
