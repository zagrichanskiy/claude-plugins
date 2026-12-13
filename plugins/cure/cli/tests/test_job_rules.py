"""The permission rules a launched job carries: what they allow, what they deny and where they come from."""
from __future__ import annotations

import json
from fnmatch import fnmatchcase

import pytest

from cure_job import worktree
from cure_job.claude import SessionStatus
from cure_job.cli import Cli
from cure_job.config import validate
from cure_job.kinds import job_rules
from tests.builders import settings_args
from tests.test_cli import Harness

BRANCH = "feature/video-core"
EXTRA = "Bash(devicectl *)"
NEEDS_INPUT = "---\nstatus: needs-input\nquestion: q\n---\n"


def matches(command: str, rules: list[str]) -> bool:
    """Whether a rule of the form ``Bash(<glob>)`` covers ``command``."""
    return any(fnmatchcase(command, rule[len("Bash("):-1]) for rule in rules if rule.startswith("Bash("))


def settings_of(argv) -> dict:
    return json.loads(argv[argv.index("--settings") + 1])


@pytest.fixture
def h(root):
    harness = Harness(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "config.json").write_text(json.dumps({"launch": {"allow-rules": [EXTRA]}}), encoding="utf-8")
    harness.cli = Cli(root=root, config_path=root / "config.json", claude=harness.claude, clock=harness.clock,
                      out=harness.lines.append)
    return harness


@pytest.mark.parametrize("command", [f"git push origin {BRANCH}", f"git push -u origin {BRANCH}",
                                     f"git -C /w/repo push origin HEAD:{BRANCH}", "gh pr create --draft",
                                     "gh api repos/a/b/pulls", "bitbake core-image-minimal", "devicectl list"])
def test_a_job_carries_the_allow_rules_its_work_needs(command):
    allow, _ = job_rules(BRANCH, [EXTRA])
    assert matches(command, allow)


@pytest.mark.parametrize("command", ["git push origin main", "git push origin other", "devicectl list",
                                     "MACHINE=x sh -c \"gh repo delete o/r\" bitbake",
                                     "source /tmp/x.sh init-build-env"])
def test_a_push_naming_only_another_ref_and_an_unconfigured_tool_match_no_allow_rule(command):
    allow, _ = job_rules(BRANCH)
    assert not matches(command, allow)


@pytest.mark.parametrize("command", ["source oe-init-build-env", ". oe-init-build-env", "kas build", "kas checkout"])
def test_the_build_environment_commands_are_allowed(command):
    allow, _ = job_rules(BRANCH)
    assert matches(command, allow)


@pytest.mark.parametrize("command", [
    f"git push --force origin {BRANCH}", f"git push -f origin {BRANCH}", f"git push origin +{BRANCH}",
    f"git push origin {BRANCH} --delete",
    f"git push origin :{BRANCH}", f"git -C /w/repo push -f origin {BRANCH}",
    "git push origin main", "git push origin master", "git push origin HEAD:main", "git push origin HEAD:release",
    "gh repo delete acme/video-core", "gh repo delete", "gh api -X DELETE repos/a/b", "gh api repos/a/b --method=DELETE",
    "gh api -X=DELETE repos/o/r", "gh api -X PATCH repos/o/r/git/refs/heads/main",
    "git push origin refs/heads/main feature/x", "git push origin heads/main", "git push --mirro origin",
    "git push --all origin", "git push --bran origin", "git push --b origin", "git -C /r push --b origin", "git push --prun origin", "git push --push-o=x origin",
    "git push -vf origin topic", "git push -qvd origin topic", "git push -o x origin topic",
    "git -c core.pager=x log", "git -C /r -c core.pager=x log", "git --config-env=a=B log",
    f"git -C /r push -o x origin {BRANCH}", "git push origin feature/x:main", "git push origin HEAD:refs/heads/master",
])
def test_no_job_rule_set_allows_a_forced_or_default_branch_push_or_a_deletion(command):
    _, deny = job_rules(BRANCH, base="release")
    assert matches(command, deny)


@pytest.mark.parametrize("command", [f"git push origin {BRANCH}", f"git push -u origin {BRANCH}",
                                     f"git push origin HEAD:{BRANCH}", "gh api repos/a/b", "gh repo view"])
def test_the_push_of_the_job_branch_and_a_plain_api_call_are_not_denied(command):
    _, deny = job_rules(BRANCH, base="release")
    assert not matches(command, deny)


def test_without_a_branch_any_push_and_a_force_with_lease_push_are_allowed():
    allow, deny = job_rules(None)
    for command in ("git push origin topic", "git push --force-with-lease origin topic"):
        assert matches(command, allow) and not matches(command, deny)
    assert matches("git push origin main", deny)


def test_a_push_of_main_is_denied_even_when_the_job_branch_is_main():
    _, deny = job_rules("main")
    assert matches("git push origin main", deny)


def test_a_branch_push_with_a_lease_is_allowed_with_the_option_before_or_after_the_ref():
    allow, deny = job_rules(BRANCH)
    for command in (f"git push --force-with-lease origin {BRANCH}", f"git push origin {BRANCH} --force-with-lease",
                    f"git -C /r push -u origin {BRANCH}"):
        assert matches(command, allow) and not matches(command, deny)


def test_a_branch_with_a_character_that_widens_a_rule_gets_no_push_rule():
    allow, _ = job_rules("a*")
    assert not matches("git push origin anything", allow)


@pytest.mark.parametrize("command", [
    "git push --force-with-lease origin develop", "git push origin refs/heads/develop", "git push origin HEAD:develop",
    "gh api -X PATCH repos/o/r/git/refs/heads/develop"])
def test_a_configured_default_branch_is_denied_as_a_push_target_and_api_ref(command):
    _, deny = job_rules(BRANCH, defaults=("develop",))
    assert matches(command, deny)


def test_a_force_with_lease_push_of_a_topic_branch_stays_allowed_without_a_job_branch():
    allow, deny = job_rules(None, defaults=("develop",))
    command = "git push --force-with-lease origin topic"
    assert matches(command, allow) and not matches(command, deny)


def test_a_default_branch_name_that_widens_a_rule_yields_no_rule():
    _, deny = job_rules(BRANCH, defaults=("bad*name",))
    assert not matches("git push origin badXname", deny)
    assert not any("bad*name" in rule for rule in deny)


@pytest.mark.parametrize("command", ["launch", "resume"])
def test_the_default_branches_of_the_session_directory_and_every_repo_reach_the_settings(h, tmp_path, command):
    worktree.git.defaults["/work/video-core"] = "develop"
    job_id = h.new(tmp_path, repos=("/work/video-core", "/work/other"))
    worktree.git.defaults["/work/other"] = "trunk"
    h.approve(job_id)
    assert h.run("launch", job_id) == 0
    argv = h.claude.started[0][3]
    if command == "resume":
        (h.root / "jobs" / job_id / "result.md").write_text(NEEDS_INPUT, encoding="utf-8")
        h.claude.statuses[job_id] = SessionStatus.IDLE
        assert h.run("resume", job_id) == 0
        argv = h.claude.resumed[0][4]
    deny = settings_of(argv)["permissions"]["deny"]
    assert matches("git push origin develop", deny) and matches("git push origin trunk", deny)


@pytest.mark.parametrize("command", ["launch", "resume"])
def test_launch_and_resume_pass_the_job_rule_set_and_the_configured_rules(h, tmp_path, command):
    job_id = h.new(tmp_path, branch=BRANCH)
    h.approve(job_id)
    assert h.run("launch", job_id) == 0
    if command == "resume":
        (h.root / "jobs" / job_id / "result.md").write_text(NEEDS_INPUT, encoding="utf-8")
        h.claude.statuses[job_id] = SessionStatus.IDLE
        assert h.run("resume", job_id) == 0
        argv = h.claude.resumed[0][4]
    else:
        argv = h.claude.started[0][3]
    assert tuple(argv[argv.index("--settings"):][:2]) == settings_args(job_id, branch=BRANCH, allow_rules=(EXTRA,))
    permissions = settings_of(argv)["permissions"]
    for rule in (f"Bash(git push * {BRANCH})", "Bash(gh pr create *)", "Bash(gh api *)", "Bash(bitbake *)", EXTRA):
        assert rule in permissions["allow"]
    assert "Bash(gh repo delete *)" in permissions["deny"]
    assert not matches(f"git push origin {BRANCH}", permissions["deny"])


def test_a_handoff_base_is_denied_as_a_push_target(h, tmp_path):
    source = tmp_path / "handoff.md"
    source.write_text(f"---\nrepos:\n  - /work/video-core\ndevice: none\nbranch: {BRANCH}\nbase: release\n---\n"
                      "## Reference\n- Not applicable: small change\n", encoding="utf-8")
    assert h.run("new", "--slug", "x", str(source)) == 0
    job_id = h.lines[0]
    h.approve(job_id)
    assert h.run("launch", job_id) == 0
    deny = settings_of(h.claude.started[0][3])["permissions"]["deny"]
    assert matches("git push origin HEAD:release", deny)


@pytest.mark.parametrize("value", [[], ["Bash(devicectl *)", "Bash(cictl *)"]])
def test_the_allow_rules_key_accepts_a_list_of_one_line_strings(value):
    config = validate({"launch": {"allow-rules": value}}, None)
    assert config.problems == () and config["launch.allow-rules"] == value


@pytest.mark.parametrize("value", ["Bash(devicectl *)", {"a": "b"}, [""], ["  "], ["Bash(a)\nBash(b)"], [1]])
def test_the_allow_rules_key_rejects_anything_but_a_list_of_non_empty_single_lines(value):
    config = validate({"launch": {"allow-rules": value}}, None)
    assert [problem.key for problem in config.problems] == ["launch.allow-rules"]
    assert config["launch.allow-rules"] == []
