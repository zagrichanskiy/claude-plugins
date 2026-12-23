"""``cure-job new`` — queue a handoff as a new job."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime

from .. import job_id
from ..clock import parse_instant
from ..errors import ConversationError, CureJobError
from ..frontmatter import is_writable
from ..handoff import USER_WORDS, has_user_words
from ..providers.jobs import JobsProvider
from ..sessions import origin_pid
from .base import Command, notify_line, read_stdin

_STDIN = "-"


class NewCommand(Command):
    name = "new"
    usage = "cure-job new --slug SLUG [--ticket-summary TEXT] [--since INSTANT] [FILE]"
    help = "queue a handoff as a new job"
    description = ("Queue a handoff as a new job and print the job id and the message to send. The origin is "
                   "the session of $CLAUDE_CODE_MESSAGING_SOCKET; a handoff that names an origin or holds a line other "
                   "than a run line under ## Settled is refused. The user's messages in the transcript of "
                   "$CLAUDE_CODE_SESSION_ID are stored as conversation.md; when none can be read, the handoff is "
                   f"refused unless it quotes them under ## {USER_WORDS}")

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("file", metavar="FILE", nargs="?", default=_STDIN,
                            help="handoff file; - or absent reads stdin")
        parser.add_argument("--slug", metavar="SLUG", required=True, type=_slug_arg,
                            help="short name of the job, the last part of the job id")
        parser.add_argument("--ticket-summary", metavar="TEXT", type=_summary_arg,
                            help="the ticket's title, stored as the handoff's ticket-summary")
        parser.add_argument("--since", metavar="INSTANT", type=_since_arg,
                            help="leave out the user's messages before this ISO instant, e.g. 2026-12-23T08:47:00Z")
        # Kept for run(): an unreadable FILE is a usage error.
        self._parser = parser

    def run(self, args: argparse.Namespace, jobs: JobsProvider) -> int:
        origin = self.cli.origin()
        text = self._read(args.file)
        job_id = jobs.new(text, args.slug, origin, args.ticket_summary,
                          lambda: self._conversation(jobs, text, args.since))
        if origin is not None and origin_pid(origin) is None:
            print(f"warning: origin {origin} is not a <pid>.sock socket; no session can be found as the job's owner, "
                  "so the dispatcher takes its questions and report", file=sys.stderr)
        self.cli.out(job_id)
        self.cli.out(notify_line(job_id))
        return 0

    def _conversation(self, jobs: JobsProvider, text: str, since: datetime | None) -> str | None:
        """The text of ``conversation.md``, or ``None`` after a warning that the job gets none."""
        session_id = self.cli.session_id()
        if session_id is None:
            print("warning: $CLAUDE_CODE_SESSION_ID is not set; the job gets no conversation.md", file=sys.stderr)
            return None
        try:
            return jobs.conversation(session_id, since).render()
        except ConversationError as e:
            if not has_user_words(text):
                raise ConversationError(f'{e}; quote the user\'s messages with their source under "## {USER_WORDS}" '
                                        'in the handoff, each on a line such as > words or - user: "words"') from e
            print(f"warning: {e}; the job gets no conversation.md", file=sys.stderr)
            return None

    def _read(self, path: str) -> str:
        if path == _STDIN:
            try:
                return read_stdin()
            except (OSError, UnicodeDecodeError) as e:
                raise CureJobError(f"cannot read {path}: {e}") from e
        try:
            with open(path, encoding="utf-8") as source:
                return source.read()
        except (OSError, UnicodeDecodeError) as e:
            self._parser.error(f"argument FILE: cannot read {path}: {e}")


def _slug_arg(text: str) -> str:
    if not job_id.slugify(text):
        raise argparse.ArgumentTypeError(f"no character in [a-z0-9]: {text!r}")
    if job_id.ends_in_run_marker(text):
        raise argparse.ArgumentTypeError("ends in -r<digits>, the form of a later-run session name from an earlier "
                                         f"cure version: {text!r}")
    return text


def _since_arg(text: str) -> datetime:
    try:
        return parse_instant(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def _summary_arg(text: str) -> str:
    if not is_writable(text.strip()):
        raise argparse.ArgumentTypeError(f"empty or more than one line: {text!r}")
    return text.strip()
