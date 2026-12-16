"""The events of ``dispatch.jsonl``, one compact JSON object per line."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Union

from .clock import format_local, parse_local


#: The kind of the session a ``launch`` or ``resume`` starts.
WORK = "work"

#: The ``next`` actions the dispatcher sends to a reachable origin and records with ``cure-job requested``.
ASK_APPROVAL = "ask-approval"
REQUESTABLE = (ASK_APPROVAL, "ask-input", "ask-timeout")


@dataclass(frozen=True)
class SessionStarted:
    """A session of kind ``kind`` started as its ``n``-th. ``run`` is the work run current at the start."""
    kind: str
    n: int
    session: str
    at: datetime
    run: int
    #: The input copies in the job directory.
    inputs: tuple[str, ...] = ()
    #: The expanded ``worktree.root``, on the first start that records it; later starts reuse it.
    worktree_root: str | None = None
    #: The ``sessionId`` of the session, which names its transcript. ``None`` on a start of an earlier version.
    uuid: str | None = None

    def __post_init__(self) -> None:
        # A work start is stored as a ``launched`` line, which holds neither a separate n nor inputs.
        if self.kind == WORK and (self.n != self.run or self.inputs):
            raise ValueError(f"a work session needs n == run and no inputs: n {self.n}, run {self.run}, "
                             f"inputs {list(self.inputs)}")


@dataclass(frozen=True)
class Claim:
    resource: str
    #: The run that claimed. ``None`` marks a claim written before run-scoped claims.
    run: int | None = None


@dataclass(frozen=True)
class Release:
    """``cure-job release`` ended the job's short hold on ``resource``."""
    resource: str


#: The values of ``Approved.by``: the user answered, or the dispatcher's auto-approve rule applied.
APPROVERS = ("user", "auto")


@dataclass(frozen=True)
class Approved:
    """``cure-job approve`` approved the goal whose bytes have the digest ``goal``."""
    goal: str
    by: str
    at: datetime


@dataclass(frozen=True)
class Closed:
    reason: str


@dataclass(frozen=True)
class Origin:
    """The session a job reports back to. The latest one wins."""
    address: str
    at: datetime


@dataclass(frozen=True)
class Reported:
    """The origin session was told of the result of run ``run``."""
    run: int
    at: datetime


@dataclass(frozen=True)
class Asked:
    """``cure-job ask``: the session of run ``run`` asked the origin session ``question``."""
    run: int
    question: tuple[str, ...]
    at: datetime


@dataclass(frozen=True)
class Answered:
    """``cure-job answered``: the session of run ``run`` got ``answer`` to its latest question."""
    run: int
    answer: tuple[str, ...]
    at: datetime


@dataclass(frozen=True)
class Requested:
    """``cure-job requested``: the dispatcher sent ``action`` of run ``run`` to the origin session. ``goal`` is the
    digest of the goal an ``ask-approval`` asked for, else ``None``."""
    run: int
    action: str
    at: datetime
    goal: str | None = None


@dataclass(frozen=True)
class CheckStarted:
    agents: tuple[str, ...]
    at: datetime
    failures: tuple[int, ...]

    def __post_init__(self) -> None:
        if len(self.failures) != len(self.agents):
            raise ValueError(f"{len(self.agents)} agents and {len(self.failures)} failure counts")
        if any(count < 0 for count in self.failures):
            raise ValueError(f"failures {list(self.failures)} holds a negative count")


@dataclass(frozen=True)
class ChecksLost:
    at: datetime


@dataclass(frozen=True)
class SessionStopped:
    """``cure-job stop`` ran for session ``n`` of kind ``kind``. The launch grace no longer applies to it."""
    kind: str
    n: int
    at: datetime


@dataclass(frozen=True)
class SessionEnded:
    """Session ``n`` of kind ``kind`` reported its end with ``summary``. A work session ends with ``result.md``."""
    kind: str
    n: int
    summary: tuple[str, ...]
    at: datetime

    def __post_init__(self) -> None:
        if self.kind == WORK:
            raise ValueError("a work session ends with result.md, not an event")


@dataclass(frozen=True)
class SessionsRemoved:
    """``cure-job remove-sessions`` left no session of the job listed."""
    at: datetime


@dataclass(frozen=True)
class WorktreeOpened:
    """The job's worktrees are under ``root``, the expanded ``worktree.root``. Written before the first start that
    opens them, so a start that fails leaves them found under the same root."""
    root: str


@dataclass(frozen=True)
class CheckoutStarted:
    """The first launch started the worktree or slot checkout of the handoff repository ``repo`` at ``commit``."""
    repo: str
    commit: str


Event = Union[SessionStarted, Claim, Release, Approved, Closed, Origin, Reported, Asked, Answered, Requested,
              SessionStopped, SessionEnded, SessionsRemoved, WorktreeOpened, CheckoutStarted, CheckStarted,
              ChecksLost]

_LAUNCHED = "launched"
_CLAIM = "claim"
_RELEASE = "release"
_APPROVED = "approved"
_CLOSED = "closed"
_ORIGIN = "origin"
_REPORTED = "reported"
_ASKED = "asked"
_ANSWERED = "answered"
_REQUESTED = "requested"
_CHECK_STARTED = "check-started"
_CHECKS_LOST = "checks-lost"
_STOPPED = "stopped"
_SESSIONS_REMOVED = "sessions-removed"
_WORKTREE_OPENED = "worktree-opened"
_CHECKOUT_STARTED = "checkout-started"
#: The tags of a session of a kind other than work. A work session keeps ``launched`` and ``stopped``,
#: which an older version reads.
_SESSION_STARTED = "session-started"
_SESSION_STOPPED = "session-stopped"
_SESSION_ENDED = "session-ended"


def encode(event: Event) -> str:
    if isinstance(event, SessionStarted) and event.kind == WORK:
        fields = {"event": _LAUNCHED, "run": event.run, "session": event.session, "at": format_local(event.at)}
    elif isinstance(event, SessionStarted):
        fields = {"event": _SESSION_STARTED, "kind": event.kind, "n": event.n, "session": event.session,
                  "run": event.run, "inputs": list(event.inputs), "at": format_local(event.at)}
    elif isinstance(event, SessionStopped) and event.kind == WORK:
        fields = {"event": _STOPPED, "run": event.n, "at": format_local(event.at)}
    elif isinstance(event, SessionStopped):
        fields = {"event": _SESSION_STOPPED, "kind": event.kind, "n": event.n, "at": format_local(event.at)}
    elif isinstance(event, SessionEnded):
        fields = {"event": _SESSION_ENDED, "kind": event.kind, "n": event.n, "summary": list(event.summary),
                  "at": format_local(event.at)}
    elif isinstance(event, Claim):
        fields = {"event": _CLAIM, "resource": event.resource}
        if event.run is not None:
            fields["run"] = event.run
    elif isinstance(event, Release):
        fields = {"event": _RELEASE, "resource": event.resource}
    elif isinstance(event, Approved):
        fields = {"event": _APPROVED, "goal": event.goal, "by": event.by, "at": format_local(event.at)}
    elif isinstance(event, Origin):
        fields = {"event": _ORIGIN, "address": event.address, "at": format_local(event.at)}
    elif isinstance(event, Reported):
        fields = {"event": _REPORTED, "run": event.run, "at": format_local(event.at)}
    elif isinstance(event, Asked):
        fields = {"event": _ASKED, "run": event.run, "question": list(event.question), "at": format_local(event.at)}
    elif isinstance(event, Answered):
        fields = {"event": _ANSWERED, "run": event.run, "answer": list(event.answer), "at": format_local(event.at)}
    elif isinstance(event, Requested):
        fields = {"event": _REQUESTED, "run": event.run, "action": event.action, "at": format_local(event.at)}
        if event.goal is not None:
            fields["goal"] = event.goal
    elif isinstance(event, CheckStarted):
        fields = {"event": _CHECK_STARTED, "agents": list(event.agents), "failures": list(event.failures),
                  "at": format_local(event.at)}
    elif isinstance(event, ChecksLost):
        fields = {"event": _CHECKS_LOST, "at": format_local(event.at)}
    elif isinstance(event, SessionsRemoved):
        fields = {"event": _SESSIONS_REMOVED, "at": format_local(event.at)}
    elif isinstance(event, WorktreeOpened):
        fields = {"event": _WORKTREE_OPENED, "root": event.root}
    elif isinstance(event, CheckoutStarted):
        fields = {"event": _CHECKOUT_STARTED, "repo": event.repo, "commit": event.commit}
    else:
        fields = {"event": _CLOSED, "reason": event.reason}
    if isinstance(event, SessionStarted) and event.worktree_root is not None:
        fields["worktree-root"] = event.worktree_root
    if isinstance(event, SessionStarted) and event.uuid is not None:
        fields["uuid"] = event.uuid
    return json.dumps(fields, separators=(",", ":"))


def decode(line: str) -> Event | None:
    """The event on ``line``, or ``None`` for an event type this version does not know."""
    fields = json.loads(line)
    if not isinstance(fields, dict):
        raise ValueError("not a JSON object")
    kind = fields.get("event")
    if kind == _LAUNCHED:
        run = _int(fields, "run")
        return SessionStarted(WORK, run, _text(fields, "session"), parse_local(_text(fields, "at")), run,
                              worktree_root=_worktree_root(fields), uuid=_uuid(fields))
    if kind == _REPORTED:
        return Reported(_int(fields, "run"), parse_local(_text(fields, "at")))
    if kind == _ASKED:
        return Asked(_int(fields, "run"), _texts(fields, "question"), parse_local(_text(fields, "at")))
    if kind == _ANSWERED:
        return Answered(_int(fields, "run"), _texts(fields, "answer"), parse_local(_text(fields, "at")))
    if kind == _REQUESTED:
        return Requested(_int(fields, "run"), _text(fields, "action"), parse_local(_text(fields, "at")),
                         _text(fields, "goal") if "goal" in fields else None)
    if kind == _CHECK_STARTED:
        return CheckStarted(_texts(fields, "agents"), parse_local(_text(fields, "at")), _ints(fields, "failures"))
    if kind == _CHECKS_LOST:
        return ChecksLost(parse_local(_text(fields, "at")))
    if kind == _STOPPED:
        return SessionStopped(WORK, _int(fields, "run"), parse_local(_text(fields, "at")))
    if kind == _SESSIONS_REMOVED:
        return SessionsRemoved(parse_local(_text(fields, "at")))
    if kind == _WORKTREE_OPENED:
        return WorktreeOpened(_text(fields, "root"))
    if kind == _CHECKOUT_STARTED:
        return CheckoutStarted(_text(fields, "repo"), _text(fields, "commit"))
    if kind == _CLAIM:
        return Claim(_text(fields, "resource"), None if "run" not in fields else _int(fields, "run"))
    if kind == _RELEASE:
        return Release(_text(fields, "resource"))
    if kind == _APPROVED:
        return Approved(_text(fields, "goal"), _text(fields, "by"), parse_local(_text(fields, "at")))
    if kind == _CLOSED:
        return Closed(_text(fields, "reason"))
    if kind == _ORIGIN:
        return Origin(_text(fields, "address"), parse_local(_text(fields, "at")))
    if kind == _SESSION_STARTED:
        return SessionStarted(_session_kind(fields), _int(fields, "n"), _text(fields, "session"),
                              parse_local(_text(fields, "at")), _int(fields, "run"), _texts(fields, "inputs"),
                              _worktree_root(fields), _uuid(fields))
    if kind == _SESSION_STOPPED:
        return SessionStopped(_session_kind(fields), _int(fields, "n"), parse_local(_text(fields, "at")))
    if kind == _SESSION_ENDED:
        return SessionEnded(_session_kind(fields), _int(fields, "n"), _texts(fields, "summary"),
                            parse_local(_text(fields, "at")))
    return None


def _int(fields: dict, key: str) -> int:
    value = fields.get(key)
    # bool is an int subclass, and `true` is not a number.
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{key} is missing or not an integer")
    return value


def _ints(fields: dict, key: str) -> tuple[int, ...]:
    values = fields.get(key)
    if not isinstance(values, list):
        raise ValueError(f"{key} is missing or not a list of integers")
    return tuple(_int({key: value}, key) for value in values)


def _session_kind(fields: dict) -> str:
    kind = _text(fields, "kind")
    if kind == WORK:
        raise ValueError(f"a work session is never stored as {fields['event']}")
    return kind


def _texts(fields: dict, key: str) -> tuple[str, ...]:
    values = fields.get(key)
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise ValueError(f"{key} is missing or not a list of strings")
    return tuple(values)


def _worktree_root(fields: dict) -> str | None:
    return _text(fields, "worktree-root") if "worktree-root" in fields else None


def _uuid(fields: dict) -> str | None:
    return _text(fields, "uuid") if "uuid" in fields else None


def _text(fields: dict, key: str) -> str:
    value = fields.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key} is missing or not a string")
    return value
