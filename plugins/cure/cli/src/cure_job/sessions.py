"""The sessions of one job, folded from its events."""
from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Mapping, Sequence

from .claude import Session, SessionStatus
from .events import WORK, Event, SessionEnded, SessionStarted, SessionStopped


class Liveness(enum.Enum):
    STARTING = "starting"
    BUSY = "busy"
    WAITING = "waiting"
    #: Idle within the launch grace.
    IDLE = "idle"
    STALLED = "stalled"
    GONE = "gone"
    ENDED = "ended"

    @property
    def is_live(self) -> bool:
        return self not in (Liveness.GONE, Liveness.ENDED)


@dataclass(frozen=True)
class JobSession:
    kind: str
    n: int
    name: str
    #: The work run current at the start; ``n`` for a work session.
    run: int
    started_at: datetime
    inputs: tuple[str, ...]
    ended: bool
    summary: tuple[str, ...]
    #: ``cure-job stop`` ran for this session. The launch grace no longer applies to it.
    stop_recorded: bool
    #: The recorded ``sessionId``; ``None`` for a session an earlier version started.
    uuid: str | None = None


def fold(events: Sequence[Event], has_result: bool) -> tuple[JobSession, ...]:
    """Every session the events start, in start order.

    A work session ends when a later work session starts, or when it is the latest and ``result.md``
    exists (``has_result``). A session of any other kind ends with its ``session-ended`` event."""
    starts = [event for event in events if isinstance(event, SessionStarted)]
    stops = {(event.kind, event.n) for event in events if isinstance(event, SessionStopped)}
    ends = {(event.kind, event.n): event for event in events if isinstance(event, SessionEnded)}
    last_work = max((index for index, start in enumerate(starts) if start.kind == WORK), default=None)
    sessions = []
    for index, start in enumerate(starts):
        end = ends.get((start.kind, start.n))
        ended = (index != last_work or has_result) if start.kind == WORK else end is not None
        sessions.append(JobSession(kind=start.kind, n=start.n, name=start.session, run=start.run,
                                   started_at=start.at, inputs=start.inputs, ended=ended,
                                   summary=end.summary if end is not None else (),
                                   stop_recorded=(start.kind, start.n) in stops, uuid=start.uuid))
    return tuple(sessions)


def listed_live(listed: Session | None) -> bool:
    """The listing has a live entry for the session."""
    return listed is not None and listed.status is not SessionStatus.STOPPED


#: Claude Code names a session's messaging socket ``<pid>.sock`` after the pid of the session.
_PID_SOCKET = re.compile(r"uds:.*/(\d+)\.sock")


def origin_pid(origin: str | None) -> int | None:
    """The pid that names the socket of ``origin``, or ``None`` for an address of another form."""
    match = _PID_SOCKET.fullmatch(origin) if origin is not None else None
    return int(match.group(1)) if match is not None else None


def origin_reachable(origin: str | None, sessions: Mapping[str, Session]) -> bool:
    """A live listed session has the pid that names the socket of ``origin``."""
    pid = origin_pid(origin)
    return pid is not None and any(listed_live(session) and pid in session.pids for session in sessions.values())


def liveness(session: JobSession, listed: Session | None, now: datetime, grace: timedelta) -> Liveness:
    """The liveness of ``session``, listed as ``listed`` at ``now``. ``grace`` follows its start."""
    if session.ended:
        return Liveness.ENDED
    status = listed.status if listed is not None else None
    within_grace = now - session.started_at <= grace
    if status is SessionStatus.BUSY:
        return Liveness.BUSY
    # A session that waits for a permission or an answer needs the user now, so no grace applies.
    if status is SessionStatus.WAITING:
        return Liveness.WAITING
    if status is SessionStatus.IDLE:
        return Liveness.IDLE if within_grace else Liveness.STALLED
    # A session can be listed without a pid while it starts or resumes. After `cure-job stop`, a
    # session listed stopped is down for good and gets no grace. An unlisted session keeps the grace.
    starting = status is None or (status is SessionStatus.STOPPED and not session.stop_recorded)
    return Liveness.STARTING if starting and within_grace else Liveness.GONE
