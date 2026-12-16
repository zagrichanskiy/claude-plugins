"""The permission rules a launched job carries: what they allow, what they deny and where they come from."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from cure_job import worktree
from cure_job.claude import SessionStatus
from cure_job.cli import Cli
from cure_job.config import validate
from cure_job.kinds import JobDirectories, job_rules
from tests.builders import settings_args, worktree_directories
from tests.test_cli import Harness

BRANCH = "feature/video-core"
EXTRA = "Bash(devicectl *)"
NEEDS_INPUT = "---\nstatus: needs-input\nquestion: q\n---\n"


def covers(command: str, rule: str) -> bool:
    """Claude Code's Bash rule semantics: ``*`` matches any text, spaces included. A final `` *`` also matches the
    bare command when it is the rule's only ``*``, and a sole final ``:*`` is the same as `` *``. A final ``:*``
    after an earlier ``*`` is a literal prefix."""
    head = rule[:-2]
    if rule.endswith(":*"):
        if "*" in head:
            return command.startswith(head)
        rule = f"{head} *"
    if rule.endswith(" *") and "*" not in head:
        return command == head or command.startswith(f"{head} ")
    pattern = ".*".join(re.escape(part) for part in rule.split("*"))
    return re.fullmatch(pattern, command, re.DOTALL) is not None


def matches(command: str, rules: list[str]) -> bool:
    return any(covers(command, rule[len("Bash("):-1]) for rule in rules if rule.startswith("Bash("))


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
    allow, _ = job_rules(BRANCH, [EXTRA], work=("/w/repo",))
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
    f"git -C /w/repo push -f origin {BRANCH}", "git push origin :main", "git -C /w/repo push origin :master",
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


def test_without_a_branch_any_push_is_allowed_and_a_lease_push_is_denied():
    allow, deny = job_rules(None)
    assert matches("git push origin topic", allow) and not matches("git push origin topic", deny)
    assert matches("git push --force-with-lease origin topic", deny)
    assert matches("git push origin main", deny)


def test_a_push_of_main_is_denied_even_when_the_job_branch_is_main():
    _, deny = job_rules("main")
    assert matches("git push origin main", deny)


@pytest.mark.parametrize("option", ["--force-with-lease", "--force-with-lease=x:abc", "--force-if-includes"])
@pytest.mark.parametrize("template", ["git push {o} origin {b}", "git push origin {b} {o}",
                                      "git -C /r push {o} origin {b}", "git -C /r push origin {b} {o}"])
def test_a_push_with_a_lease_or_force_if_includes_is_denied_in_every_position(option, template):
    _, deny = job_rules(BRANCH, work=("/r",))
    assert matches(template.format(o=option, b=BRANCH), deny)


def test_a_plain_branch_push_with_upstream_is_allowed_and_not_denied():
    allow, deny = job_rules(BRANCH, work=("/r",))
    command = f"git -C /r push -u origin {BRANCH}"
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


def test_a_lease_push_of_a_topic_branch_is_denied_without_a_job_branch():
    _, deny = job_rules(None, defaults=("develop",))
    assert matches("git push --force-with-lease origin topic", deny)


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
    expected = settings_args(job_id, branch=BRANCH, allow_rules=(EXTRA,),
                             directories=worktree_directories(tmp_path / "home", job_id))
    assert tuple(argv[argv.index("--settings"):][:2]) == expected
    permissions = settings_of(argv)["permissions"]
    for rule in (f"Bash(git push * {BRANCH})", "Bash(gh pr create *)", "Bash(gh api *)", "Bash(bitbake *)", EXTRA):
        assert rule in permissions["allow"]
    assert "Bash(gh repo delete *)" in permissions["deny"]
    assert not matches(f"git push origin {BRANCH}", permissions["deny"])


WORK = "/w/job"
OTHER_WORK = "/w/job2"
READ = "/u/repo"
GIT_COMMANDS = ("fetch", "checkout", "switch", "branch", "add", "rm", "commit", "rebase", "cherry-pick", "restore",
                "reset --keep", "clean -f --", "status", "diff", "log", "show",
                "rev-parse", "merge-base", "range-diff")
READ_COMMANDS = ("status", "diff", "log", "show", "rev-parse", "merge-base", "range-diff")
WRITE_COMMANDS = ("fetch", "checkout", "switch", "branch", "add", "rm", "commit", "rebase", "cherry-pick", "restore",
                  "reset --keep", "clean -f --")


@pytest.mark.parametrize("command, rule, expected", [
    ("git push origin :x", "git push * :*", False),
    ("git push * :x", "git push * :*", True),
    ("git -C /r push origin :x", "git -C * push * :*", False),
    ("git push origin :x", "git push * :x", True),
    ("git push", "git push *", True),
    ("git pushx", "git push *", False),
    ("git push a b c", "git push *", True),
    ("git -C /a b/c log", "git -C * log", True),
    ("git log", "git log:*", True),
    ("git log -p", "git log:*", True),
    ("git log", "git log *", True),
    ("git -C /a log", "git -C * log *", False),
    ("git -C /a log -p", "git -C * log *", True),
    ("lsof", "ls:*", False),
    ("ls -l", "ls:*", True),
    ("git a log", "git * log:*", False),
    ("git * log -x", "git * log:*", True),
])
def test_the_matcher_follows_the_documented_rule_semantics(command, rule, expected):
    assert covers(command, rule) is expected


@pytest.mark.parametrize("command", [f"git -C {WORK} {name}{tail}" for name in GIT_COMMANDS for tail in ("", " -x")])
def test_each_git_command_is_allowed_in_the_job_directory(command):
    allow, _ = job_rules(BRANCH, work=(WORK,))
    assert matches(command, allow)


@pytest.mark.parametrize("command", [
    "git rm -r f", "git cherry-pick abc", "git restore f", "git reset --keep HEAD~1", "git clean -f -- build",
    "gh search prs --repo a/b", "gh search prs"])
def test_the_bare_forms_of_the_added_commands_are_allowed(command):
    allow, _ = job_rules(BRANCH)
    assert matches(command, allow)


@pytest.mark.parametrize("command", ["git reset --hard", "git reset --hard HEAD~1", "git clean -fd", "git clean -fdx",
                                     f"git -C {WORK} reset --hard", f"git -C {WORK} clean -fd",
                                     "git reset", "git clean -n"])
def test_a_destructive_reset_or_clean_matches_no_allow_rule(command):
    allow, _ = job_rules(BRANCH, work=(WORK,))
    assert not matches(command, allow)


@pytest.mark.parametrize("command", [
    f"git -C {WORK} -c core.pager=x log", f"git -C {OTHER_WORK} log", f"git -C {WORK}/sub log", "git -C /w log",
    f"git -C {WORK} {WORK} log", f"git -C {READ} commit"])
def test_a_git_command_with_a_config_option_or_another_directory_is_not_allowed(command):
    allow, _ = job_rules(BRANCH, work=(WORK,), read=(READ,))
    assert not matches(command, allow)


@pytest.mark.parametrize("command", [
    f"git -C {WORK} switch -c topic", f"git -C {WORK} switch -c topic --no-track origin/main",
    f"git -C {WORK} switch -c topic --track origin/topic", f"git -C {WORK} commit -c HEAD", f"git -C {WORK} log -c",
    "git -C /anywhere switch -c topic", f"git -C {WORK} switch --create topic",
    f"git -C {WORK} switch --create topic --no-track origin/main",
    f"git -C {WORK} switch --create topic --track origin/topic", f"git -C {WORK} reset --keep HEAD~1",
    f"git -C {WORK} switch --detach", "git switch --detach", "git checkout main", "git reset --keep HEAD~1"])
def test_a_switch_that_creates_a_branch_is_not_denied(command):
    _, deny = job_rules(BRANCH, work=(WORK,))
    assert not matches(command, deny)
    if WORK in command:
        allow, _ = job_rules(BRANCH, work=(WORK,))
        assert matches(command, allow)


@pytest.mark.parametrize("command", [
    f"git -C {WORK} -c core.pager=x log", f"git -C {WORK} -c core.pager log", f"git -C {OTHER_WORK} -c core.pager=x log",
    "git -C /anywhere -c core.pager=x log", f"git -C {WORK} -C /other -c a.b=c log", f"git -C {WORK} --no-pager -c a.b=c log",
    "git -c core.pager=x log", "git --config-env=a.b=C log", f"git -C {WORK} --config-env=a.b=C log"])
def test_a_config_override_after_git_c_is_denied_for_any_directory(command):
    _, deny = job_rules(BRANCH, work=(WORK,))
    assert matches(command, deny)


@pytest.mark.parametrize("directory", ["/w/a*b", "/w/a)b", "/w/a b", "/w/a'b", "/w/a$b", "w/relative", ""])
@pytest.mark.parametrize("kind", ["work", "read"])
def test_a_directory_with_an_unsafe_character_yields_no_rule(directory, kind):
    allow, deny = job_rules(BRANCH, **{kind: (directory,)})
    baseline = job_rules(BRANCH)
    assert (allow, deny) == baseline


@pytest.mark.parametrize("kind", ["work", "read"])
def test_a_config_override_given_as_a_shell_variable_is_denied_in_the_work_and_read_directories(kind):
    _, deny = job_rules(BRANCH, **{kind: (READ,)})
    assert matches(f'git -C {READ} -c "$X" fetch', deny)


@pytest.mark.parametrize("directory", ["/w/a+b", "/w/a@b", "/w/a.b", "/w/a_b-c", "/w/a:b", "/w/a=b", "/w/a,b",
                                       "/w/a%b", "/w/ф"])
def test_a_directory_with_a_safe_punctuation_character_gets_rules(directory):
    allow, _ = job_rules(BRANCH, work=(directory,))
    assert matches(f"git -C {directory} status", allow)


def test_a_repository_spelling_that_resolves_into_a_work_directory_is_not_a_read_directory(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    directories = JobDirectories(str(real), (), (str(link),))
    assert directories.work == (str(real),)
    assert directories.read == (str(link),)


@pytest.mark.parametrize("branch", [None, BRANCH])
def test_no_allow_rule_has_a_wildcard_before_the_git_subcommand_and_no_rule_ends_in_a_colon_star(branch):
    allow, deny = job_rules(BRANCH if branch else None, [EXTRA], base="release", defaults=("develop",),
                            work=(WORK, OTHER_WORK), read=(READ,))
    for rule in allow:
        words = rule[len("Bash("):-1].split()
        if words[0] == "git":
            head = words[:4] if words[1] == "-C" else words[:2]
            assert "*" not in "".join(head), rule
    assert not [rule for rule in allow + deny if rule.endswith(":*)")]


def test_the_users_checkouts_get_only_the_read_rules():
    allow, _ = job_rules(BRANCH, work=(WORK,), read=(READ,))
    for name in READ_COMMANDS:
        assert matches(f"git -C {READ} {name} -x", allow)
    assert matches(f"git -C {READ} branch --show-current", allow)
    for command in (f"git -C {READ} {name}" for name in WRITE_COMMANDS if name != "branch"):
        assert not matches(command, allow)
    for command in (f"git -C {READ} branch -D topic", f"git -C {READ} branch", f"git -C {READ} branch --show-current x",
                    f"git -C {READ} push origin {BRANCH}"):
        assert not matches(command, allow)


def test_a_push_of_a_branch_other_than_the_job_branch_in_a_job_directory_is_not_allowed():
    allow, _ = job_rules(BRANCH, work=(WORK,))
    assert matches(f"git -C {WORK} push -u origin {BRANCH}", allow)
    assert not matches(f"git -C {WORK} push origin other", allow)
    assert not matches(f"git -C {WORK} push origin :other", allow)


def launch_argv(h, job_id, command):
    h.approve(job_id)
    assert h.run("launch", job_id) == 0
    if command == "launch":
        return h.claude.started[0][3], h.claude.started[0][1]
    (h.root / "jobs" / job_id / "result.md").write_text(NEEDS_INPUT, encoding="utf-8")
    h.claude.statuses[job_id] = SessionStatus.IDLE
    assert h.run("resume", job_id) == 0
    return h.claude.resumed[0][4], h.claude.resumed[0][2]


@pytest.mark.parametrize("command", ["launch", "resume"])
@pytest.mark.parametrize("repos", [("/work/video-core",), ("/work/video-core", "/work/other")])
def test_a_worktree_job_gets_work_rules_for_its_worktrees_and_read_rules_for_the_users_checkouts(
        h, tmp_path, command, repos):
    job_id = h.new(tmp_path, repos=repos, branch=BRANCH)
    argv, cwd = launch_argv(h, job_id, command)
    worktrees = [tmp_path / "home" / "dev" / "worktrees" / Path(repo).name / job_id for repo in repos]
    assert cwd == str(worktrees[0])
    permissions = settings_of(argv)["permissions"]
    for path in worktrees:
        assert matches(f"git -C {path} commit -m x", permissions["allow"])
        assert matches(f"git -C {path} push origin {BRANCH}", permissions["allow"])
        assert matches(f"git -C {path} -c core.pager=x log", permissions["deny"])
        assert not matches(f"git -C {path} -c core.pager=x log", permissions["allow"])
        assert not matches(f"git -C {path} switch -c topic", permissions["deny"])
    for repo in repos:
        assert matches(f"git -C {repo} log", permissions["allow"])
        assert not matches(f"git -C {repo} commit -m x", permissions["allow"])
        assert not matches(f"git -C {repo} push origin {BRANCH}", permissions["allow"])
        assert matches(f'git -C {repo} -c "$X" fetch', permissions["deny"])
    assert not matches("git -C /elsewhere log", permissions["allow"])
    assert not [rule for rule in permissions["allow"] + permissions["deny"] if rule.endswith(":*)")]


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


@pytest.mark.parametrize("command", [
    "git reset --keep --hard HEAD~1", f"git -C {WORK} reset --keep --hard HEAD~1", "git reset --keep --merge HEAD",
    "git reset --keep HEAD --har", f"git -C {WORK} switch --discard-changes main", "git switch -f main",
    "git switch main --force", f"git -C {WORK} switch -C topic", "git checkout -f main", "git checkout main -f",
    "git checkout --force main", "git checkout -B topic", f"git -C {WORK} checkout -B topic", "git reset --hard",
    "git reset --merge"])
def test_a_discarding_option_in_any_position_is_denied(command):
    _, deny = job_rules(BRANCH, work=(WORK,))
    assert matches(command, deny)


@pytest.mark.parametrize("command", [
    "git reset --keep HEAD~1", f"git -C {WORK} switch --create topic --no-track origin/main", "git switch --detach",
    "git switch -c topic", "git checkout main", "git checkout -b topic"])
def test_a_safe_reset_or_switch_is_not_denied(command):
    _, deny = job_rules(BRANCH, work=(WORK,))
    assert not matches(command, deny)


@pytest.mark.parametrize("command", [
    "git checkout -qf x", "git checkout -qmf x", "git checkout -mqf x", "git checkout -dB x", "git checkout -lpB x",
    "git checkout -pdf x", "git switch -qf x", "git switch -mdC x", "git switch -dmf x", "git checkout x -pqf",
    "git switch x -qC"])
@pytest.mark.parametrize("prefix", ["git", f"git -C {WORK}"])
def test_a_discarding_short_option_grouped_after_companion_letters_is_denied(prefix, command):
    _, deny = job_rules(BRANCH, work=(WORK,))
    assert matches(command.replace("git", prefix, 1), deny)


@pytest.mark.parametrize("command", [
    "checkout -b feature", "checkout main", "switch --create x", "switch -c x", "switch --detach",
    "reset --keep HEAD~1"])
@pytest.mark.parametrize("prefix", ["git", f"git -C {WORK}"])
def test_a_branch_creating_checkout_or_switch_and_a_keep_reset_stay_allowed(prefix, command):
    _, deny = job_rules(BRANCH, work=(WORK,))
    assert not matches(f"{prefix} {command}", deny)


def test_the_branch_operation_matches_no_c_deny_of_any_version():
    assert not covers(f"git -C {WORK} switch --create topic --no-track origin/main", "git -C * -c *")


MERGE_BASES = ("main", "master", "release", "develop")


@pytest.mark.parametrize("name", MERGE_BASES)
@pytest.mark.parametrize("prefix", ["git", f"git -C {WORK}"])
def test_a_merge_of_the_origin_base_or_default_branch_is_allowed_plain_and_in_the_job_directory(name, prefix):
    allow, _ = job_rules(BRANCH, work=(WORK,), base="release", defaults=("develop",))
    assert matches(f"{prefix} merge --no-edit origin/{name}", allow)


@pytest.mark.parametrize("command", [
    "git merge --no-edit origin/other", "git merge --no-edit other", "git merge origin/main",
    "git merge --no-edit origin/main origin/other", f"git -C {OTHER_WORK} merge --no-edit origin/main",
    f"git -C {READ} merge --no-edit origin/main", "git merge --no-edit origin/main --strategy=ours",
    "git merge --squash origin/main"])
def test_any_other_merge_form_is_not_allowed(command):
    allow, _ = job_rules(BRANCH, work=(WORK,), read=(READ,), base="release", defaults=("develop",))
    assert not matches(command, allow)


def test_a_base_name_that_widens_a_rule_yields_no_merge_rule():
    allow, _ = job_rules(BRANCH, base="a*")
    assert not matches("git merge --no-edit origin/anything", allow)


def test_the_work_session_may_run_review_log_with_any_arguments(h, tmp_path):
    job_id = h.new(tmp_path, branch=BRANCH)
    h.approve(job_id)
    assert h.run("launch", job_id) == 0
    allow = settings_of(h.claude.started[0][3])["permissions"]["allow"]
    assert any(rule.startswith("Bash(") and rule.endswith("/bin/cure-job review-log *)") for rule in allow)
