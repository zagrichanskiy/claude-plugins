"""The review log of a pull request, or of a branch before its pull request exists.

The layout is ``<root>/reviews/<owner>/<repo>/<pr-<n> | branch-<percent-encoded branch>>/`` with ``log.jsonl``,
one JSON event per line and never rewritten, the round reports ``r<k>-<agent>.md`` and ``open-findings.md``.
The first event is ``init`` and carries :data:`FORMAT`. The limit, the rounds used and the pushed rounds are
derived from the events, never stored. Directories are 0700 and files 0600.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Mapping
from urllib.parse import quote

from .clock import Clock, format_local, local_now
from .errors import ReviewLogError, StoreError

FORMAT = 1
MAX_LIMIT = 3
_REVIEWS = "reviews"
_LOG = "log.jsonl"
_OPEN = "open-findings.md"
_DIR_MODE = 0o700
_FILE_MODE = 0o600
_REPO = re.compile(r"[A-Za-z0-9_][\w.-]*/[A-Za-z0-9_][\w.-]*")
_SHA = re.compile(r"[0-9a-f]{7,64}")
_AGENT = re.compile(r"[A-Za-z0-9][\w.-]*")


@dataclass(frozen=True)
class LogKey:
    """``repo`` is ``<owner>/<repo>``; exactly one of ``pr`` and ``branch`` is set."""
    repo: str
    pr: int | None = None
    branch: str | None = None

    def __post_init__(self) -> None:
        if not _REPO.fullmatch(self.repo):
            raise ReviewLogError(f"invalid repository {self.repo!r}; expected <owner>/<repo>")
        if (self.pr is None) == (self.branch is None):
            raise ReviewLogError("a review log key names a pull request or a branch, not both or neither")
        if self.pr is not None and self.pr < 1:
            raise ReviewLogError(f"invalid pull request number {self.pr}")
        if self.branch is not None and (not self.branch.strip() or "\n" in self.branch):
            raise ReviewLogError(f"invalid branch {self.branch!r}")

    @property
    def name(self) -> str:
        return f"pr-{self.pr}" if self.pr is not None else f"branch-{quote(self.branch or '', safe='')}"

    def __str__(self) -> str:
        return f"{self.repo} {self.name}"


@dataclass(frozen=True)
class Round:
    k: int
    job: str
    base: str
    through: str
    reports: tuple[str, ...]


@dataclass(frozen=True)
class Decision:
    id: str
    context: str
    decision: str
    supersedes: str | None


@dataclass
class LogState:
    base_limit: int
    grants: dict[str, int] = field(default_factory=dict)
    rounds: list[Round] = field(default_factory=list)
    pushed: int = 0
    decisions: list[Decision] = field(default_factory=list)
    #: The rounds used when ``open-findings.md`` was last recorded; ``None`` when it never was.
    open_findings_after: int | None = None
    closed: bool = False

    @property
    def limit(self) -> int:
        return self.base_limit + sum(self.grants.values())

    @property
    def rounds_used(self) -> int:
        return len(self.rounds)

    @property
    def spent(self) -> bool:
        return self.rounds_used >= self.limit

    @property
    def last_through(self) -> str | None:
        return self.rounds[-1].through if self.rounds else None

    @property
    def last_pushed_through(self) -> str | None:
        return self.rounds[self.pushed - 1].through if self.pushed else None


class ReviewLog:
    def __init__(self, root: Path, key: LogKey, clock: Clock = local_now):
        self.key = key
        self._clock = clock
        owner, repo = key.repo.split("/")
        self._levels = (Path(root), Path(root) / _REVIEWS, Path(root) / _REVIEWS / owner,
                        Path(root) / _REVIEWS / owner / repo)
        self.dir = self._levels[-1] / key.name

    @property
    def open_findings_path(self) -> Path:
        return self.dir / _OPEN

    def state(self) -> LogState | None:
        """The folded log, or ``None`` when it does not exist."""
        path = self.dir / _LOG
        try:
            with _errors(path), open(path, encoding="utf-8") as source:
                lines = source.read().splitlines()
        except StoreError as e:
            if isinstance(e.__cause__, FileNotFoundError):
                return None
            raise
        return _fold(path, [line for line in lines if line.strip()])

    def init(self, limit: int) -> LogState:
        """Create the log with ``min(limit, MAX_LIMIT)``. An existing log keeps its first limit."""
        if limit < 1:
            raise ReviewLogError(f"limit {limit} is below 1")
        with self._locked():
            if self.state() is None:
                self._append({"event": "init", "format": FORMAT, "limit": min(limit, MAX_LIMIT)})
            return self._open()

    def record_round(self, job: str, base: str, through: str, reports: Mapping[str, Path]) -> int:
        """Copy ``reports`` as ``r<k>-<agent>.md`` and append round ``k``. A repeat of the last round adds nothing."""
        _sha(base)
        _sha(through)
        for agent in reports:
            if not _AGENT.fullmatch(agent):
                raise ReviewLogError(f"invalid agent name {agent!r}")
        with self._locked():
            state = self._writable()
            last = state.rounds[-1] if state.rounds else None
            if last and (last.job, last.base, last.through) == (job, base, through):
                return last.k
            if state.spent:
                raise ReviewLogError(f"{self.key}: review budget spent: {state.rounds_used} of {state.limit} "
                                     "rounds used")
            k = state.rounds_used + 1
            for agent, source in reports.items():
                self._copy(source, self.dir / f"r{k}-{agent}.md")
            self._append({"event": "round", "k": k, "job": job, "base": base, "through": through,
                          "reports": sorted(reports)})
            return k

    def mark_pushed(self, through: str) -> None:
        """Mark the latest round through ``through`` and every earlier round pushed."""
        _sha(through)
        with self._locked():
            state = self._writable()
            index = _pushed_index(state, through)
            if index is None:
                raise ReviewLogError(f"{self.key}: no round through {through}")
            if index > state.pushed:
                self._append({"event": "pushed", "through": through})

    def decide(self, context: str, decision: str, supersedes: str | None = None) -> str:
        """Append a decision row and return its id ``D<n>``; an identical row returns the existing id."""
        for text in (context, decision):
            if not text.strip() or "\n" in text:
                raise ReviewLogError("a decision row's context and decision are each one non-empty line")
        with self._locked():
            state = self._writable()
            for row in state.decisions:
                if (row.context, row.decision, row.supersedes) == (context, decision, supersedes):
                    return row.id
            if supersedes is not None and supersedes not in {row.id for row in state.decisions}:
                raise ReviewLogError(f"{self.key}: no decision row {supersedes}")
            self._append({"event": "decision", "context": context, "decision": decision, "supersedes": supersedes})
            return f"D{len(state.decisions) + 1}"

    def grant(self, rounds: int, source: str) -> bool:
        """Raise the limit by ``rounds``. False when a grant with this ``source`` is already applied."""
        source = source.strip()
        if rounds < 1 or not source or "\n" in source:
            raise ReviewLogError("a grant adds at least 1 round and quotes its source on one line")
        with self._locked():
            if source in self._writable().grants:
                return False
            self._append({"event": "grant", "rounds": rounds, "source": source})
            return True

    def record_open_findings(self, source: Path) -> Path:
        with self._locked():
            state = self._writable()
            self._copy(source, self.open_findings_path)
            if state.open_findings_after != state.rounds_used:
                self._append({"event": "open-findings", "after": state.rounds_used})
            return self.open_findings_path

    def close(self) -> None:
        with self._locked():
            if not self._open().closed:
                self._append({"event": "closed"})

    def attach_pr(self, pr: int) -> "ReviewLog":
        """Move this branch log to the key of pull request ``pr``. A log already moved stays where it is."""
        if self.key.branch is None:
            raise ReviewLogError(f"{self.key}: only a branch log is attached to a pull request")
        target = ReviewLog(self._levels[0], LogKey(self.key.repo, pr=pr), self._clock)
        with self._locked():
            source_exists, target_exists = self.dir.exists(), target.dir.exists()
            if target_exists and not source_exists:
                return target
            if target_exists:
                raise ReviewLogError(f"{target.key}: a log exists already; {self.dir} was not moved")
            self._writable()
            with _errors(self.dir):
                os.rename(self.dir, target.dir)
            return target

    def _open(self) -> LogState:
        state = self.state()
        if state is None:
            raise ReviewLogError(f"{self.key}: no review log at {self.dir}; run init first")
        return state

    def _writable(self) -> LogState:
        state = self._open()
        if state.closed:
            raise ReviewLogError(f"{self.key}: the review log is closed")
        return state

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        """An exclusive ``flock`` on the repository directory, which every log of the repository shares."""
        for level in self._levels:
            with _errors(level):
                os.makedirs(level, _DIR_MODE, exist_ok=True)
        with _errors(self._levels[-1]):
            descriptor = os.open(self._levels[-1], os.O_RDONLY | os.O_DIRECTORY)
        try:
            with _errors(self._levels[-1]):
                fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)

    def _append(self, fields: dict) -> None:
        line = json.dumps({**fields, "at": format_local(self._clock())}, separators=(",", ":")) + "\n"
        path = self.dir / _LOG
        with _errors(path):
            os.makedirs(self.dir, _DIR_MODE, exist_ok=True)
            descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, _FILE_MODE)
            try:
                os.write(descriptor, line.encode("utf-8"))
            finally:
                os.close(descriptor)

    def _copy(self, source: Path, target: Path) -> None:
        with _errors(source), open(source, "rb") as reader:
            data = reader.read()
        with _errors(target):
            descriptor, temp = tempfile.mkstemp(prefix=f".{target.name}-", suffix=".tmp", dir=target.parent)
            try:
                with os.fdopen(descriptor, "wb") as sink:
                    sink.write(data)
                os.replace(temp, target)
            except BaseException:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(temp)
                raise


def _sha(text: str) -> None:
    if not _SHA.fullmatch(text):
        raise ReviewLogError(f"invalid commit {text!r}; expected a lowercase hexadecimal object name")


def _pushed_index(state: LogState, through: str) -> int | None:
    """The number of rounds up to and including the latest one through ``through``."""
    matches = [round_.k for round_ in state.rounds if round_.through == through]
    return matches[-1] if matches else None


def _fold(path: Path, lines: list[str]) -> LogState:
    """The state of the events in ``lines``. An event this format does not know is an error, never skipped:
    skipping one could undercount the rounds."""
    state: LogState | None = None
    for number, line in enumerate(lines, start=1):
        try:
            event = json.loads(line)
            kind = event["event"]
            if state is None:
                if kind != "init" or event["format"] != FORMAT:
                    raise ValueError(f"expected an init event of format {FORMAT}")
                state = LogState(base_limit=int(event["limit"]))
            elif kind == "round":
                state.rounds.append(Round(len(state.rounds) + 1, str(event["job"]), str(event["base"]),
                                          str(event["through"]), tuple(event["reports"])))
            elif kind == "pushed":
                state.pushed = max(state.pushed, _pushed_index(state, str(event["through"])) or 0)
            elif kind == "decision":
                state.decisions.append(Decision(f"D{len(state.decisions) + 1}", str(event["context"]),
                                                str(event["decision"]), event["supersedes"]))
            elif kind == "grant":
                state.grants.setdefault(str(event["source"]), int(event["rounds"]))
            elif kind == "open-findings":
                state.open_findings_after = int(event["after"])
            elif kind == "closed":
                state.closed = True
            else:
                raise ValueError(f"unknown event {kind!r}")
        except (ValueError, KeyError, TypeError) as e:
            raise StoreError(f"{path}:{number}: invalid review log event: {e}") from e
    if state is None:
        raise StoreError(f"{path}: holds no init event")
    return state


@contextlib.contextmanager
def _errors(path: Path) -> Iterator[None]:
    try:
        yield
    except OSError as e:
        raise StoreError(f"{path}: {e.strerror or e}") from e
    except UnicodeDecodeError as e:
        raise StoreError(f"{path}: not UTF-8: {e}") from e
