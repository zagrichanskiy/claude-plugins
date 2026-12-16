"""The start, stop and removal of the sessions of a job, one protocol for every kind.

The caller runs the refusals of :mod:`cure_job.rules` first. A start then prepares, so a refusal of
``prepare`` comes before any stop, archive or ``claude`` call.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Iterable, Mapping, NamedTuple, Sequence

from . import resource, slot, trust, worktree
from .claude import Claude, Session
from .clock import Clock
from .config import DEFAULTS
from .errors import ClaudeError, ClaudeOutcomeUnknown, StoreError
from .errors import SlotError
from .events import (Claim, SessionEnded, SessionsRemoved, SessionStarted, SessionStopped, WorktreeOpened,
                     CheckoutStarted)
from .job import JobRecord
from .kinds import KINDS, End, JobDirectories, SessionKind, StartContext, settings_arguments
from .sessions import listed_live
from .state import phase_of
from .store import JobStore

#: How long a stop or a removal waits for the listing to drop the session, or a start for it to report the
#: session's ``sessionId``, and how often each reads the listing meanwhile.
STOP_TIMEOUT_SECONDS = 15.0
STOP_POLL_SECONDS = 0.5


class Continuation(NamedTuple):
    """The session a start continues, by name and as listed."""
    name: str
    listed: Session


class Stopped(NamedTuple):
    session: str
    #: False when the session was already not live and nothing was stopped.
    was_live: bool


def _slot_checkout(path: Path, workspace: Path, repo: str) -> Path:
    """The place in the slot ``path`` of ``repo``, a path of ``workspace``."""
    return path / os.path.relpath(os.path.abspath(repo), workspace)


class SessionRunner:
    def __init__(self, store: JobStore, claude: Claude, clock: Clock, plugin_root: Path,
                 sleep: Callable[[float], None], monotonic: Callable[[], float],
                 kinds: Mapping[str, SessionKind] = KINDS, worktree_root: str = DEFAULTS["worktree.root"],
                 slots_root: str = DEFAULTS["slots.root"], slots_count: int = DEFAULTS["slots.count"],
                 allow_rules: Sequence[str] = DEFAULTS["launch.allow-rules"], version: str | None = None):
        self.store = store
        self.claude = claude
        self.clock = clock
        self.plugin_root = plugin_root
        # The wait of a stop; a test passes a fake pair so that it never waits.
        self.sleep = sleep
        self.monotonic = monotonic
        self.kinds = kinds
        self.worktree_root = worktree_root
        self.slots_root = slots_root
        self.slots_count = slots_count
        self.allow_rules = allow_rules
        self.version = version

    def start(self, record: JobRecord, kind: SessionKind, operation: str, claude_args: Sequence[str] = (),
              input_text: str | None = None, continuation: Continuation | None = None) -> str:
        """Start the next session of ``kind`` for ``record``, or continue ``continuation``; return its name.

        A new session that takes the name of an earlier session of the job deletes that session first.
        ``input_text`` is copied to the kind's input file of this session before the start."""
        job_id = record.id
        n = sum(1 for session in record.sessions if session.kind == kind.name) + 1
        name = continuation.name if continuation is not None else kind.session_name(job_id, n)
        inputs = {kind.input: self.store.input_path(job_id, kind.input, n)} if input_text is not None else {}
        ctx = StartContext(record, self.store, self.plugin_root, operation, n, name, inputs, self.version)
        prompt = kind.prepare(ctx)
        agent = kind.agent(ctx)
        directories = self._directories(record)
        cwd = directories.session
        defaults = [found for repo in dict.fromkeys([cwd, *record.handoff.repos])
                    if (found := worktree.git.default_branch(repo)) is not None]
        arguments = [*(["--agent", agent] if agent is not None else []),
                     *settings_arguments(kind, ctx, directories, self.allow_rules, defaults),
                     *kind.default_args, *claude_args]
        trust.mark_trusted(cwd)
        in_worktree = record.worktree_root is None and slot.find_workspace(record.handoff.repos[0]) is None
        if continuation is not None:
            # Resuming a live session starts a copy, so it is stopped first.
            self._stop_session(continuation.name, continuation.listed)
            session_uuid = continuation.listed.uuid
        else:
            earlier = self.claude.sessions().get(name)
            if earlier is not None and any(session.name == name for session in record.sessions):
                self._remove_session(name, earlier)
                earlier = None
            session_uuid = None
        self._stop_ended(record)
        result_kind = kind.end is End.RESULT
        # result-<run>.md takes the number of the run that wrote it.
        archived = result_kind and self.store.archive_result(job_id, record.run)
        for stem in inputs:
            self.store.write_input(job_id, stem, n, input_text)
        unknown = None
        try:
            if continuation is not None:
                self.claude.resume(name, session_uuid, cwd, prompt, arguments)
            else:
                self.claude.start(name, cwd, prompt, arguments)
                session_uuid = self._listed_uuid(name, earlier.uuid if earlier is not None else None)
        except ClaudeOutcomeUnknown as e:
            # The session may exist. Recorded, it derives launched, then
            # running or lost, and the lock rule covers it.
            unknown = e
        except ClaudeError:
            # Put result.md back, so a retry sees the same state and uses the
            # same run number and session name.
            if archived:
                self.store.restore_result(job_id, record.run)
            raise
        try:
            self.store.append_event(job_id, SessionStarted(kind.name, n, name, self.clock(),
                                                           n if result_kind else record.run,
                                                           tuple(path.name for path in inputs.values()),
                                                           self._root(record) if in_worktree else None,
                                                           session_uuid))
        except StoreError as e:
            what = f"session {name}" if result_kind else f"{kind.name} session {n}, {name},"
            raise StoreError(f"job {job_id}: {what} may be running and is not recorded; "
                             f"stop it before a retry: {e}") from e
        if unknown is not None:
            if result_kind:
                raise ClaudeOutcomeUnknown(f"{unknown}; recorded as run {n}, session {name}: "
                                           "list shows it launched, then running or lost") from unknown
            raise ClaudeOutcomeUnknown(f"{unknown}; recorded as {kind.name} session {n}, {name}") from unknown
        return name

    def _directories(self, record: JobRecord) -> JobDirectories:
        """The job's directories: in its slot when the first repository is in a ``repo`` tool workspace, else in its
        worktrees. The first session of a job readies its slot and checks out the job's branch there. A repository
        outside the workspace has no checkout in the slot."""
        repos = record.handoff.repos
        workspace = slot.find_workspace(repos[0])
        if workspace is None:
            session = self._worktree(record)
            worktrees = worktree.paths(self._root(record), repos, record.id).values()
            return JobDirectories(str(session), tuple(str(path) for path in worktrees), repos)
        path = self._take_slot(record)
        if not record.sessions:
            self._open_slot(record, workspace, path)
        checkouts = tuple(str(_slot_checkout(path, workspace, repo)) for repo in repos
                          if Path(os.path.abspath(repo)).is_relative_to(workspace))
        return JobDirectories(checkouts[0], checkouts, repos)

    def _take_slot(self, record: JobRecord) -> Path:
        """The job's slot. A job without one claims the lowest numbered slot no open job holds."""
        if record.slot is not None:
            return Path(record.slot)
        root = os.path.expanduser(self.slots_root)
        with self.store.locked():
            held = {other.slot for other in self.store.snapshot().records if not phase_of(other).is_terminal}
            for n in range(1, self.slots_count + 1):
                name = resource.slot(os.path.join(root, str(n)))
                if resource.slot_path(name) not in held:
                    self.store.append_event(record.id, Claim(name, record.run))
                    return Path(resource.slot_path(name))
        raise SlotError(f"no free slot: open jobs hold all {self.slots_count} slots under {root}")

    def _open_slot(self, record: JobRecord, workspace: Path, path: Path) -> None:
        """Stop the sessions of the jobs that held ``path`` before, ready it, copy the local branches of the ``after``
        predecessor's slot into it, then check out the job's branch, or the branch of its predecessor when it names
        none.

        ``prune`` keeps the predecessor's record while this job is open, so its slot is known here."""
        holders = [other for other in self.store.snapshot().records
                   if other.id != record.id and other.slot == str(path) and other.session_names]
        if holders:
            listed = self.claude.sessions()
            for name in dict.fromkeys(name for other in holders for name in other.session_names):
                self._stop_session(name, listed.get(name))
        slot.ready(workspace, path)
        before = self.store.load(record.handoff.after) if record.handoff.after is not None else None
        after = None
        if before is not None and before.slot is not None:
            slot.copy_branches(workspace, Path(before.slot), path, record.handoff.repos, before.handoff.branch)
            if before.handoff.branch is not None:
                after = Path(before.slot), before.handoff.branch
        branch = record.handoff.branch or (after[1] if after is not None else None)
        if branch is not None:
            slot.start_branches(workspace, path, record.handoff.repos, branch, after)
        for repo in worktree.firsts(record.handoff.repos).values():
            commit = worktree.git.head(_slot_checkout(path, workspace, repo))
            self.store.append_event(record.id, CheckoutStarted(repo, commit))

    def _worktree(self, record: JobRecord) -> Path:
        """The directory of the first repository in its worktree, after creating the missing worktrees."""
        def predecessor() -> tuple[str, str] | None:
            if record.handoff.after is None:
                return None
            other = self.store.load(record.handoff.after)
            return other.worktree_root or self.worktree_root, other.id
        root = self._root(record)
        if record.worktree_root is None:
            self.store.append_event(record.id, WorktreeOpened(root))
        return worktree.open_all(root, record.handoff.repos, record.id, predecessor,
                                 lambda repo, commit: self.store.append_event(record.id, CheckoutStarted(repo, commit)))

    def _root(self, record: JobRecord) -> str:
        return record.worktree_root or os.path.expanduser(self.worktree_root)

    def end(self, record: JobRecord, kind: SessionKind, summary: Sequence[str]) -> None:
        """Record the end of the latest session of ``kind``, an ``End.EVENT`` kind."""
        latest = record.latest(kind.name)
        self.store.append_event(record.id, SessionEnded(kind.name, latest.n, tuple(summary), self.clock()))

    def _stop_ended(self, record: JobRecord) -> None:
        """Stop each ended session of a kind that is not resumable and is still live.

        A kind this version does not know is left running: its own version decides."""
        names = [session.name for session in record.sessions
                 if session.ended and session.kind in self.kinds and not self.kinds[session.kind].resumable]
        if not names:
            return
        listed = self.claude.sessions()
        for name in dict.fromkeys(names):
            self._stop_session(name, listed.get(name))

    def stop(self, record: JobRecord, kinds: Iterable[str], listed: Mapping[str, Session]) -> list[Stopped]:
        """Stop the latest session of each kind named in ``kinds`` that ``record`` has, live or not.

        Records a stop for each that has none, even when the session was already down: a session
        listed stopped inside the launch grace is then lost, not launched."""
        stopped = []
        for kind in kinds:
            latest = record.latest(kind)
            if latest is None:
                continue
            was_live = self._stop_session(latest.name, listed.get(latest.name))
            if not latest.stop_recorded:
                self.store.append_event(record.id, SessionStopped(kind, latest.n, self.clock()))
            stopped.append(Stopped(latest.name, was_live=was_live))
        return stopped

    def remove_all(self, record: JobRecord, listed: Mapping[str, Session]) -> list[str]:
        """Stop and delete every listed session of ``record`` and return the deleted names.

        Records ``sessions-removed`` once no session of the job is listed."""
        names = list(record.session_names)
        present = {name: listed[name] for name in names if name in listed}
        for name, session in present.items():
            if not session.all_ids or "" in session.all_ids:
                raise ClaudeError(f"session {name} is listed without an id; claude rm needs one")
        for name, session in present.items():
            # `claude rm` documents only sessions that have exited.
            self._stop_session(name, session)
            for session_id in session.all_ids:
                self.claude.remove(session_id)
        if present:
            left = sorted(set(names) & set(self.claude.sessions()))
            if left:
                raise ClaudeError(f"job {record.id}: still listed after claude rm: {', '.join(left)}")
        if not record.sessions_removed:
            self.store.append_event(record.id, SessionsRemoved(self.clock()))
        return list(present)

    def _remove_session(self, name: str, session: Session) -> None:
        """Stop and delete every entry of ``session`` and wait until the listing drops ``name``."""
        if not session.all_ids or "" in session.all_ids:
            raise ClaudeError(f"session {name} is listed without an id; claude rm needs one")
        self._stop_session(name, session)
        deadline = self.monotonic() + STOP_TIMEOUT_SECONDS
        for session_id in session.all_ids:
            self.claude.remove(session_id)
        while name in self.claude.sessions():
            if self.monotonic() >= deadline:
                raise ClaudeError(f"session {name} still listed after claude rm")
            self.sleep(STOP_POLL_SECONDS)

    def _listed_uuid(self, name: str, stale: str | None) -> str | None:
        """The ``sessionId`` the listing reports for the session just started as ``name``, or None when it reports
        none in time; ``finish`` then reads the listing by name. ``stale`` is the ``sessionId`` listed under ``name``
        before the start, which belongs to an earlier session the job does not record."""
        deadline = self.monotonic() + STOP_TIMEOUT_SECONDS
        while True:
            try:
                listed = self.claude.sessions().get(name)
            except ClaudeError:
                # The session runs either way; an error here must not leave it unrecorded.
                return None
            if listed is not None and listed.uuid is not None and listed.uuid != stale:
                return listed.uuid
            if self.monotonic() >= deadline:
                return None
            self.sleep(STOP_POLL_SECONDS)

    def _stop_session(self, name: str, session: Session | None) -> bool:
        """Stop every live entry of ``session`` and wait until none is listed. False when none was live."""
        if not listed_live(session):
            return False
        if not session.ids or "" in session.ids:
            raise ClaudeError(f"session {name} is listed live without an id; claude stop needs one")
        deadline = self.monotonic() + STOP_TIMEOUT_SECONDS
        for session_id in session.ids:
            self.claude.stop(session_id)
        # `claude stop` may return before the listing drops the pid, and a
        # launch or close that follows at once would see the session alive.
        while listed_live(self.claude.sessions().get(name)):
            if self.monotonic() >= deadline:
                raise ClaudeError(f"session {name} still live after claude stop")
            self.sleep(STOP_POLL_SECONDS)
        return True
