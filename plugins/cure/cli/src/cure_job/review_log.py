from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Mapping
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
_REPORT = re.compile(r"r[1-9][0-9]*-[A-Za-z0-9][\w.-]*\.md")


@dataclass(frozen=True)
class LogKey:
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
    open_findings_after: int | None = None
    closed: bool = False
    adopted: int = 0

    @property
    def limit(self) -> int:
        return self.base_limit + sum(self.grants.values())

    @property
    def rounds_used(self) -> int:
        return self.adopted + len(self.rounds)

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
        if self.key.pr is not None:
            raise ReviewLogError(f"{self.key}: init creates a branch log; adopt the log of an open pull request")
        return self._create("init", limit)

    def adopt(self, limit: int = MAX_LIMIT) -> LogState:
        if self.key.pr is None:
            raise ReviewLogError(f"{self.key}: adopt creates the log of a pull request; init a branch log")
        return self._create("adopt", limit)

    def _create(self, event: str, limit: int) -> LogState:
        if limit < 1:
            raise ReviewLogError(f"limit {limit} is below 1")
        with self._locked():
            if self.state() is None:
                self._append({"event": event, "format": FORMAT, "limit": min(limit, MAX_LIMIT)})
            return self._open()

    def record_round(self, job: str, base: str, through: str, reports: Mapping[str, Path]) -> int:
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

    def mark_pushed(self, commit: str, is_ancestor: Callable[[str, str], bool]) -> None:
        _sha(commit)
        with self._locked():
            state = self._writable()
            index = _pushed_index(state, commit)
            if index is None:
                last = state.last_through
                if last is None:
                    raise ReviewLogError(f"{self.key}: no round is logged")
                if not is_ancestor(last, commit):
                    raise ReviewLogError(f"{self.key}: {commit} is no round's commit and does not descend from "
                                         f"{last}, the commit of the last round")
                index = len(state.rounds)
            if index > state.pushed:
                self._append({"event": "pushed", "through": state.rounds[index - 1].through, "commit": commit})

    def decide(self, context: str, decision: str, supersedes: str | None = None) -> str:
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

    def attach_pr(self, pr: int) -> "ReviewLog | None":
        if self.key.branch is None:
            raise ReviewLogError(f"{self.key}: only a branch log is attached to a pull request")
        target = ReviewLog(self._levels[0], LogKey(self.key.repo, pr=pr), self._clock)
        with self._locked():
            source_exists, target_exists = self.dir.exists(), target.dir.exists()
            if not source_exists:
                return target if target_exists else None
            if target_exists:
                raise ReviewLogError(f"{target.key}: a log exists already; {self.dir} was not moved")
            self._writable()
            with _errors(self.dir):
                os.rename(self.dir, target.dir)
            return target

    def fork(self, parent: "ReviewLog") -> LogState:
        if self.key.branch is None or parent.key.repo != self.key.repo:
            raise ReviewLogError(f"{self.key}: a fork creates a branch log of the parent's repository")
        with self._locked():
            if parent.state() is None:
                raise ReviewLogError(f"{parent.key}: the parent has no review log and cannot be forked")
            parent._writable()
            with _errors(parent.dir / _LOG), open(parent.dir / _LOG, "rb") as reader:
                events = reader.read()
            if self.dir.exists():
                with _errors(self.dir / _LOG), open(self.dir / _LOG, "rb") as reader:
                    if reader.read() == events:
                        return self._open()
                raise ReviewLogError(f"{self.key}: a log exists already; {parent.key} was not forked")
            with _errors(self._levels[-1]):
                temp = Path(tempfile.mkdtemp(prefix=f".{self.key.name}-", dir=self._levels[-1]))
            try:
                for source in sorted(parent.dir.iterdir()):
                    if source.name in (_LOG, _OPEN) or _REPORT.fullmatch(source.name):
                        self._copy(source, temp / source.name)
                with _errors(self.dir):
                    os.rename(temp, self.dir)
            except BaseException:
                shutil.rmtree(temp, ignore_errors=True)
                raise
            return self._open()

    def _open(self) -> LogState:
        state = self.state()
        if state is None:
            raise ReviewLogError(f"{self.key}: no review log at {self.dir}; "
                                 f"run {'adopt' if self.key.pr is not None else 'init'} first")
        return state

    def _writable(self) -> LogState:
        state = self._open()
        if state.closed:
            raise ReviewLogError(f"{self.key}: the review log is closed")
        return state

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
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
    matches = [index for index, round_ in enumerate(state.rounds, start=1) if round_.through == through]
    return matches[-1] if matches else None


def _fold(path: Path, lines: list[str]) -> LogState:
    state: LogState | None = None
    for number, line in enumerate(lines, start=1):
        try:
            event = json.loads(line)
            kind = event["event"]
            if state is None:
                if kind not in ("init", "adopt") or event["format"] != FORMAT:
                    raise ValueError(f"expected an init or adopt event of format {FORMAT}")
                state = LogState(base_limit=int(event["limit"]))
                state.adopted = state.base_limit if kind == "adopt" else 0
            elif kind == "round":
                state.rounds.append(Round(state.rounds_used + 1, str(event["job"]), str(event["base"]),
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
        raise StoreError(f"{path}: holds no init or adopt event")
    return state


@contextlib.contextmanager
def _errors(path: Path) -> Iterator[None]:
    try:
        yield
    except OSError as e:
        raise StoreError(f"{path}: {e.strerror or e}") from e
    except UnicodeDecodeError as e:
        raise StoreError(f"{path}: not UTF-8: {e}") from e
