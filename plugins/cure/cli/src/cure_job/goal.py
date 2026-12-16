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
from pathlib import Path
from typing import Sequence

from .config import TIERS
from .handoff import Change, Handoff

#: <root>/cli/src/cure_job/goal.py: plugins/cure/ in a checkout, the version
#: directory in the plugin cache.
PLUGIN_ROOT = Path(__file__).resolve().parents[3]

#: The rules every goal file names in its read-first line, relative to the
#: plugin root. ``launch`` refuses while it is missing.
RULES = Path("skills", "goal", "rules.md")

# Starts at "/" or "~", so a leading "@" or quote stays in place.
_CACHED_ROOT = re.compile(r"[/~][^\s\"'`<>()\[\]]*?/plugins/cache/[^/\s]+/cure/([^/\s]+)/")

_RULES_HEADING = re.compile(r"^## Rules[ \t]*$", re.MULTILINE)
_OPEN_HEADING = re.compile(r"^## Open\b.*$", re.MULTILINE)
_OPEN_ITEM = re.compile(r"^[ \t]*\S", re.MULTILINE)
_NEXT_HEADING = re.compile(r"^#{1,2} ", re.MULTILINE)
_TIER_LINE = re.compile(r"^(?:[-*] )?Tier: (\w+)\b", re.MULTILINE)
_LAUNCH_LINE = re.compile(r"^[ \t]*(?:[-*] )?Brief review:[^;\n]*;[ \t]*(?:cure:)?(designer|architect)[ \t]*;(.*)$",
                          re.MULTILINE)

LAUNCH_AGENTS = ("designer", "architect")
#: The failed runs after which an agent of the launch check is spent: approval no longer waits for it.
LAUNCH_RUNS = 2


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


@dataclass(frozen=True)
class LaunchCheck:
    """The launch check lines of a goal file: the agents with a complete line, and the ``not completed`` lines of
    each agent, one per failed run."""
    complete: frozenset[str] = frozenset()
    failed: tuple[tuple[str, int], ...] = ()

    def failures(self, agent: str) -> int:
        return dict(self.failed).get(agent, 0)

    def rerun(self, agents: Sequence[str] = LAUNCH_AGENTS) -> tuple[str, ...]:
        """The agents to run once more: not complete, with fewer than :data:`LAUNCH_RUNS` failed runs."""
        return tuple(agent for agent in agents
                     if agent not in self.complete and 0 < self.failures(agent) < LAUNCH_RUNS)

    def spent(self, agents: Sequence[str] = LAUNCH_AGENTS) -> tuple[str, ...]:
        return tuple(agent for agent in agents
                     if agent not in self.complete and self.failures(agent) >= LAUNCH_RUNS)

    def missing(self, agents: Sequence[str] = LAUNCH_AGENTS) -> tuple[str, ...]:
        return tuple(agent for agent in agents if agent not in self.complete and not self.failures(agent))

    def pending(self, agents: Sequence[str]) -> tuple[str, ...]:
        """The agents of ``agents`` with no complete line and fewer than :data:`LAUNCH_RUNS` failed runs."""
        return tuple(agent for agent in agents if agent not in self.complete and self.failures(agent) < LAUNCH_RUNS)


def launch_agents(handoff: Handoff) -> tuple[str, ...]:
    """The agents of the launch check of a job of ``handoff``: none for a wiring change."""
    return () if handoff.change is Change.WIRING else LAUNCH_AGENTS


def launch_check(text: str) -> LaunchCheck:
    complete, failed = set(), Counter()
    for match in _LAUNCH_LINE.finditer(text):
        agent = match.group(1)
        if "not completed" in match.group(2):
            failed[agent] += 1
        else:
            complete.add(agent)
    return LaunchCheck(frozenset(complete), tuple((agent, failed[agent]) for agent in LAUNCH_AGENTS if failed[agent]))


def writer_version(text: str) -> str | None:
    """The newest cure version among the cached plugin roots ``text`` names, or ``None`` when it names no root of a
    version that reads as dotted numbers."""
    found = [match.group(1) for match in _CACHED_ROOT.finditer(text) if version_key(match.group(1)) is not None]
    return max(found, key=version_key, default=None)


def version_key(version: str | None) -> tuple[int, ...] | None:
    """``version`` as a tuple of its dotted numbers, or ``None`` when it does not read as one."""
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
