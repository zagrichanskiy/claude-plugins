"""The clock seam, the one timestamp format the job files use, and the reader of a transcript instant."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Callable

Clock = Callable[[], datetime]

_FORMAT = "%Y-%m-%dT%H:%M:%S%z"
_INSTANT = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:?\d\d)", re.ASCII)


def local_now() -> datetime:
    """The current time: aware, with the fixed system offset of this instant, cut to whole seconds."""
    # A fixed-offset timezone, never a ZoneInfo: two datetimes that share one
    # ZoneInfo subtract by wall clock and are an hour wrong across a DST shift.
    return datetime.now().astimezone().replace(microsecond=0)


def format_local(moment: datetime) -> str:
    """``moment`` with its own offset, e.g. ``2026-10-14T17:42:05+03:00``. Never converts."""
    if moment.utcoffset() is None:
        raise ValueError(f"naive datetime {moment.isoformat()} has no offset")
    return moment.isoformat(timespec="seconds")


def parse_local(text: str) -> datetime:
    # strptime with %z, not fromisoformat: fromisoformat accepts a missing
    # offset and returns a naive datetime, which `derive` cannot subtract.
    return datetime.strptime(text, _FORMAT)


def parse_instant(text: str) -> datetime:
    """An ISO 8601 instant with ``Z`` or an offset and any number of fraction digits, cut to microseconds."""
    match = _INSTANT.fullmatch(text)
    if match is None:
        raise ValueError(f"{text!r} is not an ISO instant with Z or an offset")
    seconds, fraction, offset = match.groups()
    return datetime.strptime(f"{seconds}.{(fraction or '0')[:6]}{offset}", "%Y-%m-%dT%H:%M:%S.%f%z")
