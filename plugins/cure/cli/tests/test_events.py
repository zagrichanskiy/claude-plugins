"""Event lines: one compact JSON object each; unknown events are skipped, bad lines are errors."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from cure_job.events import CheckStarted, ChecksLost, Claim, Closed, SessionsRemoved, SessionStarted, decode, encode

AT = datetime(2026, 10, 13, 17, 42, 5, tzinfo=timezone.utc)


def test_launched_line_shape():
    event = SessionStarted("work", 1, "261013-1742-video-core-fps-clamp", AT, 1)
    assert encode(event) == ('{"event":"launched","run":1,"session":"261013-1742-video-core-fps-clamp",'
                             '"at":"2026-10-13T17:42:05+00:00"}')


def test_claim_line_shape():
    assert encode(Claim("device:bench")) == '{"event":"claim","resource":"device:bench"}'


def test_closed_line_shape():
    assert encode(Closed("superseded")) == '{"event":"closed","reason":"superseded"}'


@pytest.mark.parametrize("event", [SessionStarted("work", 2, "x", AT, 2, uuid="u-2"),
                                   SessionStarted("goal", 1, "x-goal-1", AT, 1, ("answers-1.md",), uuid="u-1"),
                                   Claim("/work/a"), Closed(""), SessionsRemoved(AT)])
def test_decode_inverts_encode(event):
    assert decode(encode(event)) == event


def test_encode_has_no_newline():
    assert "\n" not in encode(Closed("a\nb"))


def test_decode_unknown_event_is_none():
    assert decode('{"event":"paused"}') is None


def test_decode_ignores_unknown_keys():
    assert decode('{"event":"claim","resource":"/a","extra":1}') == Claim("/a")


@pytest.mark.parametrize("line", [
    "not json",
    "[1,2]",
    '"text"',
    '{"event":"claim"}',
    '{"event":"claim","resource":3}',
    '{"event":"closed"}',
    '{"event":"launched","run":"1","session":"s","at":"2026-10-13T17:42:05Z"}',
    '{"event":"launched","run":1,"session":"s"}',
    '{"event":"launched","run":1,"session":"s","at":"yesterday"}',
    '{"event":"origin","at":"2026-10-13T17:42:05Z"}',
    '{"event":"origin","address":"main"}',
    '{"event":"origin","address":"main","at":"yesterday"}',
    '{"event":"reported","at":"2026-10-13T17:42:05Z"}',
    '{"event":"reported","run":1}',
    '{"event":"reported","run":"1","at":"2026-10-13T17:42:05Z"}',
])
def test_decode_rejects_bad_lines_with_value_error(line):
    with pytest.raises(ValueError):
        decode(line)


def test_check_started_line_shape_and_round_trip():
    event = CheckStarted(("designer", "architect"), AT, (0, 2))
    assert encode(event) == '{"event":"check-started","agents":["designer","architect"],"failures":[0,2],"at":"2026-10-13T17:42:05+00:00"}'
    assert decode(encode(event)) == event


def test_check_started_failures_encode_and_decode():
    event = CheckStarted(("designer", "architect"), AT, (1, 0))
    assert '"failures":[1,0]' in encode(event)
    assert decode(encode(event)) == event


@pytest.mark.parametrize("failures", [(1,), (-1, 0)])
def test_check_started_refuses_a_mismatched_or_negative_failure_count(failures):
    with pytest.raises(ValueError):
        CheckStarted(("designer", "architect"), AT, failures)


@pytest.mark.parametrize("failures", ['[-1]', '["1"]', '[1.5]', '1', '[true]', '[1, 2]'])
def test_decode_rejects_bad_failure_counts(failures):
    line = '{"event":"check-started","agents":["designer"],"failures":' + failures + ',"at":"2026-10-13T17:42:05+00:00"}'
    with pytest.raises(ValueError):
        decode(line)


def test_decode_rejects_a_check_started_line_without_failures():
    with pytest.raises(ValueError):
        decode('{"event":"check-started","agents":["designer"],"at":"2026-10-13T17:42:05+00:00"}')


def test_checks_lost_line_shape_and_round_trip():
    event = ChecksLost(AT)
    assert encode(event) == '{"event":"checks-lost","at":"2026-10-13T17:42:05+00:00"}'
    assert decode(encode(event)) == event
