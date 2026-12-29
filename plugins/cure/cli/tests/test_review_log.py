from __future__ import annotations

import json
import os
import stat

import pytest

from cure_job.errors import ReviewLogError
from cure_job.review_log import LogKey, ReviewLog
from tests.builders import NOW
from tests.fakes import FakeClock
from tests.test_cli import Harness
from tests.test_worktrees import git, make_repo

REPO = "acme/video-core"
A, B, C, D = "aaaaaaa", "bbbbbbb", "ccccccc", "ddddddd"
JOB = "260101-0000-x"


def unused(ancestor, commit):
    pytest.fail("ancestry was asked")


@pytest.fixture(autouse=True)
def fake_git():
    """These tests run real git."""


@pytest.fixture
def h(root):
    return Harness(root)


@pytest.fixture
def log(root):
    return ReviewLog(root, LogKey(REPO, branch="feat/x"), FakeClock(NOW))


@pytest.fixture
def pr_log(root):
    return ReviewLog(root, LogKey(REPO, pr=7), FakeClock(NOW))


def report(tmp_path, name="rep.md", text="findings"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def events(log):
    return [json.loads(line) for line in (log.dir / "log.jsonl").read_text(encoding="utf-8").splitlines()]


def status(h, *selector, flags=()):
    h.lines.clear()
    code = h.run("review-log", "status", "--repo", REPO, *selector, "--json", *flags)
    return code, json.loads(h.lines[0])


def test_init_creates_the_log_under_the_state_root_with_format_1(log, root):
    log.init(2)
    assert log.dir == root / "reviews" / "acme" / "video-core" / "branch-feat%2Fx"
    assert events(log)[0]["event"] == "init" and events(log)[0]["format"] == 1 and events(log)[0]["limit"] == 2


def test_init_caps_the_limit_at_three(log):
    assert log.init(9).limit == 3


def test_init_of_an_existing_log_keeps_its_first_limit(log):
    log.init(2)
    assert log.init(3).limit == 2
    assert len(events(log)) == 1


def test_a_branch_log_directory_percent_encodes_the_branch(root):
    assert ReviewLog(root, LogKey(REPO, branch="feat/x y")).dir.name == "branch-feat%2Fx%20y"


def test_directories_are_private_and_files_are_owner_only(log, tmp_path):
    log.init(2)
    log.record_round(JOB, A, B, {"reviewer": report(tmp_path)})
    for directory in (log.dir, log.dir.parent, log.dir.parent.parent):
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    for name in ("log.jsonl", "r1-reviewer.md"):
        assert stat.S_IMODE((log.dir / name).stat().st_mode) == 0o600


def test_a_round_is_numbered_and_its_reports_are_copied(log, tmp_path):
    log.init(3)
    assert log.record_round(JOB, A, B, {"reviewer": report(tmp_path, text="one"), "qa": report(tmp_path, "q.md")}) == 1
    assert log.record_round(JOB, B, C, {}) == 2
    assert (log.dir / "r1-reviewer.md").read_text(encoding="utf-8") == "one"
    assert (log.dir / "r1-qa.md").exists()
    assert log.state().rounds_used == 2


def test_a_repeat_of_the_same_job_base_and_through_adds_nothing(log):
    log.init(3)
    assert log.record_round(JOB, A, B, {}) == log.record_round(JOB, A, B, {}) == 1
    assert len(events(log)) == 2


def test_a_round_after_the_budget_is_spent_is_refused(log):
    log.init(1)
    log.record_round(JOB, A, B, {})
    with pytest.raises(ReviewLogError, match="review budget spent"):
        log.record_round(JOB, B, C, {})
    assert log.state().rounds_used == 1


def test_a_repeat_of_the_last_round_is_accepted_when_the_budget_is_spent(log):
    log.init(1)
    log.record_round(JOB, A, B, {})
    assert log.record_round(JOB, A, B, {}) == 1


def test_a_round_with_a_malformed_commit_or_agent_is_refused(log, tmp_path):
    log.init(3)
    with pytest.raises(ReviewLogError, match="invalid commit"):
        log.record_round(JOB, "XYZ", B, {})
    with pytest.raises(ReviewLogError, match="invalid agent"):
        log.record_round(JOB, A, B, {"../x": report(tmp_path)})


def test_a_write_on_a_missing_branch_log_says_to_run_init_first(log):
    with pytest.raises(ReviewLogError, match="run init first"):
        log.record_round(JOB, A, B, {})


def test_a_write_on_a_missing_pull_request_log_says_to_run_adopt_first(pr_log):
    with pytest.raises(ReviewLogError, match="run adopt first"):
        pr_log.record_round(JOB, A, B, {})


def test_pushed_marks_the_round_through_the_commit_and_every_earlier_round(log):
    log.init(3)
    for base, through in ((A, B), (B, C), (C, D)):
        log.record_round(JOB, base, through, {})
    log.mark_pushed(C, unused)
    state = log.state()
    assert (state.pushed, state.last_pushed_through, state.last_through) == (2, C, D)


def test_pushed_of_a_descendant_marks_the_last_round(log):
    log.init(3)
    log.record_round(JOB, A, B, {})
    log.record_round(JOB, B, C, {})
    asked = []
    log.mark_pushed(D, lambda *pair: asked.append(pair) or True)
    assert asked == [(C, D)]
    assert {key: value for key, value in events(log)[-1].items() if key != "at"} == {"event": "pushed", "through": C}
    assert (log.state().pushed, log.state().last_pushed_through) == (2, C)


def test_pushed_of_a_commit_that_does_not_descend_from_the_last_round_is_an_error(log):
    log.init(3)
    log.record_round(JOB, A, B, {})
    with pytest.raises(ReviewLogError, match=f"does not descend from {B}"):
        log.mark_pushed(D, lambda *_: False)
    assert log.state().pushed == 0


def test_pushed_without_a_round_is_an_error(log):
    log.init(3)
    with pytest.raises(ReviewLogError, match="no round is logged"):
        log.mark_pushed(B, unused)


def test_a_second_push_after_the_same_round_appends_nothing(log):
    log.init(3)
    log.record_round(JOB, A, B, {})
    log.mark_pushed(C, lambda *_: True)
    log.mark_pushed(D, lambda *_: True)
    assert [e["event"] for e in events(log)].count("pushed") == 1


def test_a_round_after_a_descendant_push_keeps_its_number_and_can_be_pushed(log):
    log.init(3)
    log.record_round(JOB, A, B, {})
    log.mark_pushed(C, lambda *_: True)
    assert log.record_round(JOB, B, D, {}) == 2
    assert log.state().pushed == 1
    log.mark_pushed(D, unused)
    assert log.state().last_pushed_through == D


@pytest.mark.parametrize("extra", [{}, {"commit": C}])
def test_a_pushed_event_with_or_without_a_commit_is_read(log, extra):
    log.init(3)
    log.record_round(JOB, A, B, {})
    with open(log.dir / "log.jsonl", "a", encoding="utf-8") as sink:
        sink.write(json.dumps({"event": "pushed", "through": B, **extra, "at": "2026-01-01T00:00:00Z"}) + "\n")
    assert log.state().last_pushed_through == B


def test_a_repeated_pushed_appends_nothing(log):
    log.init(3)
    log.record_round(JOB, A, B, {})
    log.mark_pushed(B, unused)
    log.mark_pushed(B, unused)
    assert [e["event"] for e in events(log)].count("pushed") == 1


def test_decide_numbers_rows_and_an_identical_row_returns_the_same_id(log):
    log.init(2)
    assert log.decide("ctx", "one") == "D1"
    assert log.decide("ctx", "two") == "D2"
    assert log.decide("ctx", "one") == "D1"
    assert len(log.state().decisions) == 2


def test_decide_supersedes_an_existing_row_only(log):
    log.init(2)
    log.decide("ctx", "one")
    assert log.decide("ctx", "two", "D1") == "D2"
    with pytest.raises(ReviewLogError, match="no decision row D9"):
        log.decide("ctx", "three", "D9")


def test_decide_refuses_an_empty_or_multi_line_text(log):
    log.init(2)
    for context, decision in (("", "x"), ("x", "a\nb")):
        with pytest.raises(ReviewLogError):
            log.decide(context, decision)


def test_a_grant_raises_the_limit_once_per_distinct_source(log):
    log.init(2)
    assert log.grant(1, "user: more") is True
    assert log.grant(1, "user: more") is False
    assert log.state().limit == 3
    assert log.grant(1, "user: again") is True
    assert log.state().limit == 4


def test_a_grant_lets_a_spent_log_take_another_round(log):
    log.init(1)
    log.record_round(JOB, A, B, {})
    log.grant(1, "q")
    assert log.record_round(JOB, B, C, {}) == 2


def test_open_findings_stores_the_file_and_the_round_it_followed(log, tmp_path):
    log.init(2)
    log.record_round(JOB, A, B, {})
    assert log.record_open_findings(report(tmp_path, text="left")) == log.dir / "open-findings.md"
    assert (log.dir / "open-findings.md").read_text(encoding="utf-8") == "left"
    assert log.state().open_findings_after == 1


def test_attach_pr_moves_a_branch_log_to_the_pull_request_key(root, tmp_path):
    branch = ReviewLog(root, LogKey(REPO, branch="feat/x"))
    branch.init(2)
    branch.record_round(JOB, A, B, {"reviewer": report(tmp_path)})
    target = branch.attach_pr(9)
    assert target.dir.name == "pr-9" and not branch.dir.exists()
    assert target.state().rounds_used == 1 and (target.dir / "r1-reviewer.md").exists()


def test_a_repeated_attach_pr_is_a_no_op(root):
    branch = ReviewLog(root, LogKey(REPO, branch="feat/x"))
    branch.init(2)
    first = branch.attach_pr(9)
    assert branch.attach_pr(9).dir == first.dir and first.state().rounds_used == 0


def test_attach_pr_onto_an_existing_pull_request_log_is_refused(root):
    branch = ReviewLog(root, LogKey(REPO, branch="feat/x"))
    branch.init(2)
    ReviewLog(root, LogKey(REPO, pr=9)).adopt(2)
    with pytest.raises(ReviewLogError, match="exists already"):
        branch.attach_pr(9)
    assert branch.dir.exists()


def test_a_closed_log_refuses_every_later_write(log, tmp_path):
    log.init(2)
    log.close()
    log.close()
    for write in (lambda: log.record_round(JOB, A, B, {}), lambda: log.decide("c", "d"),
                  lambda: log.grant(1, "s"), lambda: log.record_open_findings(report(tmp_path)),
                  lambda: log.mark_pushed(B, unused)):
        with pytest.raises(ReviewLogError, match="closed"):
            write()
    assert [e["event"] for e in events(log)].count("closed") == 1


@pytest.mark.parametrize("line, message", [
    ('{"event":"init","format":2,"limit":2}', "invalid review log event"),
    ('{"event":"init","format":1,"limit":2}\n{"event":"bogus"}', "unknown event"),
    ('{"event":"round","k":1}', "invalid review log event"),
])
def test_an_unknown_event_or_format_is_an_error(log, line, message):
    log.dir.mkdir(parents=True)
    (log.dir / "log.jsonl").write_text(line + "\n", encoding="utf-8")
    with pytest.raises(Exception, match=message):
        log.state()


def test_state_of_an_absent_log_is_none(log):
    assert log.state() is None


@pytest.mark.parametrize("repo, pr, branch", [("noslash", 1, None), (REPO, None, None), (REPO, 1, "b"), (REPO, 0, None)])
def test_a_key_must_name_one_repository_and_one_pull_request_or_branch(repo, pr, branch):
    with pytest.raises(ReviewLogError):
        LogKey(repo, pr, branch)


def test_status_of_an_absent_log_is_open_unless_the_pull_request_is_expected_to_have_one(h):
    code, data = status(h, "--pr", "7")
    assert (code, data["state"], data["rounds_used"], data["limit"]) == (0, "absent", 0, None)
    code, data = status(h, "--pr", "7", flags=("--expect-existing",))
    assert (code, data["state"], data["spent"]) == (4, "missing", True)


def test_status_exit_codes_follow_open_spent_and_closed(h, tmp_path):
    assert h.run("review-log", "init", "--repo", REPO, "--branch", "b", "--limit", "1") == 0
    assert status(h, "--branch", "b")[0] == 0
    assert h.run("review-log", "round", "--repo", REPO, "--branch", "b", "--job", JOB, "--base", A,
                 "--through", B) == 0
    code, data = status(h, "--branch", "b")
    assert (code, data["state"], data["spent"]) == (3, "spent", True)
    assert h.run("review-log", "close", "--repo", REPO, "--branch", "b") == 0
    assert status(h, "--branch", "b")[0] == 5


def test_status_json_carries_every_key_and_the_decisions(h, tmp_path):
    h.run("review-log", "init", "--repo", REPO, "--branch", "b", "--limit", "3")
    h.run("review-log", "round", "--repo", REPO, "--branch", "b", "--job", JOB, "--base", A, "--through", B)
    h.run("review-log", "pushed", "--repo", REPO, "--branch", "b", "--through", B)
    h.lines.clear()
    assert h.run("review-log", "decide", "--repo", REPO, "--branch", "b", "--context", "c", "--decision", "d") == 0
    assert h.lines == ["D1"]
    h.run("review-log", "open-findings", "--repo", REPO, "--branch", "b", "--file", str(report(tmp_path)))
    code, data = status(h, "--branch", "b")
    assert set(data) == {"key", "state", "limit", "rounds_used", "spent", "last_through", "last_pushed_through",
                         "open_findings", "open_findings_after_round", "dir", "decisions"}
    assert (data["last_through"], data["last_pushed_through"], data["open_findings_after_round"]) == (B, B, 1)
    assert data["decisions"] == [{"id": "D1", "context": "c", "decision": "d", "supersedes": None}]
    assert data["open_findings"].endswith("open-findings.md") and data["dir"].endswith("branch-b")


def test_status_shows_no_open_findings_of_a_stop_that_later_rounds_superseded(h, log, tmp_path):
    log.init(1)
    log.record_round(JOB, A, B, {})
    log.record_open_findings(report(tmp_path))
    log.grant(2, "s")
    assert status(h, "--branch", "feat/x")[1]["open_findings_after_round"] == 1
    log.record_round(JOB, B, C, {})
    log.record_round(JOB, C, D, {})
    data = status(h, "--branch", "feat/x")[1]
    assert (data["open_findings"], data["open_findings_after_round"]) == (None, None)


def test_a_refused_round_through_the_command_line_exits_one(h, capsys):
    h.run("review-log", "init", "--repo", REPO, "--branch", "b", "--limit", "1")
    args = ("review-log", "round", "--repo", REPO, "--branch", "b", "--job", JOB, "--base", A)
    assert h.run(*args, "--through", B) == 0
    assert h.run(*args, "--through", C) == 1
    assert "review budget spent" in capsys.readouterr().err


def test_attach_pr_through_the_command_line_prints_the_new_directory(h):
    h.run("review-log", "init", "--repo", REPO, "--branch", "b", "--limit", "2")
    h.lines.clear()
    assert h.run("review-log", "attach-pr", "--repo", REPO, "--branch", "b", "--pr", "4") == 0
    assert h.lines[0].endswith("pr-4")
    assert status(h, "--pr", "4")[1]["state"] == "open"


def test_the_log_file_is_append_only(log):
    log.init(3)
    before = (log.dir / "log.jsonl").read_bytes()
    log.record_round(JOB, A, B, {})
    assert (log.dir / "log.jsonl").read_bytes().startswith(before)
    assert os.stat(log.dir / "log.jsonl").st_size > len(before)


def test_init_of_a_pull_request_key_is_refused(pr_log):
    with pytest.raises(ReviewLogError, match="init creates a branch log; adopt the log of an open pull request"):
        pr_log.init(2)
    assert pr_log.state() is None


def test_adopt_of_a_branch_key_is_refused(log):
    with pytest.raises(ReviewLogError, match="adopt creates the log of a pull request"):
        log.adopt(2)


def test_adopt_creates_a_spent_log_whose_rounds_used_equal_its_limit(pr_log):
    state = pr_log.adopt(2)
    assert (state.limit, state.rounds_used, state.spent, state.rounds) == (2, 2, True, [])
    assert pr_log.dir.name == "pr-7"


def test_adopt_defaults_to_and_caps_the_limit_at_three(root):
    assert ReviewLog(root, LogKey(REPO, pr=1)).adopt().limit == 3
    assert ReviewLog(root, LogKey(REPO, pr=2)).adopt(9).limit == 3


def test_adopt_writes_one_adopt_event_with_format_and_limit(pr_log):
    pr_log.adopt(5)
    first = events(pr_log)
    assert len(first) == 1
    assert (first[0]["event"], first[0]["format"], first[0]["limit"]) == ("adopt", 1, 3)


def test_adopt_is_idempotent_and_keeps_the_first_limit(pr_log):
    pr_log.adopt(2)
    assert pr_log.adopt(3).limit == 2
    assert len(events(pr_log)) == 1


def test_adopt_below_one_is_refused(pr_log):
    with pytest.raises(ReviewLogError, match="below 1"):
        pr_log.adopt(0)


def test_a_round_after_adopt_is_refused_until_a_grant(pr_log):
    pr_log.adopt(3)
    with pytest.raises(ReviewLogError, match="review budget spent: 3 of 3"):
        pr_log.record_round(JOB, A, B, {})
    assert pr_log.grant(1, "user: one more") is True
    assert pr_log.state().spent is False


def test_the_round_after_adopt_and_a_grant_is_numbered_after_the_adopted_rounds(pr_log, tmp_path):
    pr_log.adopt(2)
    pr_log.grant(1, "q")
    assert pr_log.record_round(JOB, A, B, {"reviewer": report(tmp_path)}) == 3
    assert (pr_log.dir / "r3-reviewer.md").exists()
    state = pr_log.state()
    assert [r.k for r in state.rounds] == [3] and state.rounds_used == 3 and state.spent is True


def test_pushed_after_adopt_and_a_grant_works_by_position(pr_log):
    pr_log.adopt(2)
    pr_log.grant(2, "q")
    pr_log.record_round(JOB, A, B, {})
    pr_log.record_round(JOB, B, C, {})
    pr_log.mark_pushed(B, unused)
    state = pr_log.state()
    assert (state.pushed, state.last_pushed_through, state.last_through) == (1, B, C)
    pr_log.mark_pushed(C, unused)
    assert pr_log.state().pushed == 2


def test_open_findings_after_adopt_and_a_round_records_the_total_rounds_used(pr_log, tmp_path):
    pr_log.adopt(2)
    pr_log.grant(1, "q")
    pr_log.record_round(JOB, A, B, {})
    pr_log.record_open_findings(report(tmp_path))
    assert pr_log.state().open_findings_after == 3


def test_attach_pr_with_neither_log_returns_none_and_creates_nothing(root):
    branch = ReviewLog(root, LogKey(REPO, branch="feat/x"))
    assert branch.attach_pr(9) is None
    assert not (root / "reviews" / "acme" / "video-core" / "pr-9").exists()


def test_attach_pr_with_only_the_pull_request_log_returns_it(root):
    adopted = ReviewLog(root, LogKey(REPO, pr=9))
    adopted.adopt(2)
    assert ReviewLog(root, LogKey(REPO, branch="feat/x")).attach_pr(9).dir == adopted.dir


def test_init_of_a_pull_request_key_through_the_command_line_exits_two(h):
    with pytest.raises(SystemExit) as raised:
        h.run("review-log", "init", "--repo", REPO, "--pr", "7", "--limit", "2")
    assert raised.value.code == 2
    assert status(h, "--pr", "7")[1]["state"] == "absent"


def test_adopt_through_the_command_line_uses_the_default_limit_three(h):
    h.lines.clear()
    assert h.run("review-log", "adopt", "--repo", REPO, "--pr", "7") == 0
    assert h.lines == ["limit: 3; rounds used: 3"]
    code, data = status(h, "--pr", "7")
    assert (code, data["state"], data["limit"], data["rounds_used"]) == (3, "spent", 3, 3)


def test_adopt_through_the_command_line_takes_an_explicit_limit_and_is_idempotent(h):
    assert h.run("review-log", "adopt", "--repo", REPO, "--pr", "7", "--limit", "2") == 0
    h.lines.clear()
    assert h.run("review-log", "adopt", "--repo", REPO, "--pr", "7", "--limit", "3") == 0
    assert h.lines == ["limit: 2; rounds used: 2"]


def test_a_round_on_an_adopted_log_through_the_command_line_needs_a_grant(h, capsys):
    h.run("review-log", "adopt", "--repo", REPO, "--pr", "7")
    args = ("review-log", "round", "--repo", REPO, "--pr", "7", "--job", JOB, "--base", A, "--through", B)
    assert h.run(*args) == 1
    assert "review budget spent" in capsys.readouterr().err
    assert h.run("review-log", "grant", "--repo", REPO, "--pr", "7", "--rounds", "1", "--source", "q") == 0
    h.lines.clear()
    assert h.run(*args) == 0
    assert h.lines == ["round 4"]


def test_a_write_on_a_missing_pull_request_log_through_the_command_line_says_adopt(h, capsys):
    assert h.run("review-log", "close", "--repo", REPO, "--pr", "7") == 1
    assert "run adopt first" in capsys.readouterr().err


def test_attach_pr_with_neither_log_through_the_command_line_exits_zero_with_a_message(h):
    h.lines.clear()
    assert h.run("review-log", "attach-pr", "--repo", REPO, "--branch", "b", "--pr", "4") == 0
    assert h.lines == [f"{REPO} branch-b: no branch or pull request log; nothing attached"]


@pytest.fixture
def parent(root, tmp_path):
    adopted = ReviewLog(root, LogKey(REPO, pr=7), FakeClock(NOW))
    adopted.adopt(2)
    adopted.grant(1, "user: one more")
    adopted.record_round(JOB, A, B, {"reviewer": report(tmp_path, text="one"), "qa": report(tmp_path, "q.md")})
    adopted.decide("ctx", "keep")
    adopted.record_open_findings(report(tmp_path, "o.md", text="left"))
    return adopted


@pytest.fixture
def part(root):
    return ReviewLog(root, LogKey(REPO, branch="part/one"), FakeClock(NOW))


def test_a_fork_has_the_status_of_its_parent(parent, part):
    forked = part.fork(parent)
    original = parent.state()
    assert (forked.limit, forked.rounds_used, forked.spent) == (original.limit, original.rounds_used, original.spent)
    assert (forked.limit, forked.rounds_used) == (3, 3)
    assert forked.decisions == original.decisions and len(forked.decisions) == 1
    assert forked.open_findings_after == original.open_findings_after


def test_a_fork_copies_the_log_byte_for_byte_and_every_report(parent, part):
    part.fork(parent)
    assert (part.dir / "log.jsonl").read_bytes() == (parent.dir / "log.jsonl").read_bytes()
    assert (part.dir / "r3-reviewer.md").read_text(encoding="utf-8") == "one"
    assert (part.dir / "r3-qa.md").exists()
    assert (part.dir / "open-findings.md").read_text(encoding="utf-8") == "left"
    assert sorted(p.name for p in part.dir.iterdir()) == sorted(p.name for p in parent.dir.iterdir())


def test_a_fork_does_not_change_its_parent(parent, part):
    before = {p.name: p.read_bytes() for p in parent.dir.iterdir()}
    part.fork(parent)
    assert {p.name: p.read_bytes() for p in parent.dir.iterdir()} == before


def test_a_fork_can_take_a_round_only_after_its_own_grant(parent, part):
    part.fork(parent)
    with pytest.raises(ReviewLogError, match="review budget spent"):
        part.record_round(JOB, B, C, {})
    assert parent.state().rounds_used == 3


def test_a_fork_of_a_branch_log_parent_copies_its_rounds(root, part, tmp_path):
    source = ReviewLog(root, LogKey(REPO, branch="feat/x"), FakeClock(NOW))
    source.init(2)
    source.record_round(JOB, A, B, {"reviewer": report(tmp_path)})
    state = part.fork(source)
    assert (state.limit, state.rounds_used, state.spent) == (2, 1, False)
    assert (part.dir / "r1-reviewer.md").exists()


def test_a_repeated_fork_is_a_no_op(parent, part):
    first = part.fork(parent)
    before = {p.name: p.read_bytes() for p in part.dir.iterdir()}
    assert part.fork(parent) == first
    assert {p.name: p.read_bytes() for p in part.dir.iterdir()} == before


def test_a_fork_after_the_parent_gained_an_event_is_refused(parent, part):
    part.fork(parent)
    parent.decide("ctx2", "another")
    before = (part.dir / "log.jsonl").read_bytes()
    with pytest.raises(ReviewLogError, match="a log exists already; .* was not forked"):
        part.fork(parent)
    assert (part.dir / "log.jsonl").read_bytes() == before


def test_a_fork_onto_an_unrelated_existing_log_is_refused(parent, part):
    part.init(1)
    with pytest.raises(ReviewLogError, match="a log exists already"):
        part.fork(parent)
    assert part.state().limit == 1


def test_a_fork_of_a_missing_pull_request_parent_says_the_parent_cannot_be_forked(root, part):
    with pytest.raises(ReviewLogError, match=f"^{REPO} pr-8: the parent has no review log and cannot be forked$"):
        part.fork(ReviewLog(root, LogKey(REPO, pr=8)))
    assert not part.dir.exists()


def test_a_fork_of_a_missing_branch_parent_says_the_parent_cannot_be_forked(root, part):
    with pytest.raises(ReviewLogError, match=f"^{REPO} branch-nope: the parent has no review log and cannot be forked$"):
        part.fork(ReviewLog(root, LogKey(REPO, branch="nope")))
    assert not part.dir.exists()


def test_a_fork_of_a_closed_parent_is_refused(parent, part):
    parent.close()
    with pytest.raises(ReviewLogError, match="the review log is closed"):
        part.fork(parent)
    assert not part.dir.exists()


def test_a_fork_into_a_pull_request_key_is_refused(root, parent):
    with pytest.raises(ReviewLogError, match="a fork creates a branch log"):
        ReviewLog(root, LogKey(REPO, pr=9)).fork(parent)


def test_a_fork_into_another_repository_is_refused(root, parent):
    other = ReviewLog(root, LogKey("acme/other", branch="part/one"))
    with pytest.raises(ReviewLogError, match="a fork creates a branch log"):
        other.fork(parent)
    assert not other.dir.exists()


def test_a_fork_leaves_no_temporary_directory(parent, part):
    part.fork(parent)
    assert sorted(p.name for p in part.dir.parent.iterdir()) == sorted(["pr-7", part.dir.name])


def test_a_refused_fork_leaves_no_temporary_directory(parent, part):
    part.init(1)
    with pytest.raises(ReviewLogError):
        part.fork(parent)
    assert sorted(p.name for p in part.dir.parent.iterdir()) == sorted(["pr-7", part.dir.name])


def test_a_failed_copy_leaves_no_temporary_directory(parent, part, monkeypatch):
    def broken(self, source, target):
        raise OSError("disk full")

    monkeypatch.setattr(ReviewLog, "_copy", broken)
    with pytest.raises(Exception, match="disk full"):
        part.fork(parent)
    assert not part.dir.exists()
    assert [p.name for p in part.dir.parent.iterdir()] == ["pr-7"]


def adopt_parent(h, tmp_path):
    h.run("review-log", "adopt", "--repo", REPO, "--pr", "7", "--limit", "2")
    h.run("review-log", "grant", "--repo", REPO, "--pr", "7", "--rounds", "1", "--source", "q")
    h.run("review-log", "round", "--repo", REPO, "--pr", "7", "--job", JOB, "--base", A, "--through", B,
          "--report", f"reviewer={report(tmp_path)}")


def test_fork_from_a_pull_request_through_the_command_line_prints_limit_and_rounds_used(h, tmp_path):
    adopt_parent(h, tmp_path)
    h.lines.clear()
    assert h.run("review-log", "fork", "--repo", REPO, "--from-pr", "7", "--branch", "part/one") == 0
    assert h.lines == ["limit: 3; rounds used: 3"]
    code, data = status(h, "--branch", "part/one")
    assert (code, data["state"], data["limit"], data["rounds_used"]) == (3, "spent", 3, 3)


def test_fork_from_a_branch_through_the_command_line_and_a_repeat_print_the_same(h):
    h.run("review-log", "init", "--repo", REPO, "--branch", "feat/x", "--limit", "2")
    h.lines.clear()
    args = ("review-log", "fork", "--repo", REPO, "--from-branch", "feat/x", "--branch", "part/one")
    assert h.run(*args) == 0
    assert h.run(*args) == 0
    assert h.lines == ["limit: 2; rounds used: 0"] * 2


def test_fork_through_the_command_line_exits_one_for_a_missing_parent(h, capsys):
    assert h.run("review-log", "fork", "--repo", REPO, "--from-pr", "7", "--branch", "part/one") == 1
    err = capsys.readouterr().err
    assert "the parent has no review log and cannot be forked" in err
    assert "init" not in err and "adopt" not in err


def test_fork_through_the_command_line_exits_one_for_a_closed_parent(h, capsys):
    h.run("review-log", "adopt", "--repo", REPO, "--pr", "7")
    h.run("review-log", "close", "--repo", REPO, "--pr", "7")
    assert h.run("review-log", "fork", "--repo", REPO, "--from-pr", "7", "--branch", "part/one") == 1
    assert "the review log is closed" in capsys.readouterr().err


def test_fork_through_the_command_line_exits_one_after_the_parent_changed(h, capsys):
    h.run("review-log", "adopt", "--repo", REPO, "--pr", "7")
    args = ("review-log", "fork", "--repo", REPO, "--from-pr", "7", "--branch", "part/one")
    assert h.run(*args) == 0
    h.run("review-log", "decide", "--repo", REPO, "--pr", "7", "--context", "c", "--decision", "d")
    assert h.run(*args) == 1
    assert "a log exists already" in capsys.readouterr().err


@pytest.mark.parametrize("selector", [(), ("--from-pr", "7", "--from-branch", "b")])
def test_fork_needs_exactly_one_parent_selector(h, selector):
    with pytest.raises(SystemExit) as raised:
        h.run("review-log", "fork", "--repo", REPO, *selector, "--branch", "part/one")
    assert raised.value.code == 2


@pytest.fixture
def pushed(h, log, tmp_path):
    repo = make_repo(tmp_path, "video-core")
    log.init(3)
    log.record_round(JOB, A, git(repo, "rev-parse", "HEAD"), {})

    def run(commit, checkout=repo):
        return h.run("review-log", "pushed", "--repo", REPO, "--branch", "feat/x", "--commit", commit,
                     "--checkout", str(checkout))

    run.repo = repo
    return run


def commit(repo):
    git(repo, "commit", "-q", "--allow-empty", "-m", "fix")
    return git(repo, "rev-parse", "HEAD")


def test_pushed_through_the_command_line_accepts_a_descendant(pushed, log):
    assert pushed(commit(pushed.repo)) == 0
    assert log.state().pushed == 1


def test_pushed_through_the_command_line_accepts_an_abbreviated_hash(pushed, log):
    assert pushed(log.state().last_through[:12]) == 0
    assert log.state().pushed == 1


def test_pushed_through_the_command_line_defaults_to_the_current_directory(pushed, h, log, monkeypatch):
    monkeypatch.chdir(pushed.repo)
    assert h.run("review-log", "pushed", "--repo", REPO, "--branch", "feat/x", "--commit", commit(pushed.repo)) == 0
    assert log.state().pushed == 1


@pytest.mark.parametrize("case, error", [("unrelated", "does not descend from"), ("unknown", "Not a valid commit"),
                                         ("outside a repository", "not a git repository"),
                                         ("missing checkout", "No such file")])
def test_pushed_through_the_command_line_is_refused_and_appends_nothing(pushed, log, tmp_path, capsys, case, error):
    sha, checkout, before = commit(pushed.repo), pushed.repo, events(log)
    if case == "unrelated":
        git(pushed.repo, "checkout", "-q", "--orphan", "other")
        sha = commit(pushed.repo)
    elif case == "unknown":
        sha = "f" * 40
    else:
        checkout = tmp_path if case == "outside a repository" else tmp_path / "gone"
    assert pushed(sha, checkout) == 1
    assert error in capsys.readouterr().err
    assert events(log) == before
