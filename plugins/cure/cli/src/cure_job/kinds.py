"""The kinds of session a job runs, as data.

A kind declares the job states it may start in, its own start and end refusals, the job files it
writes, its permission rules and how it prepares a start. The START and END rules of
:mod:`cure_job.rules` run the refusals of the kind, then the generic ones.
:class:`~cure_job.runner.SessionRunner` starts a session of any kind by one protocol.
"""
from __future__ import annotations

import enum
import itertools
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Sequence

from . import events
from .errors import JobStateError, PluginError
from .goal import RULES, missing_paths, newer_writer, retarget, tier
from .job import JobRecord
from .rules import (Artifact, Guard, after_satisfied, approved_first, finish_launched, finish_no_result, finish_open,
                    goal_exists, kept_session_not_live, no_invalid_job, state_in_start_states)
from .state import State
from .store import JobStore

CURE_JOB = Path("bin", "cure-job")
#: The variable a session reads its job id from.
JOB_ID_VARIABLE = "CURE_JOB_ID"

#: The agent a work session of a Light or Full goal runs as. A Solo goal, or a goal without a
#: recognised tier, runs in a plain session.
ORCHESTRATOR = "cure:orchestrator"
ORCHESTRATED_TIERS = ("Light", "Full")


class End(enum.Enum):
    """How a session of the kind ends: a ``session-ended`` event, or ``result.md``."""
    EVENT = "event"
    RESULT = "result"


class Recovery(enum.Enum):
    """What ``next`` proposes for a stalled or gone session of the kind."""
    ASK = "ask"
    RESTART = "restart"


@dataclass(frozen=True)
class StartContext:
    record: JobRecord
    store: JobStore
    plugin_root: Path
    #: The operation word in the refusal texts: ``launch``, ``resume``, ``start``.
    operation: str
    n: int
    session: str
    inputs: Mapping[str, Path]
    version: str | None = None


@dataclass(frozen=True)
class JobDirectories:
    """The directories a job addresses with ``git -C``: the one its session starts in, its own checkout of each
    repository, and the handoff's repositories, which it only reads."""
    session: str
    checkouts: tuple[str, ...]
    repos: tuple[str, ...]

    @property
    def work(self) -> tuple[str, ...]:
        """Each spelling of the session directory and the checkouts."""
        return _spellings((self.session, *self.checkouts))

    @property
    def read(self) -> tuple[str, ...]:
        """Each spelling of the handoff's repositories that is not in :attr:`work`."""
        return tuple(path for path in _spellings(self.repos) if path not in self.work)


def _spellings(paths: Sequence[str]) -> tuple[str, ...]:
    """Each path as given and resolved, without repeats."""
    return tuple(dict.fromkeys(spelling for path in paths for spelling in (path, os.path.realpath(path))))


@dataclass(frozen=True, kw_only=True)
class SessionKind:
    name: str
    #: Runs after :attr:`prepare`.
    agent: Callable[[StartContext], str | None]
    #: Permission rules; ``{cure_job}``, ``{job_id}`` and ``{job_dir}`` are filled in.
    allow: tuple[str, ...]
    deny: tuple[str, ...] = ()
    default_args: tuple[str, ...] = ()
    start_states: frozenset[State]
    #: Run in order before the generic start guards; the first refusal wins.
    start_guards: tuple[Guard, ...]
    #: Run in order before the generic end guards; the first refusal wins.
    end_guards: tuple[Guard, ...]
    writes: frozenset[Artifact]
    end: End
    #: The number of summary lines the end of a session reports.
    summary_lines: int = 0
    recovery: Recovery
    #: False: the next start of the job stops an ended session of this kind that is still live.
    resumable: bool
    #: The stem of the input copy ``<input>-<n>.md``.
    input: str | None = None
    session_name: Callable[[str, int], str]
    #: Raises the refusals that read files, makes idempotent edits and returns the prompt.
    prepare: Callable[[StartContext], str]

    def __post_init__(self) -> None:
        # The event fold and codec decide the end rule by the name work, the runner by End.RESULT.
        if (self.end is End.RESULT) != (self.name == events.WORK):
            raise ValueError(f"kind {self.name}: end {self.end.value}; only work ends with result.md")


_GIT_READ = ("status", "diff", "log", "show", "rev-parse", "merge-base", "range-diff")
_GIT = ("fetch", "checkout", "switch", "branch", "add", "rm", "commit", "rebase", "cherry-pick", "restore",
        "reset --keep", "clean -f --", *_GIT_READ)
#: The commands of a job's work that name no directory; each is allowed alone and with arguments.
JOB_COMMANDS = (*(f"git {command}" for command in _GIT),
                *(f"gh pr {command}" for command in ("create", "edit", "view", "list", "ready", "comment")),
                "gh api", "gh repo view", "gh search prs",
                *(f"repo {command}" for command in ("start", "sync", "info", "forall")),
                "bitbake", "bitbake-layers", "kas build", "kas checkout", "source oe-init-build-env",
                ". oe-init-build-env")
_PUSH_DENIED = ("git push", "git -C * push")
#: Push options that force-update, delete or mirror remote branches, or pass options to remote hooks, as the
#: word prefixes git accepts for them.
_PUSH_DENIED_LONG = ("--force", "--m", "--al", "--b", "--de", "--pru", "--pu")
#: Short options to deny, each alone or grouped after up to two of the harmless ``-v``, ``-q`` and ``-u``.
_PUSH_DENIED_SHORT = ("f", "d", "o")
_SHORT_COMPANIONS = ("", "v", "q", "u", "vv", "vq", "vu", "qv", "qq", "qu", "uv", "uq", "uu")
#: The long options of each command that discard work or reset a branch, as the word prefixes git accepts for them.
_DISCARDING = {"reset": ("--h", "--me"), "switch": ("--di", "--f"), "checkout": ("--f",)}
#: The short options of each command that discard work or reset a branch, each alone or grouped after one or two
#: distinct letters of :data:`_DISCARDING_COMPANIONS`.
_DISCARDING_SHORT = {"switch": ("f", "C"), "checkout": ("f", "B")}
#: The flag-only short options of each command that git lets precede a letter of :data:`_DISCARDING_SHORT`.
_DISCARDING_COMPANIONS = {"switch": "qmd", "checkout": "qmlpd"}
#: The characters a branch name in a rule may hold; ``*`` or ``)`` would widen or break the rule.
_RULE_BRANCH = re.compile(r"[\w./-]+")
#: The paths a rule may hold: absolute, and spelled the same with and without shell quoting.
_RULE_DIRECTORY = re.compile(r"/[\w@%+=:,./-]*")
#: The usual default branch names; the handoff's base is added to them.
_DEFAULT_BRANCHES = ("main", "master")


def _companion_groups(letters: str) -> tuple[str, ...]:
    """No letter, each of ``letters``, and each ordered pair of distinct ones."""
    return ("", *letters, *("".join(pair) for pair in itertools.permutations(letters, 2)))


def job_rules(branch: str | None, extra: Sequence[str] = (), base: str | None = None,
              defaults: Sequence[str] = (), work: Sequence[str] = (),
              read: Sequence[str] = ()) -> tuple[list[str], list[str]]:
    """The allow and deny rules of a job's work on ``branch`` from ``base``, with ``extra`` appended to the allow
    rules.

    Allowed: :data:`JOB_COMMANDS`, and a push of ``branch`` (as ``branch``, ``branch:branch`` or
    ``HEAD:branch``, options before or after it), or of any ref when the job names no branch; the ``git`` ones
    also as ``git -C <directory>`` for each directory of ``work``; the commands of :data:`_GIT_READ` and exactly
    ``branch --show-current`` as ``git -C <directory>`` for each directory of ``read``; exactly
    ``merge --no-edit origin/<name>``, also as ``git -C <directory>`` for each directory of ``work``, for ``base``
    and each name of :data:`_DEFAULT_BRANCHES` and ``defaults``. A directory that :data:`_RULE_DIRECTORY` does not
    match, or a name that :data:`_RULE_BRANCH` does not match, yields no rule.
    Denied: the global ``-c`` as ``git -c``, as ``git -C <directory> -c`` for each directory of ``work`` and ``read``,
    and as ``-c <section>.<key>=<value>`` after ``git -C`` with any path; ``--config-env``; an option of ``reset``,
    ``switch`` or ``checkout`` that :data:`_DISCARDING` or :data:`_DISCARDING_SHORT` lists, in any position after the
    command; a push with
    ``--force`` in any form, a lease included, a ``+`` refspec, delete, mirror, ``--all``, ``--branches``, prune or a
    push option, in the spellings of :data:`_PUSH_DENIED_LONG` and :data:`_PUSH_DENIED_SHORT`; a push that names
    ``main``, ``master``, a name of ``defaults`` or ``base`` as a ref, ``base`` only when it differs from ``branch``;
    ``gh repo delete``; a ``gh api`` call holding ``DELETE`` or ``delete`` or addressing the ref of one of those
    names."""
    work_git = [f"git -C {path}" for path in work if _RULE_DIRECTORY.fullmatch(path)]
    read_git = [f"git -C {path}" for path in read if _RULE_DIRECTORY.fullmatch(path)]
    commands = [*JOB_COMMANDS, *(f"{git} {command}" for git in work_git for command in _GIT),
                *(f"{git} {command}" for git in read_git for command in _GIT_READ)]
    allow = [rule for command in commands for rule in (f"Bash({command})", f"Bash({command} *)")]
    allow += [f"Bash({git} branch --show-current)" for git in read_git]
    merged = dict.fromkeys(name for name in (*([base] if base else []), *_DEFAULT_BRANCHES, *defaults)
                           if _RULE_BRANCH.fullmatch(name))
    allow += [f"Bash({git} merge --no-edit origin/{name})" for git in ("git", *work_git) for name in merged]
    if branch is None:
        allow += [f"Bash({git} push *)" for git in ("git", *work_git)]
    elif _RULE_BRANCH.fullmatch(branch):
        allow += [f"Bash({git} push * {ref}{tail})" for git in ("git", *work_git)
                  for ref in (branch, f"{branch}:{branch}", f"HEAD:{branch}") for tail in ("", " *")]
    allow += extra
    deny = ["Bash(git -c *)", "Bash(git -C * -c *.*=*)", *(f"Bash({git} -c *)" for git in [*work_git, *read_git]),
            "Bash(git --config-env*)", "Bash(git -C * --config-env*)"]
    discarding = {command: [*options, *(f"-{group}{letter}" for letter in _DISCARDING_SHORT.get(command, ())
                                        for group in _companion_groups(_DISCARDING_COMPANIONS.get(command, "")))]
                  for command, options in _DISCARDING.items()}
    deny += [f"Bash({git} {command}{lead} {option}*)" for git in ("git", "git -C *") for lead in ("", " *")
             for command, options in discarding.items() for option in options]
    words = [*_PUSH_DENIED_LONG, *(f"-{group}{letter}" for letter in _PUSH_DENIED_SHORT for group in _SHORT_COMPANIONS)]
    deny += [f"Bash({push}{lead} {word}*)" for push in _PUSH_DENIED for lead in ("", " *") for word in words]
    deny += [f"Bash({push} * +*)" for push in _PUSH_DENIED]
    usable_base = base is not None and base != branch and _RULE_BRANCH.fullmatch(base)
    names = list(dict.fromkeys([*_DEFAULT_BRANCHES, *(name for name in defaults if _RULE_BRANCH.fullmatch(name)),
                                *([base] if usable_base else [])]))
    deny += [f"Bash({push} * {ref}{tail})" for push in _PUSH_DENIED for name in names
             for ref in (name, f"*:{name}", f"*/{name}") for tail in ("", " *")]
    deny += ["Bash(gh repo delete)", "Bash(gh repo delete *)", "Bash(gh api *DELETE*)", "Bash(gh api *delete*)"]
    deny += [f"Bash(gh api *git/refs/heads/{name}*)" for name in names]
    return allow, deny


def settings_arguments(kind: SessionKind, ctx: StartContext, directories: JobDirectories,
                       allow_rules: Sequence[str] = (), defaults: Sequence[str] = ()) -> list[str]:
    """The ``--settings`` pair of a session of ``kind``: its permission rules, the rules of :func:`job_rules` with
    ``directories``, ``allow_rules`` and the default branch names ``defaults``, and :data:`JOB_ID_VARIABLE`."""
    job_id = ctx.record.id
    cure_job = ctx.plugin_root / CURE_JOB
    fields = {"cure_job": cure_job, "job_id": job_id, "job_dir": ctx.record.dir}
    allow = [rule.format(**fields) for rule in kind.allow]
    if kind.end is End.EVENT:
        # A rule ending in " *" needs an argument after the kind, so an end without a summary needs its own rule.
        if kind.summary_lines == 0:
            allow.append(f"Bash({cure_job} end {job_id} {kind.name})")
        allow.append(f"Bash({cure_job} end {job_id} {kind.name} *)")
    job_allow, job_deny = job_rules(ctx.record.handoff.branch, allow_rules, ctx.record.handoff.base, defaults,
                                    directories.work, directories.read)
    allow += job_allow
    permissions: dict[str, list[str]] = {"allow": allow,
                                         "deny": [rule.format(**fields) for rule in kind.deny] + job_deny}
    settings = {"permissions": permissions, "env": {JOB_ID_VARIABLE: job_id}}
    if kind.name == events.WORK:
        # The origin's answer to ``cure-job ask`` arrives as a message from another session.
        settings["crossSessionInbound"] = "accept"
    return ["--settings", json.dumps(settings, separators=(",", ":"))]


def refuse_newer_writer(job_id: str, text: str, own_version: str | None) -> None:
    writer = newer_writer(text, own_version)
    if writer is not None:
        raise JobStateError(f"job {job_id}: goal.md was written by cure {writer}; this cure-job is {own_version}; "
                            "restart the dispatcher")


def _work_prepare(ctx: StartContext) -> str:
    """Check the plugin files a new run needs, point the goal file at this plugin and return the prompt."""
    job_id = ctx.record.id
    refuse_newer_writer(job_id, ctx.store.read_goal(job_id), ctx.version)
    rules = ctx.plugin_root / RULES
    if not rules.is_file():
        raise PluginError(f"{ctx.operation} refused: {rules} does not exist; the goal file names it")
    missing = missing_paths(retarget(ctx.store.read_goal(job_id), ctx.plugin_root), ctx.plugin_root)
    if missing:
        raise PluginError(f"{ctx.operation} refused: the goal file names {', '.join(missing)}, which does not exist; "
                          "write the goal again with cure:goal")
    ctx.store.rewrite_goal(job_id, lambda text: retarget(text, ctx.plugin_root))
    return f"/goal @{ctx.store.goal_path(job_id)}"


def _work_agent(ctx: StartContext) -> str | None:
    return ORCHESTRATOR if tier(ctx.store.read_goal(ctx.record.id)) in ORCHESTRATED_TIERS else None


WORK = SessionKind(
    name=events.WORK,
    agent=_work_agent,
    allow=("Bash({cure_job} finish {job_id} *)", "Bash({cure_job} claim {job_id} *)",
           "Bash({cure_job} release {job_id} *)", "Bash({cure_job} ask {job_id} *)",
           "Bash({cure_job} answered {job_id} *)", "Bash({cure_job} await-answer {job_id})",
           "Bash({cure_job} config get *)", "Bash({cure_job} list *)", "Bash({cure_job} finish --help)",
           "Bash({cure_job} review-log *)"),
    start_states=frozenset({State.APPROVED, State.LOST, State.NEEDS_INPUT}),
    start_guards=(approved_first, after_satisfied, state_in_start_states, kept_session_not_live, goal_exists,
                  no_invalid_job),
    end_guards=(finish_open, finish_no_result, finish_launched),
    writes=frozenset(),
    end=End.RESULT,
    recovery=Recovery.ASK,
    resumable=True,
    session_name=lambda job_id, n: job_id,
    prepare=_work_prepare,
)

KINDS: Mapping[str, SessionKind] = {WORK.name: WORK}


def event_kinds(kinds: Mapping[str, SessionKind]) -> dict[str, SessionKind]:
    """The kinds ``start`` and ``end`` take. Work starts with ``launch`` and ends with ``finish``."""
    return {name: kind for name, kind in kinds.items() if kind.end is End.EVENT}
