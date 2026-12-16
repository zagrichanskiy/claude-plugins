"""The goal file: its digest, its tier, its open items, and the plugin paths in it.

An approval names the sha256 of the goal file's bytes, so any edit of the file
revokes it. A goal file names files of the cure plugin by the path of the version that
wrote it, ``.../plugins/cache/<marketplace>/cure/<version>/``. A plugin update
can remove that directory, so ``launch`` points each such path at the plugin
this CLI belongs to.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple, Sequence

from .config import TIERS
from .handoff import LAUNCH_LINE, Change, Handoff

#: <root>/cli/src/cure_job/goal.py: plugins/cure/ in a checkout, the version
#: directory in the plugin cache.
PLUGIN_ROOT = Path(__file__).resolve().parents[3]

#: The rules every goal file names in its read-first line, relative to the
#: plugin root. ``launch`` refuses while it is missing.
RULES = Path("skills", "goal", "rules.md")

# Starts at "/" or "~", so a leading "@" or quote stays in place.
_CACHED_ROOT = re.compile(r"[/~][^\s\"'`<>()\[\]]*?/plugins/cache/[^/\s]+/cure/([^/\s]+)/")
_RULES_LINE = re.compile(r"^[ \t]*Before work item 1, read [`@\"']*(" + _CACHED_ROOT.pattern
                         + r")skills/goal/rules\.md", re.MULTILINE)

_RULES_HEADING = re.compile(r"^## Rules[ \t]*$", re.MULTILINE)
_OPEN_HEADING = re.compile(r"^## Open\b.*$", re.MULTILINE)
_OPEN_ITEM = re.compile(r"^[ \t]*\S", re.MULTILINE)
_NEXT_HEADING = re.compile(r"^#{1,2} ", re.MULTILINE)
_TIER_LINE = re.compile(r"^(?:[-*] )?Tier: (\w+)\b", re.MULTILINE)
_SETTLED_START = re.compile(r"^(?:Settled:|##[ \t]+Settled\b.*)[ \t]*$", re.MULTILINE)
_SETTLED_END = re.compile(r"^(?:#{1,2}[ \t]|(?:Decisions|Proposals|Settled):[ \t]*$)", re.MULTILINE)

LAUNCH_AGENTS = ("designer", "architect")
#: The runs after which an agent of the launch check is spent: approval no longer waits for it.
LAUNCH_RUNS = 2
LAUNCH_LEASE = timedelta(minutes=15)


def tier(text: str) -> str | None:
    """The tier the first ``Tier:`` line of the Rules section names, or None when no line names one of :data:`TIERS`."""
    heading = _RULES_HEADING.search(text)
    if heading is None:
        return None
    following = _NEXT_HEADING.search(text, heading.end())
    match = _TIER_LINE.search(text, heading.end(), following.start() if following else len(text))
    if match is None or match.group(1) not in TIERS:
        return None
    return match.group(1)


def open_items(text: str) -> int:
    """The number of non-blank lines under every ``## Open`` heading, each up to the next ``#`` or ``##`` heading."""
    count = 0
    for heading in _OPEN_HEADING.finditer(text):
        following = _NEXT_HEADING.search(text, heading.end())
        count += len(_OPEN_ITEM.findall(text, heading.end(), following.start() if following else len(text)))
    return count


class Start(NamedTuple):
    agent: str
    at: datetime
    failures_at_start: int = 0
    lost: bool = False


@dataclass(frozen=True)
class LaunchCheck:
    complete: frozenset[str] = frozenset()
    failed: tuple[tuple[str, int], ...] = ()
    started: tuple[Start, ...] = ()

    def failures(self, agent: str) -> int:
        return dict(self.failed).get(agent, 0)

    def starts(self, agent: str) -> tuple[Start, ...]:
        return tuple(start for start in self.started if start.agent == agent)

    def runs(self, agent: str) -> int:
        starts = self.starts(agent)
        return starts[0].failures_at_start + len(starts) if starts else self.failures(agent)

    def running(self, agents: Sequence[str], now: datetime) -> tuple[str, ...]:
        return tuple(agent for agent in agents if agent not in self.complete and self._live(agent, now))

    def _live(self, agent: str, now: datetime) -> bool:
        starts = self.starts(agent)
        return (bool(starts) and not starts[-1].lost and self.failures(agent) <= starts[-1].failures_at_start
                and now - starts[-1].at < LAUNCH_LEASE)

    def pending(self, agents: Sequence[str], now: datetime) -> tuple[str, ...]:
        running = self.running(agents, now)
        return tuple(agent for agent in agents if agent not in self.complete and agent not in running
                     and self.runs(agent) < LAUNCH_RUNS)

    def spent(self, agents: Sequence[str], now: datetime) -> tuple[str, ...]:
        running = self.running(agents, now)
        return tuple(agent for agent in agents if agent not in self.complete and agent not in running
                     and self.runs(agent) >= LAUNCH_RUNS)

    def unwritten(self, agents: Sequence[str], now: datetime) -> tuple[str, ...]:
        running = self.running(agents, now)
        return tuple(agent for agent in agents if agent not in self.complete and agent not in running
                     and self.failures(agent) < self.runs(agent))

    def missing(self, agents: Sequence[str]) -> tuple[str, ...]:
        return tuple(agent for agent in agents if agent not in self.complete and not self.runs(agent))

    def rerun(self, agents: Sequence[str], now: datetime) -> tuple[str, ...]:
        return tuple(agent for agent in self.pending(agents, now) if self.runs(agent))


def launch_agents(handoff: Handoff) -> tuple[str, ...]:
    return () if handoff.change is Change.WIRING else LAUNCH_AGENTS


def launch_check(text: str) -> LaunchCheck:
    complete, failed = set(), Counter()
    for start in _SETTLED_START.finditer(text):
        following = _SETTLED_END.search(text, start.end())
        for match in LAUNCH_LINE.finditer(text, start.end(), following.start() if following else len(text)):
            agent = match.group(1)
            if "not completed" in match.group(2):
                failed[agent] += 1
            else:
                complete.add(agent)
    return LaunchCheck(frozenset(complete), tuple((agent, failed[agent]) for agent in LAUNCH_AGENTS if failed[agent]))


def writer_version(text: str) -> str | None:
    match = _RULES_LINE.search(text)
    return match.group(2) if match and version_key(match.group(2)) is not None else None


def newer_writer(text: str, own_version: str | None) -> str | None:
    own, writer = version_key(own_version), writer_version(text)
    return writer if own is not None and writer is not None and version_key(writer) > own else None


def version_key(version: str | None) -> tuple[int, ...] | None:
    parts = (version or "").split(".")
    return tuple(int(part) for part in parts) if all(part.isascii() and part.isdigit() for part in parts) else None


def retarget(text: str, plugin_root: Path) -> str:
    """``text`` with each cached cure plugin root replaced by ``plugin_root``."""
    replacement = str(plugin_root).rstrip("/") + "/"
    return _CACHED_ROOT.sub(lambda match: replacement, text)


def missing_paths(text: str, plugin_root: Path) -> list[str]:
    """The paths under ``plugin_root`` that ``text`` names and that do not exist."""
    root = str(plugin_root).rstrip("/") + "/"
    named = re.findall(re.escape(root) + r"[^\s\"'`<>()\[\]]+", text)
    return sorted({path.rstrip(".,;:*") for path in named if not Path(path.rstrip(".,;:*")).exists()})


def digest(data: bytes) -> str:
    """The digest an ``approved`` event names for a goal file of ``data``."""
    return "sha256:" + hashlib.sha256(data).hexdigest()
