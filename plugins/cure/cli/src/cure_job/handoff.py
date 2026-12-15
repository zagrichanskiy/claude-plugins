"""The handoff: the fields of ``handoff.md`` that the CLI consumes.

``repos`` names the repositories a job gets a worktree of. ``device`` declares bench use; the
bench is a short hold the job claims per step. ``origin``, optional,
names the session the job reports back to; ``cure-job new`` writes it, and a
submitted handoff that names it is refused. ``after``, optional, names the
job this one is stacked on. ``ticket``, ``ticket-summary`` and ``branch``,
optional, are read for ``cure-job list``. ``branch`` and ``base``, optional,
scope the push rules of a job. ``created``, which ``cure-job new``
writes, orders the jobs; a value that does not read leaves it ``None``. Only
``cure-job new`` checks the body, with :func:`check_body`; a stored handoff stays readable in the old form.
"""
from __future__ import annotations

import enum
import os
import re
from dataclasses import dataclass
from datetime import datetime

from . import job_id as ids
from .clock import format_local, parse_local
from .errors import HandoffError
from .frontmatter import FrontmatterError, Value, as_list, is_writable, parse, render_value, set_scalars

ORIGIN = "origin"
TICKET_SUMMARY = "ticket-summary"
RUN_LINES = ("Estimate", "Split", "Split cap", "Base", "Stacked on", "Branch", "Resource risk", "Checked")

_RUN_LINE = re.compile("(?:" + "|".join(re.escape(name) for name in RUN_LINES if name != "Stacked on")
                       + r"|Stacked on `?[a-z0-9-]+`?):")
_CHECKED = re.compile(r"Checked: .+; command: `[^`]+`; at \S+")
_SETTLED_HEADING = re.compile(r"^##[ \t]+settled(?:[ \t]+\(.*\))?[ \t]*$", re.MULTILINE | re.IGNORECASE)
_NEXT_HEADING = re.compile(r"^#{1,2}[ \t]", re.MULTILINE)
_BULLET = re.compile(r"^[-*][ \t]+")
_SOURCE = re.compile(r"\bSource:[ \t]*\S")
_SCOPE = re.compile(r"\bScope:[ \t]*\S")
_URL = re.compile(r"https?://\S")
_REFERENCE_KIND = re.compile(r"(?:Pattern|None|Not applicable):[ \t]*\S")


class Device(enum.Enum):
    BENCH = "bench"
    NONE = "none"


@dataclass(frozen=True)
class Handoff:
    repos: tuple[str, ...]
    device: Device
    origin: str | None = None
    after: str | None = None
    ticket: str | None = None
    ticket_summary: str | None = None
    branch: str | None = None
    base: str | None = None
    created: datetime | None = None

    @property
    def launch_dir(self) -> str:
        return self.repos[0]


def parse_handoff(text: str) -> Handoff:
    return _handoff(_entries(text))


def parse_submitted(text: str) -> Handoff:
    """The handoff ``cure-job new`` receives. It must not name the origin, which ``new`` binds."""
    entries = _entries(text)
    if ORIGIN in entries:
        raise HandoffError(f"{ORIGIN} is set; cure-job new binds the origin itself, so remove the entry")
    return _handoff(entries)


def check_body(text: str) -> None:
    for item in _items(text, "Settled") or ():
        if not _RUN_LINE.match(item):
            raise HandoffError(f'handoff is in the old form: "## Settled" holds "{item[:60]}", which is not a run line '
                               f'({", ".join(RUN_LINES)}); put a decision the user stated under "## Decisions" with '
                               '"Scope:" and "Source:", any other under "## Proposals" with "Reason:"')
        if item.startswith("Checked:") and not _CHECKED.match(item):
            raise HandoffError(f'"## Settled" line "{item[:60]}" needs "; command: `<command>`; at <ISO time>"')
    for item in _items(text, "Decisions") or ():
        if _SOURCE.search(item) and not _SCOPE.search(item):
            raise HandoffError('"## Decisions" item has "Source:" but no "Scope:" line; name the work the decision '
                               'was made for')
    reference = _items(text, "Reference")
    if reference is None:
        raise HandoffError('handoff has no "## Reference" section: give "Pattern: <name>, <URL>" with "Unchanged:" '
                           'and "Differs: … Reason:" lines, "None: <where you looked>", or for a small change '
                           '"Not applicable: <reason>"')
    if not any(_REFERENCE_KIND.match(item) for item in reference):
        raise HandoffError('"## Reference" has no "Pattern:", "None:" or "Not applicable:" line with text')
    for item in reference:
        if item.startswith(("Pattern:", "Method:")) and not _URL.search(item):
            raise HandoffError(f'"## Reference" line "{item[:60]}" has no URL')
    for label in ("Unchanged:", "Differs:"):
        if (any(item.startswith("Pattern:") for item in reference)
                and not any(re.match(rf"{label}[ \t]*\S", item) for item in reference)):
            raise HandoffError(f'"## Reference" has "Pattern:" but no "{label}" line with text')


def reference_brief(text: str) -> str:
    handoff = parse_handoff(text)
    outcome = " ".join(as_list(_entries(text).get("outcome"))) or "none given"
    lines = [f"Outcome: {outcome}", f"Repositories: {', '.join(handoff.repos)}"]
    reference = section(text, "Reference")
    if reference is None:
        return "\n".join(lines + ["Decisions: none (old-form handoff)", "Reference: none given (old-form handoff)"])
    decisions = [f"- {item}" for item in _items(text, "Decisions") or () if _SOURCE.search(item)]
    lines += ["Decisions:" if decisions else "Decisions: none", *decisions, "Reference:", reference.strip("\n")]
    return "\n".join(lines)


def section(text: str, name: str) -> str | None:
    parts = []
    pattern = _SETTLED_HEADING if name == "Settled" else re.compile(rf"^## {name}[ \t]*$", re.MULTILINE)
    for heading in pattern.finditer(text):
        following = _NEXT_HEADING.search(text, heading.end())
        parts.append(text[heading.end():following.start() if following else len(text)])
    return "".join(parts) if parts else None


def _items(text: str, name: str) -> list[str] | None:
    body = section(text, name)
    if body is None:
        return None
    items: list[str] = []
    for line in body.splitlines():
        if not line.strip():
            continue
        if line[0] in " \t" and items:
            items[-1] += " " + line.strip()
        else:
            items.append(_BULLET.sub("", line.strip(), count=1))
    return items


def _entries(text: str) -> dict[str, Value]:
    try:
        return parse(text)
    except FrontmatterError as e:
        raise HandoffError(f"invalid frontmatter: {e}") from e


def _handoff(entries: dict[str, Value]) -> Handoff:
    repos: list[str] = []
    for entry in as_list(entries.get("repos")):
        if not os.path.isabs(entry):
            raise HandoffError(f"repos: {entry!r} is not an absolute path")
        name = os.path.normpath(entry)
        if name not in repos:
            repos.append(name)
    if not repos:
        raise HandoffError("repos is missing or empty")
    origin = entries.get(ORIGIN)
    if isinstance(origin, list):
        raise HandoffError("origin is a list; expected one session name")
    after = entries.get("after") or None
    if isinstance(after, list):
        raise HandoffError("after is a list; expected one job id")
    if after is not None and not ids.is_valid(after):
        raise HandoffError(f"after is {after!r}; expected a job id")
    ticket, ticket_summary, branch, base = (_scalar(entries, key)
                                            for key in ("ticket", TICKET_SUMMARY, "branch", "base"))
    device = entries.get("device")
    try:
        return Handoff(repos=tuple(repos), device=Device(device), origin=origin or None, after=after,
                       ticket=ticket, ticket_summary=ticket_summary, branch=branch, base=base,
                       created=_created(entries.get("created")))
    except ValueError:
        choices = " or ".join(member.value for member in Device)
        if device is None:
            raise HandoffError(f"device is missing; expected {choices}") from None
        raise HandoffError(f"device is {device!r}; expected {choices}") from None


def _scalar(entries: dict[str, Value], key: str) -> str | None:
    value = entries.get(key) or None
    if isinstance(value, list):
        raise HandoffError(f"{key} is a list; expected one line of text")
    return value


def _created(value: Value | None) -> datetime | None:
    try:
        return parse_local(value) if isinstance(value, str) else None
    except ValueError:
        return None


def stamp(text: str, job_id: str, created: datetime, origin: str | None = None,
          ticket_summary: str | None = None) -> str:
    """``text`` with the ``id``, ``created`` and, when given, ``origin`` entries the CLI owns,
    and ``ticket-summary`` when given."""
    values = {"id": job_id, "created": format_local(created)}
    if origin is not None:
        if not is_writable(origin):
            raise HandoffError(f"{ORIGIN} {origin!r} is empty, padded or more than one line")
        values[ORIGIN] = origin
    try:
        if ticket_summary is not None:
            values[TICKET_SUMMARY] = render_value(TICKET_SUMMARY, ticket_summary)
        return set_scalars(text, values)
    except FrontmatterError as e:
        raise HandoffError(f"invalid frontmatter: {e}") from e
