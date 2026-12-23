"""The conversation of a session: the transcript reader, its markdown, and ``cure-job new`` storing it."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from cure_job.cli import Cli, main
from cure_job.clock import parse_instant
from cure_job.conversation import Conversation, Exchange
from cure_job.errors import ConversationError, CureJobError
from tests.builders import NOW, handoff_text
from tests.fakes import FakeClaude, FakeClock

SESSION = "11111111-2222-3333-4444-555555555555"
START = datetime(2026, 12, 23, 8, 0, 0, tzinfo=timezone.utc)
BASE64 = "iVBORw0KGgoAAAANSUhEUg"
IMAGE = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": BASE64}}


def at(second):
    return START + timedelta(seconds=second)


def stamp(second):
    return at(second).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def human(second, content, **extra):
    return {"type": "user", "timestamp": stamp(second), "origin": {"kind": "human"},
            "message": {"role": "user", "content": content}, **extra}


def queued(second, prompt, kind="human", **extra):
    return {"type": "attachment", "timestamp": stamp(second),
            "attachment": {"type": "queued_command", "prompt": prompt, "origin": {"kind": kind}}, **extra}


def answers(second, given, notes=None):
    return {"type": "user", "timestamp": stamp(second),
            "toolUseResult": {"questions": [], "answers": given, "annotations": notes or {}},
            "message": {"role": "user", "content": [{"type": "tool_result", "content": "answered"}]}}


def text(value):
    return {"type": "text", "text": value}


def tool_use(name="Bash"):
    return {"type": "tool_use", "id": "t", "name": name, "input": {}}


def assistant(*blocks, **extra):
    return {"type": "assistant", "timestamp": stamp(0), "message": {"content": list(blocks)}, **extra}


def tool_result():
    return {"type": "user", "timestamp": stamp(0), "toolUseResult": {"stdout": "out"},
            "message": {"content": [{"type": "tool_result", "content": "out"}]}}


def write(path, *entries, tail=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(entry) + "\n" for entry in entries) + tail, encoding="utf-8")
    return path


@pytest.fixture
def read(tmp_path):
    def run(*entries, since=None, tail=""):
        return Conversation.read(write(tmp_path / "s.jsonl", *entries, tail=tail), since).exchanges
    return run


# --- transcript forms ---------------------------------------------------------------------------------

def test_a_user_entry_of_human_origin_is_an_exchange(read):
    assert read(assistant(text("Which?")), human(1, "this")) == (Exchange(at(1), "Which?", "this"),)


def test_a_queued_message_of_human_origin_is_an_exchange(read):
    assert read(assistant(text("Working.")), queued(1, "stop")) == (Exchange(at(1), "Working.", "stop"),)


def test_each_answer_of_a_question_tool_is_an_exchange_with_its_question(read):
    assert read(assistant(text("Asking."), tool_use("AskUserQuestion")), answers(1, {"Colour?": "red", "Size?": "L"}),
                human(2, "go")) == (
        Exchange(at(1), "Colour?", "red"), Exchange(at(1), "Size?", "L"), Exchange(at(2), "", "go"))


@pytest.mark.parametrize("make", [human, queued])
def test_text_blocks_are_joined_and_an_image_becomes_a_placeholder(read, make):
    [exchange] = read(make(1, [text("look"), IMAGE, text("here")]))
    assert exchange.text == "look\n\n[image]\n\nhere"


@pytest.mark.parametrize("entry", [
    {**human(1, "x"), "origin": {"kind": "peer"}},
    {**human(1, "x"), "origin": {"kind": "task-notification"}},
    {key: value for key, value in human(1, "x").items() if key != "origin"},
    queued(1, "x", kind="peer"),
    queued(1, "x", kind="task-notification"),
    {"type": "attachment", "timestamp": stamp(1), "attachment": {"type": "file", "origin": {"kind": "human"},
                                                                 "prompt": "x"}},
    human(1, "x", isSidechain=True),
    queued(1, "x", isSidechain=True),
    human(1, "  \n"),
    answers(1, {}),
    tool_result(),
    {"type": "user", "timestamp": stamp(1), "toolUseResult": "Error: declined", "message": {"content": []}},
])
def test_an_entry_that_is_not_the_users_words_is_skipped(read, entry):
    assert [exchange.text for exchange in read(entry, human(2, "mine"))] == ["mine"]


def rejected(second, content, is_error=True):
    return {"type": "user", "timestamp": stamp(second), "toolUseResult": "Error: rejected",
            "message": {"content": [{"type": "tool_result", "is_error": is_error, "content": content}]}}


REJECTED = "The user doesn't want to proceed with this tool use. The tool use was rejected. "


@pytest.mark.parametrize("wrap", [str, lambda content: [text(content)]])
def test_the_reason_of_a_rejected_tool_call_is_an_exchange(read, wrap):
    content = REJECTED + "To tell you how to proceed, the user said:\nuse Z\n\nthe user said: twice"
    assert read(assistant(text("Editing."), tool_use()), rejected(1, wrap(content))) == (
        Exchange(at(1), "Editing.", "use Z\n\nthe user said: twice"),)


@pytest.mark.parametrize("entry", [
    rejected(1, REJECTED + "STOP what you are doing and wait for the user to tell you how to proceed."),
    rejected(1, "Exit code 1\n" + REJECTED + "the user said:\nx"),
    rejected(1, REJECTED + "the user said:\nx", is_error=False),
])
def test_a_tool_result_without_a_reason_of_the_user_is_skipped(read, entry):
    assert read(entry) == ()


CLARIFY = ("The user wants to clarify these questions.\n    This means they may have additional information.\n"
           "    Start by asking them what they would like to clarify.\n\n    Questions asked:\n")


@pytest.mark.parametrize("listed, expected", [
    ('- "Colour?"\n  (No answer provided)', []),
    ('- "Colour?"\n  Answer: red\n  or blue\n- "Which "size"?"\n  (No answer provided)\n- "Shape?\nAny"\n  Answer: round\n',
     [("Colour?", "red\n  or blue"), ("Shape?\nAny", "round")]),
])
def test_only_the_listed_answers_of_a_declined_question_are_the_users_words(read, listed, expected):
    content = REJECTED + "To tell you how to proceed, the user said:\n" + CLARIFY + listed
    assert [(exchange.answered, exchange.text) for exchange in
            read(assistant(text("Asking."), tool_use("AskUserQuestion")), rejected(1, content))] == expected


def test_the_notes_of_an_answer_follow_it(read):
    notes = {"Colour?": {"notes": "dark"}, "Size?": {"preview": "p"}, "Shape?": {"notes": "round"}}
    assert [(exchange.answered, exchange.text) for exchange in
            read(answers(1, {"Colour?": "red", "Size?": "L"}, notes))] == [
        ("Colour?", "red\n\ndark"), ("Size?", "L"), ("Shape?", "round")]


@pytest.mark.parametrize("value", [None, "yesterday", "2026-12-23T08:00:00"])
@pytest.mark.parametrize("entry", [human(1, "x"), queued(1, "x"), answers(1, {"Q?": "x"})])
def test_a_message_without_a_readable_timestamp_is_an_error(read, entry, value):
    with pytest.raises(ConversationError, match="s.jsonl.*timestamp"):
        read(human(0, "first"), {**entry, "timestamp": value})


def test_an_entry_without_user_text_needs_no_timestamp(read):
    assert read({**tool_result(), "timestamp": None}, {**assistant(text("a")), "timestamp": None}) == ()


# --- branches -----------------------------------------------------------------------------------------

def link(uuid, parent, entry, **extra):
    return {**entry, "uuid": uuid, "parentUuid": parent, **extra}


def typed(uuid, parent, second, words, source="typed"):
    return link(uuid, parent, human(second, words), promptSource=source)


def texts(exchanges):
    return [exchange.text for exchange in exchanges]


@pytest.mark.parametrize("parent", ["r", None])
def test_a_message_replaced_by_a_rewind_is_left_out_with_its_branch(read, parent):
    assert texts(read(
        link("r", None, assistant(text("Ready."))), typed("a", parent, 1, "old"), link("b", "a", assistant(text("Did."))),
        typed("c", "b", 2, "old follow-up"), typed("d", parent, 3, "new"), link("e", "d", assistant(text("Ok."))))) == [
        "new"]


def test_a_message_rewound_before_any_answer_is_left_out_and_its_text_run_is_kept(read):
    assert read(link("r", None, assistant(text("Ready."))), typed("a", "r", 1, "old"), typed("b", "r", 2, "newer"),
                typed("c", "r", 3, "new")) == (Exchange(at(3), "Ready.", "new"),)


API_ERROR = assistant(text("API Error: 529"), isApiErrorMessage=True)
REFUSAL = {"type": "system", "subtype": "model_refusal_no_fallback", "timestamp": stamp(1)}


@pytest.mark.parametrize("failure", [API_ERROR, REFUSAL])
@pytest.mark.parametrize("before", [assistant(tool_use()), assistant(text("Partly.")), tool_result()])
def test_a_message_whose_branch_ended_in_a_failure_is_kept(read, failure, before):
    tail = {"type": "system", "subtype": "turn_duration", "timestamp": stamp(1)}
    assert texts(read(link("r", None, assistant(text("Ready."))), typed("a", "r", 1, "agree, but keep the ticket small"),
                      link("b", "a", before), link("c", "b", failure), link("t", "c", tail),
                      typed("d", "r", 2, "agree"), link("e", "d", assistant(text("Ok."))))) == [
        "agree, but keep the ticket small", "agree"]


@pytest.mark.parametrize("failure", [API_ERROR, REFUSAL])
def test_a_message_answered_after_a_failure_and_then_rewound_is_left_out(read, failure):
    assert texts(read(typed("a", None, 1, "old"), link("b", "a", failure), link("c", "b", assistant(text("Did."))),
                      typed("d", None, 2, "new"))) == ["new"]


def test_an_answered_message_rewound_before_a_command_is_left_out(read):
    command = {"type": "user", "timestamp": stamp(2), "message": {"content": "<command-name>/model</command-name>"}}
    assert texts(read(link("r", None, assistant(text("Ready."))), typed("a", "r", 1, "old"),
                      link("b", "a", assistant(text("Did."))), link("c", "r", command), typed("d", "c", 3, "new"))) == [
        "new"]


@pytest.mark.parametrize("second", [
    typed("b", "r", 2, "second", source="queued"),
    link("b", "r", human(2, "second")),
    link("b", "r", {**human(2, "second"), "origin": {"kind": "peer"}}),
])
def test_a_message_beside_a_queued_one_is_kept(read, second):
    assert "first" in texts(read(link("r", None, assistant(text("Ready."))), typed("a", "r", 1, "first"), second,
                                 link("c", "b", assistant(text("Ok.")))))


def test_an_answer_and_a_queued_message_on_a_parallel_tool_branch_are_kept(read):
    assert texts(read(
        typed("a", None, 0, "go"), link("t1", "a", assistant(tool_use("AskUserQuestion"))),
        link("t2", "t1", assistant(tool_use())), link("r1", "t1", answers(1, {"Q?": "yes"})),
        link("q1", "r1", queued(2, "also this")), link("r2", "t2", tool_result()),
        link("e", "r2", assistant(text("Done."))), typed("n", "e", 3, "next"))) == ["go", "yes", "also this", "next"]


@pytest.mark.parametrize("logical", ["b", "missing"])
def test_the_messages_before_a_compaction_are_kept(read, logical):
    boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(2), "logicalParentUuid": logical}
    assert texts(read(
        typed("a", None, 0, "early"), link("b", "a", assistant(text("Ok."))), link("c", None, boundary),
        typed("d", "c", 3, "late"))) == ["early", "late"]


def test_the_messages_before_a_missing_parent_are_kept(read):
    assert texts(read(typed("a", None, 0, "early"), typed("b", "gone", 1, "late"))) == ["early", "late"]


def test_a_sidechain_entry_at_the_end_does_not_choose_the_branch(read):
    assert texts(read(typed("a", None, 0, "old"), typed("b", None, 1, "new"),
                      link("s", "a", assistant(text("side")), isSidechain=True))) == ["new"]


def test_a_cycle_of_parents_ends(read):
    assert texts(read(typed("a", "b", 0, "one"), typed("b", "a", 1, "two"))) == ["one", "two"]


# --- answered -----------------------------------------------------------------------------------------

def test_answered_is_the_last_text_run_across_tool_calls(read):
    [exchange] = read(assistant(text("First.")), assistant(tool_use()), tool_result(),
                      assistant(text("Second,")), assistant({"type": "thinking", "thinking": "t"}),
                      assistant(text("third.")), human(1, "ok"))
    assert exchange.answered == "Second,\n\nthird."


@pytest.mark.parametrize("after", [(), (assistant(text(" \n")),)])
def test_answered_keeps_the_last_non_empty_run_when_a_tool_call_follows_it(read, after):
    [exchange] = read(assistant(text("First."), tool_use()), tool_result(), *after, queued(1, "ok"))
    assert exchange.answered == "First."


def test_the_second_of_two_messages_in_a_row_answers_nothing(read):
    assert [exchange.answered for exchange in read(assistant(text("Done.")), human(1, "a"), human(2, "b"))] == [
        "Done.", ""]


def test_answered_leaves_out_an_api_error_and_a_sidechain_text(read):
    [exchange] = read(assistant(text("Done.")), assistant(text("API Error: 529"), isApiErrorMessage=True),
                      assistant(text("side"), isSidechain=True), human(1, "ok"))
    assert exchange.answered == "Done."


# --- since and damage ---------------------------------------------------------------------------------

def test_since_keeps_a_message_on_the_boundary_with_the_text_it_answers(read):
    entries = (human(1, "a"), assistant(text("Reply.")), human(2, "b"), human(3, "c"))
    assert read(*entries, since=at(2)) == (Exchange(at(2), "Reply.", "b"), Exchange(at(3), "", "c"))
    assert [exchange.text for exchange in read(*entries, since=at(2) + timedelta(microseconds=1))] == ["c"]


def test_a_cut_last_line_and_a_line_that_is_not_an_object_are_skipped(read):
    cut = json.dumps(human(2, "lost"))[:-5]
    assert [exchange.text for exchange in read(human(1, "kept"), tail="[1]\n\n" + cut)] == ["kept"]


@pytest.mark.parametrize("make", [lambda path: None, lambda path: path.mkdir()])
def test_an_unreadable_transcript_is_a_conversation_error(tmp_path, make):
    path = tmp_path / "s.jsonl"
    make(path)
    with pytest.raises(ConversationError, match="s.jsonl"):
        Conversation.read(path)
    assert issubclass(ConversationError, CureJobError)


@pytest.mark.parametrize("value, expected", [
    ("2026-12-23T08:00:00Z", START),
    ("2026-12-23T11:00:00+03:00", START),
    ("2026-12-23T11:00:00+0300", START),
    ("2026-12-23T08:00:00.5Z", START + timedelta(milliseconds=500)),
    ("2026-12-23T08:00:00.123456789Z", START + timedelta(microseconds=123456)),
])
def test_parse_instant_reads_z_offsets_and_fractions(value, expected):
    assert parse_instant(value) == expected


# --- render -------------------------------------------------------------------------------------------

def test_render_numbers_the_exchanges_and_quotes_both_texts():
    rendered = Conversation((Exchange(at(1), "Which?\n\nA or B", "B"), Exchange(at(2), "", "go"))).render()
    assert rendered == ("# Conversation\n\n## 1. 2026-12-23T08:00:01+00:00\n\nAssistant:\n\n> Which?\n>\n> A or B\n\n"
                        "User:\n\n> B\n\n## 2. 2026-12-23T08:00:02+00:00\n\nUser:\n\n> go\n")


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_render_keeps_pasted_headings_inside_the_quote(line_break):
    pasted = line_break.join(["see", "## 7. 2026-01-01T00:00:00+00:00", "# Top"])
    rendered = Conversation((Exchange(at(1), pasted, pasted),)).render()
    assert re.findall(r"^#.*$", rendered, re.MULTILINE) == ["# Conversation", "## 1. 2026-12-23T08:00:01+00:00"]
    assert "\r" not in rendered and rendered.count("\n> ## 7. ") == 2


def test_render_replaces_a_lone_surrogate(read, tmp_path):
    rendered = Conversation(read(human(1, "cut \ud83d here \U0001f600"))).render()
    assert "> cut ? here \U0001f600" in rendered.encode("utf-8").decode("utf-8")


def test_render_holds_no_image_data(read):
    rendered = Conversation(read(human(1, [text("look"), IMAGE]))).render()
    assert "[image]" in rendered and BASE64 not in rendered


# --- new ----------------------------------------------------------------------------------------------

@pytest.fixture
def new(root, tmp_path, monkeypatch):
    lines = []
    cli = Cli(root=root, config_path=root / "config.json", claude=FakeClaude(), clock=FakeClock(NOW),
              out=lines.append, projects_root=tmp_path / "projects")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)

    def run(*argv, body=""):
        source = tmp_path / "handoff.md"
        source.write_text(handoff_text() + body, encoding="utf-8")
        code = cli.run(["new", "--slug", "x", *argv, str(source)])
        return code, root / "jobs" / lines[0] if code == 0 else None
    return run


@pytest.fixture
def transcript(tmp_path):
    return tmp_path / "projects" / "-work" / f"{SESSION}.jsonl"


USER_WORDS = "\n## {}\n\n> use Z\n\nSource: the chat of 2026-12-23\n"


def job_dirs(root):
    return list((root / "jobs").iterdir()) if (root / "jobs").exists() else []


def test_new_writes_the_conversation_beside_the_handoff_for_the_user_alone(new, transcript, capsys):
    path = write(transcript, assistant(text("Which?")), human(1, "use Z"))
    code, job = new()
    assert code == 0 and (job / "handoff.md").is_file()
    stored = job / "conversation.md"
    assert stored.read_text(encoding="utf-8") == Conversation.read(path).render()
    assert stored.stat().st_mode & 0o777 == 0o600
    assert capsys.readouterr().err == ""


def test_new_since_leaves_out_the_earlier_messages(new, transcript):
    write(transcript, human(1, "early"), human(2, "late"))
    stored = (new("--since", "2026-12-23T11:00:02.000+03:00")[1] / "conversation.md").read_text(encoding="utf-8")
    assert "> late" in stored and "early" not in stored


def no_transcript(path):
    pass


def no_user_message(path):
    write(path, assistant(text("Hello.")), queued(1, "x", kind="peer"))


def unreadable(path):
    path.mkdir(parents=True)


def before_since(path):
    write(path, human(1, "early"))


REFUSALS = [(no_transcript, (), "no transcript"), (no_user_message, (), "no message of the user"),
            (unreadable, (), "cannot read the transcript"),
            (before_since, ("--since", "2026-12-23T09:00:00Z"), "from 2026-12-23T09:00:00+00:00 on")]


@pytest.mark.parametrize("body", ["", "\n## User's words\n\n## Understanding\n\ntext\n",
                                  "\n## User's words\n\nNone in this session.\n"])
@pytest.mark.parametrize("make, argv, message", REFUSALS)
def test_new_refuses_a_session_without_user_messages(new, root, transcript, capsys, make, argv, message, body):
    make(transcript)
    assert new(*argv, body=body)[0] == 1
    err = capsys.readouterr().err
    assert err.startswith("error: ") and message in err and "## User's words" in err
    assert '> words or - user: "words"' in err
    assert job_dirs(root) == []


@pytest.mark.parametrize("heading", ["User's words", "User\u2019s words", "USER'S WORDS (chat)"])
@pytest.mark.parametrize("make, argv, message", REFUSALS)
def test_new_accepts_quoted_user_words_in_place_of_the_transcript(new, transcript, capsys, make, argv, message,
                                                                  heading):
    make(transcript)
    code, job = new(*argv, body=USER_WORDS.format(heading))
    assert code == 0 and not (job / "conversation.md").exists()
    err = capsys.readouterr().err
    assert err.startswith("warning: ") and message in err


def test_new_reports_an_invalid_handoff_before_it_looks_for_the_transcript(new, root, capsys):
    assert new(body="\n## Work\n\n- x\n")[0] == 1
    err = capsys.readouterr().err
    assert '"## Work"' in err and "transcript" not in err
    assert job_dirs(root) == []


def test_a_session_without_a_transcripts_directory_is_named_as_such(root):
    jobs = Cli(root=root, config_path=root / "config.json", claude=FakeClaude(), clock=FakeClock(NOW)).jobs
    with pytest.raises(ConversationError, match="no transcripts directory"):
        jobs.conversation(SESSION)


def test_new_outside_a_session_warns_and_writes_no_conversation(new, monkeypatch, capsys):
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    code, job = new()
    assert code == 0 and not (job / "conversation.md").exists()
    assert "warning: $CLAUDE_CODE_SESSION_ID is not set" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["2026-12-23T08:47:00", "2026-12-23", "2026-13-23T08:47:00Z", "yesterday", ""])
def test_new_refuses_a_since_without_an_offset_or_not_an_instant(new, root, capsys, value):
    with pytest.raises(SystemExit) as caught:
        new("--since", value)
    assert caught.value.code == 2
    assert "--since" in capsys.readouterr().err
    assert job_dirs(root) == []


@pytest.mark.parametrize("config_dir", [None, "claude-config"])
def test_main_finds_the_transcript_under_the_claude_config_directory(tmp_path, root, monkeypatch, config_dir):
    base = tmp_path / "home" / ".claude"
    if config_dir is not None:
        base = tmp_path / config_dir
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(base))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    write(base / "projects" / "-work" / f"{SESSION}.jsonl", human(1, "use Z"))
    source = tmp_path / "handoff.md"
    source.write_text(handoff_text(), encoding="utf-8")
    assert main(["new", "--slug", "x", str(source)]) == 0
    [job] = job_dirs(root)
    assert "> use Z" in (job / "conversation.md").read_text(encoding="utf-8")
