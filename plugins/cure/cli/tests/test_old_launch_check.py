"""A job that a version with the launch check of the brief stored still runs, and the commands of that check are gone."""
from __future__ import annotations

import json

import pytest

from cure_job.clock import format_local
from cure_job.events import decode
from tests.test_approve import error_of, goal_file, queue_job, rows
from tests.test_cli import Harness


@pytest.fixture
def h(root):
    return Harness(root)


def old_job(h, tmp_path):
    """A job that a version with the launch check queued, drafted and started checking."""
    job_id = queue_job(h, tmp_path)
    handoff = h.root / "jobs" / job_id / "handoff.md"
    handoff.write_text(handoff.read_text(encoding="utf-8").replace("device: none\n", "device: none\nchange: wiring\n"),
                       encoding="utf-8")
    at = format_local(h.clock())
    (h.root / "jobs" / job_id / "dispatch.jsonl").write_text("".join(json.dumps(line) + "\n" for line in (
        {"event": "check-started", "agents": ["designer", "architect"], "failures": [0, 0], "at": at},
        {"event": "checks-lost", "at": at},
        {"event": "check-started", "agents": ["architect"], "failures": [1], "at": at})), encoding="utf-8")
    return job_id


def next_item(h, job_id):
    h.lines.clear()
    assert h.run("next", "--json") == 0
    [item] = [entry for entry in json.loads(h.lines[0]) if entry["id"] == job_id]
    return item


def test_a_stored_job_of_the_launch_check_is_drafted_approved_and_launched(h, tmp_path):
    job_id = old_job(h, tmp_path)
    assert rows(h)[job_id]["state"] == "queued"
    item = next_item(h, job_id)
    assert (item["actions"], item["args"]) == (["draft"], [{}])
    goal_file(h, job_id).write_text("goal\n## Settled\nBrief review: d; architect; not completed: x\n", encoding="utf-8")
    assert rows(h)[job_id]["state"] == "awaiting-approval"
    assert next_item(h, job_id)["actions"] == ["ask-approval"]
    assert h.run("approve", job_id, "--by", "auto") == 0
    assert next_item(h, job_id)["actions"] == ["launch"]
    assert h.run("launch", job_id) == 0
    assert [start[0] for start in h.claude.started] == [job_id]


@pytest.mark.parametrize("command", [("check-started", "261013-1800-video-core-x", "architect"), ("checks-lost",)])
def test_the_launch_check_commands_are_gone(h, capsys, command):
    with pytest.raises(SystemExit) as caught:
        h.run(*command)
    assert caught.value.code == 2
    assert f"invalid choice: '{command[0]}'" in error_of(capsys)


@pytest.mark.parametrize("line", [
    '{"event":"check-started","agents":["architect"],"failures":[0],"at":"2026-10-13T17:42:05+00:00"}',
    '{"event":"check-started","agents":["architect"]}',
    '{"event":"checks-lost","at":"2026-10-13T17:42:05+00:00"}',
])
def test_decode_skips_the_launch_check_events_of_an_older_version(line):
    assert decode(line) is None
