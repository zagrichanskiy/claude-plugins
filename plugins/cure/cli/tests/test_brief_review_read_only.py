"""``brief-review-read-only.sh``: a brief reviewer inside the dispatcher's session reads with Read, Grep and Glob only."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[2] / "hooks"
HOOK = HOOKS / "brief-review-read-only.sh"
SESSION = "sess-1"

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("sh", "jq")), reason="the hook needs sh and jq"
)


def run_hook(data, payload):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    env = {**os.environ, "CLAUDE_PLUGIN_DATA": str(data)}
    return subprocess.run(["sh", str(HOOK)], input=text, capture_output=True, text=True, check=False, env=env)


def payload(agent_type, tool="Bash", session=SESSION, **extra):
    return {"session_id": session, "agent_type": agent_type, "tool_name": tool, **extra}


@pytest.fixture
def marked(tmp_path):
    result = run_hook(tmp_path, payload("cure:dispatcher"))
    assert result.returncode == 0 and result.stdout == ""
    assert (tmp_path / "dispatcher-sessions" / SESSION).is_file()
    return tmp_path


@pytest.mark.parametrize("agent", ["cure:designer", "cure:architect"])
@pytest.mark.parametrize("tool", ["Bash", "Write", "Edit", "WebFetch"])
def test_a_brief_reviewer_in_the_dispatcher_session_is_denied_every_tool_but_the_reading_ones(marked, agent, tool):
    output = json.loads(run_hook(marked, payload(agent, tool)).stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecision"] == "deny" and output["permissionDecisionReason"]


@pytest.mark.parametrize("tool", ["Read", "Grep", "Glob"])
def test_the_reading_tools_are_not_denied(marked, tool):
    assert run_hook(marked, payload("cure:designer", tool)).stdout == ""


@pytest.mark.parametrize("agent, session", [("cure:reviewer", SESSION), ("cure:designer", "other")])
def test_an_agent_outside_the_dispatcher_session_or_of_another_type_is_not_denied(marked, agent, session):
    assert run_hook(marked, payload(agent, session=session)).stdout == ""


def test_a_designer_in_a_session_the_dispatcher_never_started_is_not_denied(tmp_path):
    assert run_hook(tmp_path, payload("cure:designer")).stdout == ""


def test_a_dispatcher_subagent_call_does_not_mark_the_session(tmp_path):
    run_hook(tmp_path, payload("cure:dispatcher", agent_id="sub-1"))
    assert not (tmp_path / "dispatcher-sessions").exists()


def test_a_session_id_with_a_path_creates_no_file(tmp_path):
    result = run_hook(tmp_path, payload("cure:dispatcher", session="../x"))
    assert result.stdout == "" and not (tmp_path / "dispatcher-sessions").exists() and not (tmp_path.parent / "x").exists()


@pytest.mark.parametrize("text", ['{"session_id": "sess-1", "agent_type": "cure:designer"', ""])
def test_malformed_or_empty_input_prints_nothing(marked, text):
    result = run_hook(marked, text)
    assert result.returncode == 0 and result.stdout == ""


def test_hooks_json_runs_the_hook_for_every_tool_but_the_reading_ones():
    entries = json.loads((HOOKS / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    commands = [hook["command"] for entry in entries if entry.get("matcher") == "^(?!(Read|Grep|Glob)$)"
                for hook in entry["hooks"]]
    assert commands == ['"${CLAUDE_PLUGIN_ROOT}/hooks/brief-review-read-only.sh"']


def test_the_hook_is_executable():
    assert os.access(HOOK, os.X_OK)
