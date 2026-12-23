"""The conversation: the user's own words in a session transcript, each with the text it answers.

A transcript holds them in four forms: a ``user`` entry of human origin, a ``queued_command`` attachment of human
origin, the ``answers`` and notes of an AskUserQuestion result, and the reason given with a rejected tool call.
:meth:`Conversation.render` gives the ``conversation.md`` that ``cure-job new`` stores beside the handoff.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Sequence

from .clock import format_local, parse_instant
from .errors import ConversationError

_HUMAN = "human"
_TREE_TYPES = ("user", "assistant", "attachment", "system")
#: The ``promptSource`` of a prompt the user sent from the input box, not from the queue.
_TYPED = ("typed", "suggestion_accepted")
_REJECTION = re.compile(r"The user doesn't want to [^\n]*\bthe user said:\s*(.*)", re.DOTALL)
_CANNED_REJECTION = re.compile(r"The user (?:wants to clarify these questions|has indicated they have provided enough "
                               r"answers)")
_LISTED_ANSWER = re.compile(r'^- "(.*?)"\n[ \t]+(?:Answer: (.*?)|\(No answer provided\))\s*(?=^- "|\Z)',
                            re.DOTALL | re.MULTILINE)
_LINE_BREAK = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class Exchange:
    """One message of the user."""
    #: Aware, with the offset the transcript gives.
    at: datetime
    #: The last assistant text run since the previous exchange, or the question of an AskUserQuestion answer.
    #: ``""`` when there is none.
    answered: str
    text: str


@dataclass(frozen=True)
class Conversation:
    #: In transcript order.
    exchanges: tuple[Exchange, ...]

    @classmethod
    def read(cls, path: Path, since: datetime | None = None) -> "Conversation":
        """The exchanges of the transcript ``path``, from the instant ``since`` on, that instant included. A message
        the user rewound, a sidechain line, an API error text and a line that does not read are skipped."""
        entries = _without_rewound(list(_entries(path)))
        try:
            exchanges = tuple(_exchanges(entries))
        except ConversationError as e:
            raise ConversationError(f"{path}: {e}") from e
        return cls(tuple(exchange for exchange in exchanges if since is None or exchange.at >= since))

    def render(self) -> str:
        """Markdown with one numbered heading per exchange and both texts as block quotes. Always encodes as UTF-8."""
        parts = ["# Conversation\n"]
        for number, exchange in enumerate(self.exchanges, start=1):
            parts.append(f"## {number}. {format_local(exchange.at)}\n")
            if exchange.answered:
                parts.append(f"Assistant:\n\n{_quote(exchange.answered)}\n")
            parts.append(f"User:\n\n{_quote(exchange.text)}\n")
        return "\n".join(parts).encode("utf-8", errors="replace").decode("utf-8")


def _entries(path: Path) -> Iterator[dict]:
    try:
        with open(path, encoding="utf-8", errors="replace") as source:
            for line in source:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if isinstance(entry, dict) and entry.get("type") in _TREE_TYPES and not entry.get("isSidechain"):
                    yield entry
    except OSError as e:
        raise ConversationError(f"cannot read the transcript {path}: {e.strerror or e}") from e


def _without_rewound(entries: Sequence[dict]) -> list[dict]:
    """``entries`` without the branches a rewind left. Such a branch starts with a prompt, is not on the path from the
    last entry back to the first, and has a later prompt beside it that the user typed, or any later prompt when the
    branch was answered. A branch that ended in a model refusal or an API error stays, and so does every other fork,
    such as parallel tool results."""
    by_id = {entry["uuid"]: entry for entry in entries if isinstance(entry.get("uuid"), str)}
    children: dict[str | None, list[dict]] = {}
    for entry in by_id.values():
        children.setdefault(_parent(entry), []).append(entry)
    active = _active_path(by_id)
    rewound: set[str] = set()
    for siblings in children.values():
        prompts = [entry for entry in siblings if _is_prompt(entry)]
        for number, prompt in enumerate(prompts[:-1]):
            if prompt["uuid"] in active:
                continue
            uuids = _branch(prompt, children)
            branch = [entry for entry in by_id.values() if entry["uuid"] in uuids]
            if _ended_in_failure(branch):
                continue
            answered = any(entry["type"] == "assistant" and not entry.get("isApiErrorMessage") for entry in branch)
            if answered or any(later.get("promptSource") in _TYPED for later in prompts[number + 1:]):
                rewound |= uuids
    return [entry for entry in entries if entry.get("uuid") not in rewound]


def _active_path(by_id: Mapping[str, dict]) -> set[str]:
    """The uuids on the path from the last entry back to the first."""
    active: set[str] = set()
    current = next(reversed(by_id), None)
    while current in by_id and current not in active:
        active.add(current)
        current = _parent(by_id[current])
    return active


def _parent(entry: dict) -> str | None:
    parent = entry.get("parentUuid") or entry.get("logicalParentUuid")
    return parent if isinstance(parent, str) else None


def _is_prompt(entry: dict) -> bool:
    blocks = _blocks(_field(entry, "message").get("content"))
    return (entry["type"] == "user" and "parentUuid" in entry
            and not any(block.get("type") == "tool_result" for block in blocks))


def _branch(root: dict, children: Mapping[str | None, Sequence[dict]]) -> set[str]:
    """The uuids of ``root`` and of every entry under it."""
    found: set[str] = set()
    waiting = [root]
    while waiting:
        entry = waiting.pop()
        if entry["uuid"] not in found:
            found.add(entry["uuid"])
            waiting.extend(children.get(entry["uuid"], ()))
    return found


def _ended_in_failure(branch: Sequence[dict]) -> bool:
    turns = [entry for entry in branch if entry["type"] == "assistant" or _is_failure(entry) or any(_said(entry))]
    return bool(turns) and _is_failure(turns[-1])


def _is_failure(entry: dict) -> bool:
    return bool(entry.get("isApiErrorMessage")) or entry.get("subtype") == "model_refusal_no_fallback"


def _exchanges(entries: Iterable[dict]) -> Iterator[Exchange]:
    run: list[str] = []
    ended = False
    for entry in entries:
        if entry.get("isApiErrorMessage"):
            continue
        if entry["type"] == "assistant":
            for block in _blocks(_field(entry, "message").get("content")):
                if block.get("type") == "tool_use":
                    ended = True
                elif block.get("type") == "text" and _text([block]).strip():
                    if ended:
                        run, ended = [], False
                    run.append(_text([block]))
            continue
        for question, text in _said(entry):
            if not text.strip():
                continue
            yield Exchange(_instant(entry), "\n\n".join(run) if question is None else question, text)
            run, ended = [], False


def _said(entry: dict) -> list[tuple[str | None, str]]:
    """Each text the user wrote in ``entry``, with the question it answers when the entry holds it."""
    if entry["type"] == "attachment":
        attachment = _field(entry, "attachment")
        if attachment.get("type") == "queued_command" and _field(attachment, "origin").get("kind") == _HUMAN:
            return [(None, _text(_blocks(attachment.get("prompt"))))]
    elif entry["type"] == "user":
        blocks = _blocks(_field(entry, "message").get("content"))
        if _field(entry, "origin").get("kind") == _HUMAN:
            return [(None, _text(blocks))]
        result = _field(entry, "toolUseResult")
        answers, notes = _field(result, "answers"), _field(result, "annotations")
        said: list[tuple[str | None, str]] = []
        for question in {**answers, **notes}:
            parts = (_string(answers, question), _string(_field(notes, question), "notes"))
            said.append((question, "\n\n".join(filter(None, parts))))
        for rejection in filter(None, map(_REJECTION.match, _errors(blocks))):
            said += _rejection_words(rejection.group(1))
        return said
    return []


def _rejection_words(reason: str) -> list[tuple[str | None, str]]:
    """``reason``, or only the answers it lists when it is the text Claude Code writes for a declined question."""
    if _CANNED_REJECTION.match(reason) is None:
        return [(None, reason)]
    return [(question, answer) for question, answer in _LISTED_ANSWER.findall(reason)]


def _errors(blocks: Sequence[dict]) -> list[str]:
    return [_text(_blocks(block.get("content"))) for block in blocks
            if block.get("type") == "tool_result" and block.get("is_error")]


def _string(entry: dict, key: str) -> str:
    value = entry.get(key)
    return value if isinstance(value, str) else ""


def _field(entry: dict, key: str) -> dict:
    value = entry.get(key)
    return value if isinstance(value, dict) else {}


def _blocks(content: object) -> list[dict]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []


def _text(blocks: list[dict]) -> str:
    """The text of ``blocks``. A block of another type, such as an image, becomes ``[<type>]``."""
    return "\n\n".join(str(block.get("text") or "") if block.get("type") == "text" else f"[{block.get('type')}]"
                       for block in blocks)


def _instant(entry: dict) -> datetime:
    try:
        return parse_instant(_string(entry, "timestamp"))
    except ValueError as e:
        raise ConversationError(f"a message of the user has no readable timestamp: {e}") from e


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in _LINE_BREAK.split(text))
