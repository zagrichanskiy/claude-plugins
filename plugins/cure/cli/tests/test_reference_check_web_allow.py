"""``reference-check-web-allow.sh``: web tools are allowed inside ``cure:reference-check`` only."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[2] / "hooks"
HOOK = HOOKS / "reference-check-web-allow.sh"

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("sh", "jq")), reason="the hook needs sh and jq"
)


def run_hook(payload):
    return subprocess.run(["sh", str(HOOK)], input=payload, capture_output=True, text=True, check=False)


@pytest.mark.parametrize("tool_name", ["WebFetch", "WebSearch"])
def test_web_tool_is_allowed_inside_the_reference_check(tool_name):
    payload = {"tool_name": tool_name, "tool_input": {}, "agent_type": "cure:reference-check"}
    result = run_hook(json.dumps(payload))

    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert result.returncode == 0
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecision"] == "allow"
    assert output["permissionDecisionReason"]


@pytest.mark.parametrize(
    "payload",
    [
        json.dumps({"tool_name": "WebFetch", "tool_input": {}}),
        json.dumps({"tool_name": "WebFetch", "agent_type": "reference-check"}),
        json.dumps({"tool_name": "WebSearch", "agent_type": "cure:reviewer"}),
        json.dumps({"tool_name": "WebFetch", "agent_type": "cure:dispatcher"}),
        json.dumps({"tool_name": "Bash", "agent_type": "cure:reference-check"}),
        '{"tool_name": "WebFetch", "agent_type": "cure:reference-check"',
        "",
    ],
)
def test_other_input_prints_nothing(payload):
    result = run_hook(payload)

    assert result.returncode == 0
    assert result.stdout == ""


def test_hooks_json_runs_the_hook_for_web_tools():
    entries = json.loads((HOOKS / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    commands = [hook["command"] for entry in entries if entry.get("matcher") == "WebFetch|WebSearch"
                for hook in entry["hooks"]]
    assert commands == ['"${CLAUDE_PLUGIN_ROOT}/hooks/reference-check-web-allow.sh"']
