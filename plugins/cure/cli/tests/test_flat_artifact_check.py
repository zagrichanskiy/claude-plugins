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


def run_tool(tool_name, tool_input, cwd=None, hook=HOOK):
    payload = {"tool_name": tool_name, "tool_input": tool_input}
    return subprocess.run(
        ["sh", str(hook)], input=json.dumps(payload), capture_output=True, text=True, check=False, cwd=cwd, timeout=5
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


BODY = "\nCloses PR #1\nEOF\n"
CLEAN = "\nFix the parser\nEOF\n"
COMMIT = "git commit -m 'Closes PR #1'"


def assert_passes(command, cwd):
    result = run_tool("Bash", {"command": command}, cwd)

    assert (result.returncode, result.stdout) == (0, "")


def assert_denied(command, cwd, hook=HOOK):
    result = run_tool("Bash", {"command": command}, cwd, hook)

    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "bare identifier: PR #1" in output["permissionDecisionReason"]


@pytest.mark.parametrize(
    "command",
    [
        *(f"cat > a.md <<EOF{BODY}{use}" for use in (
            "git commit -m 'Fix the parser'", "git add a.md && git commit -m 'Update a.md'",
            "git add a.md && git commit -F clean", "git add a.md && git commit --amend --no-edit",
            "ls *.txt; git commit -m Fix", "git add a.md && git commit -am 'Update a.md'", 'git commit -m "<<B\nB"',
            'V=2; git commit -m "Update a.md to $V"', "cat <<B | git commit -F -\nUpdate a.md\nB\n",
            f"cat > new <<EOF{CLEAN}git commit -F new", f"cat >> a.md <<EOF{BODY}git commit -m Fix",
            "git commit -F - <<B\nFix the parser\nB\n", "git add a.md && git commit -F - <<B\nUpdate a.md\nB\n")),
        *(f"{lead}\ncat > a.md <<EOF{BODY}git commit -m Fix" for lead in (
            "# note &&", "# note |", "# note ||", "# note \\", "true |", 'echo "x" # y', "((true); true)",
            "echo $((x<<2))\necho 2")),
        f"tee a.md > /dev/null <<EOF{BODY}gh pr create --title Fix --body Done",
        f"git commit -F gone.md && cat >> led.md <<EOF{BODY}", "# don't\ngit commit -m 'PR #1 (parser)'",
        f'cat > a.md <<EOF{BODY}git add a.md && git commit -m "$(cat <<\'B\'\nUpdate a.md\nB\n)"',
        'git commit -m "Read <<EOF\nFix the parser"', 'git commit -m "Read <<EOF\nRun it -F gone\nEOF\nFix"',
        *(f"cat > {path} <<EOF{BODY}git commit -m Fix" for path in ("~/.notes/a.md", "$HOME/a.md", '"$D/a.md"')),
        f'tee -a "${{D}}"/a.md >/dev/null <<EOF{BODY}git commit -m Fix',
        f"cat > a.md <<EOF{BODY}for i in 1 2; do gh issue create --title T$i --body-file $i; done",
    ],
)
def test_a_heredoc_written_to_another_file_passes(command, tmp_path):
    (tmp_path / "clean").write_text("Fix the parser\n")
    assert_passes(command, tmp_path)


@pytest.mark.parametrize(
    "command",
    [
        f"git commit -F - <<EOF{BODY}", f"git commit <<EOF -F -{BODY}",
        f"gh pr create --title Fix --body-file - <<'EOF'{BODY}", f'git commit -m "$(cat <<EOF{BODY})"',
        'git commit -m "$(cat <<EOF\nCloses PR #1\nEOF)"',
        *(f"{write}{BODY}git commit -F new" for write in (
            "cat > new <<EOF", "cat <<EOF > new", "cat >> new <<EOF", "cat <<EOF | tee -a new",
            "cat <<EOF | sed s/a/b/ > new")),
        f"tee new <<EOF{BODY}git commit --file=new", "cat > new <<-EOF\n\tCloses PR #1\n\tEOF\ngit commit -F new",
        *(f"cat > new <<EOF{BODY}gh {use}new" for use in (
            "pr create --title Fix --body-file ", "issue comment 5 --body-file=")),
        *(f"{writer} <<EOF | git commit -F -{BODY}" for writer in ("cat", "tee a.md")),
        f"{{ cat <<EOF{BODY}}} > new; git commit -F new", f"cd D && cat > new <<EOF{BODY}cd .. && git commit -F D/new",
        *(f"cat > {path}/MERGE_MSG <<EOF{BODY}git commit --no-edit" for path in (".git", "$G")),
        f"cat > new\\\n#b <<EOF{BODY}git commit -F new#b", f"{{\ncat > /dev/stdout <<EOF{BODY}}} | git commit -F -",
        *(f"{opening}\ntee log.md <<EOF{BODY}{end}" for opening, end in (
            ("{", "} | git commit -F -"), ("(", ") | gh pr create --title Fix -F -"),
            ("{", "} > msg; git commit -F msg"), ("for i in 1; do", "done | git commit -F -"))),
        f"tee log.md <<EOF |{BODY}git commit -F -", f'cat > "$D/new" <<EOF{BODY}git commit -F "$D/new"',
        *(f"{shift}\n{COMMIT}\ncat > t <<N\n2\nN" for shift in (
            "echo $((x<<2))", "((x<<2))", "echo $((1 +\nx<<2))", "echo $[x<<2]", 'let "x<<2"', "echo ${x:1<<2}")),
        *(f"git commit -m {text}" for text in ("'Closes PR\\\n#1'", '"Closes \\\nPR #1"')),
        f"git commit -m '\ncat > a.md <<EOF{BODY}'", f"# don't\ngit commit -m '\ncat > a.md <<EOF{BODY}' # won't",
        f'git commit -m "\ncat > a.md <<EOF{BODY}"', f'gh pr create --title Fix --body "Run\ntee a.md <<EOF{BODY}done"',
        f"gh pr create --body Done --title='\ncat > a.md <<EOF{BODY}'", "gh pr create --title 'PR #1' --body '(x)'",
        f'M="\ncat > a.md <<EOF{BODY}"; git commit -m "$M"',
        *(f"echo {word}; M='\ncat > a.md <<EOF{BODY}'; git commit -m \"$M\"" for word in (
            "'\n# note &&\n'", "$'it\\'s'", "\\$'a'", "\"5\\$\" '\"'")),
        f"(# don't\nM='\ncat > a.md <<EOF{BODY}'; git commit -m \"$M\" # won't",
        *(f'M=a{gap}#b"\ncat > a.md <<EOF{BODY}"; git commit -m "$M"' for gap in ("\\ ", "\\\\\\ ", "\\\n", "\\;\\\n")),
        *(f"{line}\n{COMMIT}\nEOF" for line in (
            "# cat > a.md <<EOF", "true # cat > a.md <<EOF", 'echo "x" # see <<EOF', "echo \\x # see <<EOF",
            'echo "see <<EOF"', "echo 'see <<EOF'", 'echo "a\nb"; echo "c" # see <<EOF', 'echo "a\nsee <<EOF"',
            "cat > a.md <<'OUT' # see <<EOF\\\nOUT", 'echo "see <<EOF\nmore"', "echo 'see <<EOF\nmore'")),
    ],
)
def test_a_heredoc_that_reaches_the_message_is_denied(command, tmp_path):
    assert_denied(command, tmp_path)


@pytest.mark.parametrize("ending", ["", " &&", " |", " ||", " \\"])
@pytest.mark.parametrize(
    "line", ["# a", "true # a", "true;# a", "# cat <<X", "echo 'a # b' # a", "true \\\n# a"]
)
def test_a_comment_does_not_join_the_line_after_it(line, ending, tmp_path):
    assert_denied(f"{line}{ending}\nM='\ncat > a.md <<EOF{BODY}'\ngit commit -m \"$M\"", tmp_path)


@pytest.mark.parametrize(
    "use",
    [
        *(f"{copy}; git commit -F msg" for copy in (
            "mv new msg", "cp new msg", "cat new > msg", "envsubst < new > msg", "python3 new > msg",
            "git add new > msg", "mv n* msg", "git add n* > msg", "wc new > msg")),
        *(f"{reader} | git commit -F -" for reader in ("cat new", "cat ne*", "ls new | xargs cat")),
        f"cat > msg <<EOF{CLEAN}mv new msg; git commit -F msg",
        f"cat > msg <<EOF{CLEAN}cat new >> msg; git commit -F msg", "bash <<S\nmv new msg\nS\ngit commit -F msg",
        *(f"git commit -F {name}" for name in ("ne\\\nw", '"ne\\\nw"')),
        "cp ne\\\nw m; git commit -F m", "bash <<S\ngit commit -F ne\\\nw\nS",
        "git commit -Fnew", "git commit -aF new", "git commit --fil=new", "git commit -t new",
        'git commit -m "`cat new`"', 'git commit -m "$(cat new)"', "xargs -a new git commit -m",
        'F=new; git commit -F "$F"', 'P=n; git commit -F $P*', 'A=(-F new); git commit "${A[@]}"',
        'gh pr create --title Fix --body "$(cat new)"', "url=$(gh pr create --title Fix --body-file new)",
        'git commit -F "$(ls ne*)"', 'git commit -F "$D/n${i}w"',
        *(f"git commit -F{name}" for name in (" *w", "./n?w", "*w", " [n]ew", " n{ew,}", " n{a..f}w", " n${i%.*}w")),
        "git commit -m ok; git commit --amend -F new", "for i in w; do git commit -F ne$i; done",
        *(form.format(use) for use in ("$(cat new)", "$(<new)", "`cat new`", "\\\\$(cat new)") for form in (
            'gh pr create --title Fix --body "$(cat <<M\nNotes\n{}\nM\n)"', "git commit -F - <<M\n{}\nM\n",
            "cat <<M | git commit -F -\n{}\nM\n")),
        "cat > p.sh <<'S'\ngit commit -F ne$i\nS\nbash p.sh", 'git commit -m "$(cat <<M | sed -f new\nFix\nM\n)"',
        "cat > p.sh <<'S'\nmv n* msg\nS\nbash p.sh; git commit -F msg", "bash <<S\ngit commit -F ne$i\nS",
    ],
)
def test_a_heredoc_file_that_the_command_uses_again_is_denied(use, tmp_path):
    assert_denied(f"cat > new <<EOF{BODY}{use}", tmp_path)


@pytest.mark.parametrize(
    "use",
    ["git add new 2>/dev/null", "git add n*", "git diff --stat new", "git -C . status new", "wc -l new 2>&1",
     "ls new >/dev/null 2>&1", "test -f new", "[ -f new ]", "chmod +x new", "git commit new -m ok",
     "git commit -m 'Fix it' -- new"],
)
def test_a_heredoc_file_that_the_command_only_stages_or_inspects_passes(use, tmp_path):
    assert_passes(f"cat > new <<EOF{BODY}{use} && git commit -m Fix", tmp_path)


@pytest.mark.parametrize(
    "opening, end",
    [("<<\\EOF", "EOF"), ("<<'END-MSG'", "END-MSG"), ("<<EOF", "EOF  "), ("<<EOF", "  EOF\nCloses PR #1\nEOF")],
)
def test_a_heredoc_of_any_delimiter_form_is_denied(opening, end, tmp_path):
    body = "Fix the parser" if "\n" in end else "Closes PR #1"
    assert_denied(f"git commit -F - {opening}\n{body}\n{end}\n", tmp_path)


def test_of_two_heredocs_only_the_message_is_checked(tmp_path):
    command = "cat > a.md <<A && git commit -F - <<B\n{}\nA\n{}\nB\n"

    assert_passes(command.format("Closes PR #1", "Fix the parser"), tmp_path)
    assert_denied(command.format("Fix the parser", "Closes PR #1"), tmp_path)


@pytest.mark.parametrize(
    "opener",
    ["cat > a.md <<EOF", "python3 - <<EOF", "cat <<EOF", "cat <<EOF | grep x", "cat <<EOF | sed s/a/b/ > doc.md",
     "cat <<EOF 2>/dev/null"],
)
def test_a_heredoc_that_only_mentions_a_publishing_command_passes(opener, tmp_path):
    assert_passes(f"{opener}\ngh pr create closes PR #1\nEOF\n", tmp_path)


@pytest.mark.parametrize(
    "command",
    [
        *(f"{shell} <<S\n{COMMIT}\nS\n" for shell in (
            "bash", "/bin/bash", "ssh h bash", "source /dev/stdin", ". /dev/stdin")),
        f'eval "$(cat <<S\n{COMMIT}\nS\n)"', f'python3 - <<S\nimport os\nos.system("{COMMIT}")\nS\n',
        f"cat > w.py <<S\n{COMMIT}\nS\npython3 w.py",
        *(f"cat > {name} <<S\n{COMMIT}\nS\nbash {name}" for name in (
            '"a b"', "a\\ b", 'd/"a b"', '"$D/a b"', '"$F"', '"$D/$F"', "a{b,}", "a\\\\ b")),
        *(f"cat > w.sh <<S\n{COMMIT}\nS\n{run}" for run in (
            "if ./w.sh; then echo ok; fi", "{ ./w.sh; }", "nice ./w.sh", "sudo -u me ./w.sh", "env -u X ./w.sh",
            "timeout -k 5 60 ./w.sh", "uv run w.sh", "fish w.sh", "bash w.sh", "./w.sh", "env K=1 ./w.sh", ". ./w.sh",
            "ssh h 'bash -s' < w.sh", "chmod +x w.sh; ./w.sh", "./w*", "echo w.sh | xargs bash",
            "find . -name 'w*' -exec sh {} ';'", "bash w\\\n.sh")),
        *(f"{writer}\n{COMMIT}\nS\nbash w.sh" for writer in (
            "sudo tee w.sh <<S", "cat - > w.sh <<S", "cat 1> w.sh <<S", "LC_ALL=C cat > w.sh <<S", "cat >| w.sh <<S",
            "cat 2>/dev/null > w.sh <<S", "cat <<S |& tee w.sh", "tee w.sh <<S | cat", "dd of=w.sh <<S",
            "install /dev/stdin w.sh <<S", "{ cat > w.sh; } <<S", "( cat > w.sh ) <<S", "sudo -p '# ' tee w.sh <<S")),
        *(f"cat <<S {pipe}\n{COMMIT}\nS\n{line}bash" for pipe, line in (
            ("|", "# n\n"), ("|", "\n"), ("| # n", ""), ("|&", ""))),
        *(f"{shell} <<S\n{COMMIT}\nS\nbash w.sh" for shell in (
            "fish", "ash", "su me", "sudo -i", "sudo -u me -s", "# don't; stop\ncat > w.sh", "cd . # it's\ncat > w.sh",
            *(f"# note {end}\ncat > w.sh" for end in ("&&", "|", "||", "\\")), "true |\ncat > w.sh",
            'echo \\" |\ncat > w.sh', "echo \\\\\nbash")),
        f"cat <<S |\n{COMMIT}\nS\nbash", f"{{\ncat <<S\n{COMMIT}\nS\n}} | sh",
        'echo "see <<EOF"\ngit commit -F msg\necho "\nEOF\n"', 'echo "see <<EOF"\necho "\nEOF\n"\ngit commit -F msg',
        'echo "a\ncat <<EOF\nEOF"\ngit commit -F "my msg"\nEOF',
        *(f"{shell}\ngit commit -F msg\nS\n" for shell in ("bash <<S", "bash <(true | cat <<S)")),
        *(f"cat > w.sh <<S\ngit commit {file}\nS\nbash w.sh" for file in ("-F msg", "--file='my msg'", "-F a,b")),
        *(f"bash <<S\n# don't\ngit commit -F {name}\nS" for name in ('"my msg"', "my\\ msg")),
        f"cat > new <<EOF{BODY}bash <<S\ngit commit -F new\nS\n",
    ],
)
def test_a_script_heredoc_that_commits_is_denied(command, tmp_path):
    for name in ("msg", "my msg", "a,b"):
        (tmp_path / name).write_text("Closes PR #1\n")
    assert_denied(command, tmp_path)


def test_an_overwritten_message_file_is_judged_by_its_new_text(tmp_path):
    (tmp_path / "msg").write_text("Closes PR #1\n")
    for lead in ("", "test -d x && echo ok; ", "# note &&\n", "time ls &\n", "grep -E 'a|(b|c)' x\n"):
        assert_passes(f"{lead}cat > msg <<EOF{CLEAN}git commit -F msg", tmp_path)


@pytest.mark.parametrize(
    "command",
    [
        f"cat >> msg <<EOF{CLEAN}git commit -F msg", f"cd D && cat > msg <<EOF{CLEAN}cd .. && git commit -F msg",
        f"git commit -F msg && cat > msg <<EOF{CLEAN}", f"test -s msg || cat > msg <<EOF{CLEAN}git commit -F msg",
        *(f"test ! -s msg {join}cat > msg <<EOF{CLEAN}git commit -F msg" for join in (
            "&& ", "&&\n", "&& # n\n", "&&\n# n\n", "&&\n\n", "&& # n &&\n", "|| # n\n", "||\n\n")),
        *(f"cat > {name} <<EOF{CLEAN}git commit -F msg" for name in ('"m\\sg"', "m\\\\sg")),
        f"test '# b' &&\ncat > msg <<EOF{CLEAN}git commit -F msg",
        f"if test ! -s msg; then\ncat > msg <<EOF{CLEAN}fi\ngit commit -F msg",
        *(f"{opening}\ncat > msg <<EOF{CLEAN}{end}\ngit commit -F msg" for end, openings in (
            ("done", ("for i in $L; do", "while read l; do", "ls | while read l; do", "for f in $(ls | head); do",
                      "while ls | grep x; do", 'echo "a\n" | while read l; do', "grep z <<X | while read l; do\na\nX",
                      "ls |& while read l; do", "ls & while read l; do", "! while read l; do",
                      "time -p for i in $L; do", "time -- while read l; do", "coproc while read l; do")),
            ("fi", ("if ls | grep x; then", "time if false; then")), ("}", ("{ ls | wc;",))) for opening in openings),
        *(f"cat > msg <<EOF{CLEAN}{change}; git commit -F msg"
          for change in ("git checkout msg", "mv disk msg", "cat disk >> msg")),
    ],
)
def test_a_message_file_on_disk_is_checked_when_the_overwrite_may_not_reach_it(command, tmp_path):
    (tmp_path / "msg").write_text("Closes PR #1\n")
    assert_denied(command, tmp_path)


def test_a_large_command_gets_the_normal_check(tmp_path):
    filler = "fix the parser\n" * 10000

    assert_passes(f"cat > a.md <<EOF\n{filler}{BODY}git commit -m Fix", tmp_path)
    assert_denied(f"git commit -F - <<EOF\n{filler}{BODY}", tmp_path)
    assert_denied(f"git commit -m '{filler}Closes PR #1'", tmp_path)
    for word in ("a" * 100000, "\\" * 60000):
        assert_passes(f"echo {word} > x; cat > a.md <<EOF{BODY}git commit -m Fix", tmp_path)


def test_a_fenced_sample_heredoc_in_a_body_passes(tmp_path):
    assert_passes(f"gh pr create --title Fix --body '```\ncat > a.md <<EOF{BODY}```'", tmp_path)


@pytest.mark.parametrize("program", [None, "die;\n"])
def test_a_command_is_checked_whole_when_the_message_program_fails(program, tmp_path):
    hook = shutil.copy(HOOK, tmp_path)
    if program:
        (tmp_path / "message-text.pl").write_text(program)
    assert_denied(COMMIT, tmp_path, hook)


def test_a_command_with_an_open_quote_is_checked_whole(tmp_path):
    assert_denied("git commit -m 'Closes PR #1", tmp_path)


@pytest.mark.parametrize("url", ["https://e.x/1", "https://e.x/a_(b)"])
@pytest.mark.parametrize("gap", [" ", "\n"])
def test_a_linked_identifier_followed_by_its_name_passes(url, gap, tmp_path):
    text = f"Closes [PR #1]({url}){gap}(parser)"

    assert_passes(f"git commit -m '{text}'", tmp_path)
    assert run_tool("mcp__notes__create_page", {"content": text}).stdout == ""


@pytest.mark.parametrize(
    "text",
    ["[PR #1](https://e.x/1)", "[PR #1](https://e.x/1)\n\n(parser)", "[PR #1 fix](https://e.x/1) (parser)"],
)
def test_a_linked_identifier_without_its_name_is_denied(text, tmp_path):
    assert_denied(f"git commit -m 'Closes {text}'", tmp_path)


@pytest.mark.parametrize(
    "options",
    ["-am 'Closes PR #1'", "-qm 'Closes PR #1'", "-am'Closes PR #1'", "-Fmsg", "-aF msg", "-F=msg", "\\\n-F msg",
     "-q 'a # b' \\\n-F msg"],
)
def test_a_combined_or_glued_option_is_checked(options, tmp_path):
    (tmp_path / "msg").write_text("Closes PR #1\n")
    assert_denied(f"git commit {options}", tmp_path)
