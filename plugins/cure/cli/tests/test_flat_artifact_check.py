"""``flat-artifact-check.sh``: work-item and step references are allowed, other bare identifiers are denied."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / "hooks" / "flat-artifact-check.sh"

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("sh", "perl", "jq")),
    reason="the hook needs sh, perl and jq",
)


def run_hook(message):
    command = 'git commit -m "' + message + '"'
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    return subprocess.run(
        ["sh", str(HOOK)], input=json.dumps(payload), capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize(
    "message",
    [
        "Fix the parser for work item 3",
        "Cover work items 2.1",
        "Close Work Item 5",
        "Finish step 2",
        "Finish steps 3-5",
    ],
)
def test_work_item_and_step_references_are_allowed(message):
    result = run_hook(message)

    assert result.returncode == 0
    assert result.stdout == ""


@pytest.mark.parametrize(
    "tool_name, tool_input",
    [
        ("Bash", {"command": 'gh pr create --body "Fix the parser for work item 3"'}),
        ("Bash", {"command": 'gh pr create --body "Finish steps 3-5"'}),
        ("mcp__claude_ai_ClickUp__clickup_create_task", {"description": "Fix the parser for work item 3"}),
        ("mcp__claude_ai_ClickUp__clickup_create_task", {"description": "Finish steps 3-5"}),
    ],
)
def test_references_are_denied_outside_commit_messages(tool_name, tool_input):
    payload = {"tool_name": tool_name, "tool_input": tool_input}
    result = subprocess.run(
        ["sh", str(HOOK)], input=json.dumps(payload), capture_output=True, text=True, check=False
    )

    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "bare identifier: " in output["permissionDecisionReason"]


@pytest.mark.parametrize(
    "message, identifier",
    [
        ("Fix item 4", "item 4"),
        ("Finish task 7", "task 7"),
        ("Track RND-12", "RND-12"),
    ],
)
def test_other_bare_identifiers_are_denied(message, identifier):
    result = run_hook(message)

    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "bare identifier: " + identifier in output["permissionDecisionReason"]


def run_tool(tool_name, tool_input):
    payload = {"tool_name": tool_name, "tool_input": tool_input}
    return subprocess.run(
        ["sh", str(HOOK)], input=json.dumps(payload), capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize(
    "tool_name",
    [
        "mcp__claude_ai_ClickUp__get_task_comments",
        "mcp__claude_ai_ClickUp__get_task",
        "mcp__tracker2__get_task_comments",
        "mcp__slack__get_task",
    ],
)
def test_mcp_read_with_bare_identifier_in_id_passes(tool_name):
    result = run_tool(tool_name, {"task_id": "RND-123"})

    assert result.returncode == 0
    assert result.stdout == ""


@pytest.mark.parametrize(
    "tool_name, tool_input",
    [
        ("mcp__claude_ai_ClickUp__create_task_comment", {"task_id": "RND-123", "comment_text": "Fix the parser"}),
        ("mcp__claude_ai_ClickUp__update_task", {"task_id": "RND-123", "description": "Fix the parser"}),
        ("mcp__tracker2__create_task_comment", {"task_id": "RND-123", "comment_text": "Fix the parser"}),
        ("mcp__slack__updateTask", {"issue_id": "RND-123", "description": "Fix the parser"}),
    ],
)
def test_mcp_write_with_bare_identifier_in_id_and_clean_prose_passes(tool_name, tool_input):
    result = run_tool(tool_name, tool_input)

    assert result.returncode == 0
    assert result.stdout == ""


@pytest.mark.parametrize(
    "tool_name, tool_input",
    [
        ("mcp__claude_ai_ClickUp__create_task_comment", {"task_id": "RND-1", "comment_text": "Blocks RND-123"}),
        ("mcp__claude_ai_ClickUp__update_task", {"task_id": "RND-1", "description": "Blocks RND-123"}),
        (
            "mcp__claude_ai_ClickUp__create_task_comment",
            {"task_id": "RND-1", "content": [{"type": "text", "text": "Blocks RND-123"}]},
        ),
        ("mcp__tracker2__create_task_comment", {"task_id": "RND-1", "comment_text": "Blocks RND-123"}),
        ("mcp__slack__update_task", {"task_id": "RND-1", "description": "Blocks RND-123"}),
        (
            "mcp__slack__post_message",
            {"channel": "C1", "content": [{"type": "text", "text": "Blocks RND-123"}]},
        ),
        ("mcp__tracker2__tracker2_create_task_comment", {"task_id": "RND-1", "comment_text": "Blocks RND-123"}),
        ("mcp__slack__addComment", {"channel": "C1", "text": "Blocks RND-123"}),
        ("mcp__notes__notes-create-pages", {"parent": "P1", "title": "Blocks RND-123"}),
    ],
)
def test_mcp_write_with_bare_identifier_in_prose_is_denied(tool_name, tool_input):
    result = run_tool(tool_name, tool_input)

    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "bare identifier: RND-123" in output["permissionDecisionReason"]


@pytest.mark.parametrize(
    "tool_name",
    [
        "mcp__claude_ai_ClickUp__delete_task",
        "mcp__claude_ai_ClickUp__creator_lookup",
        "mcp__tracker2__search_tasks",
    ],
)
def test_mcp_tool_without_write_verb_passes(tool_name):
    result = run_tool(tool_name, {"task_id": "RND-1", "description": "Blocks RND-123"})

    assert result.returncode == 0
    assert result.stdout == ""


@pytest.mark.parametrize(
    "tool_name",
    [
        "mcp__tracker2__get_create_form",
        "mcp__slack__list_post_drafts",
    ],
)
def test_mcp_read_verb_before_write_verb_passes(tool_name):
    result = run_tool(tool_name, {"task_id": "RND-1", "description": "Blocks RND-123"})

    assert result.returncode == 0
    assert result.stdout == ""


def run_body_file(tmp_path, body):
    body_file = tmp_path / "body.md"
    body_file.write_text(body)
    return run_tool("Bash", {"command": "gh pr create --title Fix --body-file " + str(body_file)})


def test_identifier_inside_url_passes(tmp_path):
    result = run_body_file(tmp_path, "## Related issues\n\nhttps://tracker.example/t/123/RND-123\n")

    assert result.returncode == 0
    assert result.stdout == ""


@pytest.mark.parametrize(
    "body",
    [
        "fixes RND-123 today\n",
        "https://tracker.example/t/123/RND-123\n\nfixes RND-123 today\n",
    ],
)
def test_bare_identifier_in_prose_beside_url_is_denied(tmp_path, body):
    result = run_body_file(tmp_path, body)

    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "bare identifier: RND-123" in output["permissionDecisionReason"]


@pytest.mark.parametrize(
    "command",
    [
        "gh pr create --head RND-875_local-ml-environment --base main --title Fix --body Done",
        "git push -u usrc RND-875_local-ml-environment && gh pr create --title Fix --body Done",
        "cd /src/RND-875_local && git commit -m 'Fix the parser'",
        "cure-job ask RND-875-docs-fixes 'gh pr create was denied'",
    ],
)
def test_identifier_outside_message_text_passes(command):
    result = run_tool("Bash", {"command": command})

    assert result.returncode == 0
    assert result.stdout == ""


@pytest.mark.parametrize(
    "command",
    [
        "gh pr create --head RND-875_x --title 'Track RND-123' --body Done",
        "gh pr create --head RND-875_x --title Fix --body='Blocks RND-123'",
        "gh issue comment 5 -b 'Blocks RND-123'",
        "git -C repo commit --message 'Track RND-123'",
        'git commit -m"Track RND-123"',
        "git commit -F - <<'EOF'\nTrack RND-123\nEOF",
        "gh pr create --head RND-875_x --title Fix --body \"$(cat <<'EOF'\nBlocks RND-123\nEOF\n)\"",
    ],
)
def test_identifier_in_message_text_is_denied(command):
    result = run_tool("Bash", {"command": command})

    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "bare identifier: RND-123" in output["permissionDecisionReason"]
    assert "RND-875" not in output["permissionDecisionReason"]


def test_identifier_in_body_file_is_denied_and_branch_passes(tmp_path):
    body_file = tmp_path / "body.md"
    body_file.write_text("fixes RND-123 today\n")
    result = run_tool("Bash", {"command": f"gh pr create --head RND-875_x --title Fix -F {body_file}"})

    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert "bare identifier: RND-123" in output["permissionDecisionReason"]
    assert "RND-875" not in output["permissionDecisionReason"]
