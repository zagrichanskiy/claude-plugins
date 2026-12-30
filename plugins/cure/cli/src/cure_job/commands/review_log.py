from __future__ import annotations

import argparse
import functools
import json
from pathlib import Path

from .. import worktree
from ..help import HelpFormatter, style
from ..providers.jobs import JobsProvider
from ..review_log import MAX_LIMIT, LogKey, LogState, ReviewLog
from .base import Command, job_id_arg, line_arg

OPEN, SPENT, MISSING, CLOSED = 0, 3, 4, 5
_KEY = "--repo OWNER/REPO (--pr N | --branch NAME)"
_ACTIONS = {
    "init": ("--repo OWNER/REPO --branch NAME --limit N",
             f"create the log of a branch with the round limit N, at most {MAX_LIMIT}; an existing log keeps its "
             "first limit; a pull request log is created by attach-pr or adopt"),
    "adopt": ("--repo OWNER/REPO --pr N [--limit N]",
              f"create the log of an open pull request that has none, spent: the limit N (default {MAX_LIMIT}, at "
              f"most {MAX_LIMIT}) counts as used, so only a grant opens a round; an existing log is left as it is"),
    "attach-pr": ("--repo OWNER/REPO --branch NAME --pr N",
                  "move the log of a branch to its pull request; nothing to do when neither log exists"),
    "fork": ("--repo OWNER/REPO (--from-pr N | --from-branch NAME) --branch PART_BRANCH",
             "create the log of a split part's branch with every event and report of the open parent log, so its "
             "budget equals the parent's; a fork that exists already with the same events is left as it is"),
    "close": (_KEY, "mark the log of a merged or closed pull request closed; it is not counted"),
    "round": (f"{_KEY} --job ID --base SHA --through SHA [--report AGENT=PATH]...",
              "append one round and copy each report as r<k>-<agent>.md; a repeat of the last round adds nothing"),
    "pushed": (f"{_KEY} --commit SHA [--checkout PATH]",
               "mark the round through SHA, or the last round when SHA descends from its commit, and every earlier "
               "round pushed"),
    "decide": (f"{_KEY} --context TEXT --decision TEXT [--supersedes ID]", "append a decision row; print its id"),
    "grant": (f"{_KEY} --rounds K --source QUOTE", "raise the limit by K once per distinct source"),
    "open-findings": (f"{_KEY} --file PATH", "record the findings still open at the stop"),
    "status": (f"{_KEY} [--expect-existing] [--json]", "print the budget, the rounds, the decisions and the log "
                                                       "directory"),
}
_STATUS_EPILOG = f"""Exit codes:
  {OPEN}  open: rounds used are below the limit, or no log exists and --expect-existing is not given
  {SPENT}  spent: rounds used are at or above the limit; run the confirmation pass only
  {MISSING}  missing: no log exists and --expect-existing is given; treat it as spent, and adopt creates it spent
  {CLOSED}  closed: the pull request was merged or closed
  1  error"""


def _report(text: str) -> tuple[str, Path]:
    agent, separator, path = text.partition("=")
    if not separator or not agent or not path:
        raise argparse.ArgumentTypeError(f"expected AGENT=PATH, got {text!r}")
    return agent, Path(path)


def _positive(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError(f"expected a positive integer, got {text!r}")
    return value


class ReviewLogCommand(Command):
    name = "review-log"
    usage = "cure-job review-log ACTION " + _KEY + " ..."
    help = "read and append the review log of a pull request or a branch"
    description = ("Read and append the review log of a pull request or a branch under <state root>/reviews/"
                   "<owner>/<repo>/. The log is append-only; the limit and the rounds used are derived from it")

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.set_defaults(config_mode="none")
        actions = parser.add_subparsers(dest="log_action", required=True)
        adders = {"init": self._add_init, "adopt": self._add_adopt, "round": self._add_round,
                  "pushed": self._add_pushed, "decide": self._add_decide, "grant": self._add_grant,
                  "open-findings": self._add_open_findings, "status": self._add_status}
        for action, (usage, help_text) in _ACTIONS.items():
            sub = style(actions.add_parser(action, formatter_class=HelpFormatter, help=help_text,
                                           usage=f"cure-job review-log {action} {usage}", description=help_text,
                                           epilog=_STATUS_EPILOG if action == "status" else None))
            sub.add_argument("--repo", required=True, metavar="OWNER/REPO", help="the repository")
            if action in ("init", "attach-pr", "fork"):
                sub.add_argument("--branch", required=True, metavar="NAME", help="the branch the log is kept under")
            if action in ("adopt", "attach-pr"):
                sub.add_argument("--pr", required=True, type=_positive, metavar="N", help="the pull request number")
            if action == "fork":
                parent = sub.add_mutually_exclusive_group(required=True)
                parent.add_argument("--from-pr", type=_positive, metavar="N", help="the parent pull request number")
                parent.add_argument("--from-branch", metavar="NAME", help="the parent branch, before its pull request")
            elif action not in ("init", "adopt", "attach-pr"):
                key = sub.add_mutually_exclusive_group(required=True)
                key.add_argument("--pr", type=_positive, metavar="N", help="the pull request number")
                key.add_argument("--branch", metavar="NAME", help="the branch, before its pull request exists")
            adders.get(action, lambda _: None)(sub)

    def _add_init(self, sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--limit", required=True, type=_positive, metavar="N", help="the round limit")

    def _add_adopt(self, sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--limit", type=_positive, default=MAX_LIMIT, metavar="N", help="the round limit")

    def _add_round(self, sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--job", required=True, type=job_id_arg, metavar="ID", help="the job that ran the round")
        sub.add_argument("--base", required=True, metavar="SHA", help="the first commit not reviewed")
        sub.add_argument("--through", required=True, metavar="SHA",
                         help="the commit that holds the reviewed change and none of its fixes")
        sub.add_argument("--report", action="append", default=[], type=_report, metavar="AGENT=PATH",
                         help="a report to copy; repeat per agent")

    def _add_pushed(self, sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--commit", "--through", required=True, metavar="SHA",
                         help="the pushed commit: a round's through commit, or one that descends from the last round's")
        sub.add_argument("--checkout", default=".", metavar="PATH",
                         help="a checkout that holds the commits (default: the current directory)")

    def _add_decide(self, sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--context", required=True, type=line_arg, metavar="TEXT", help="what the row decides on")
        sub.add_argument("--decision", required=True, type=line_arg, metavar="TEXT", help="the decision")
        sub.add_argument("--supersedes", metavar="ID", help="the id of the row this one replaces, such as D1")

    def _add_grant(self, sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--rounds", required=True, type=_positive, metavar="K", help="the rounds to add")
        sub.add_argument("--source", required=True, type=line_arg, metavar="QUOTE",
                         help="the user's Review rounds: line or Decision, quoted")

    def _add_open_findings(self, sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--file", required=True, type=Path, metavar="PATH", help="the open findings, one per line")

    def _add_status(self, sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--expect-existing", action="store_true",
                         help="the pull request is open, so an absent log is missing")
        sub.add_argument("--json", action="store_true", help="print one JSON object")

    def run(self, args: argparse.Namespace, jobs: JobsProvider) -> int:
        action = args.log_action
        pr = None if action == "attach-pr" else getattr(args, "pr", None)
        log = ReviewLog(jobs.store.root, LogKey(args.repo, pr=pr, branch=getattr(args, "branch", None)), jobs.clock)
        if action == "init":
            self.cli.out(f"limit: {log.init(args.limit).base_limit}")
        elif action == "adopt":
            state = log.adopt(args.limit)
            self.cli.out(f"limit: {state.limit}; rounds used: {state.rounds_used}")
        elif action == "attach-pr":
            target = log.attach_pr(args.pr)
            self.cli.out(str(target.dir) if target else f"{log.key}: no branch or pull request log; nothing attached")
        elif action == "fork":
            parent = ReviewLog(jobs.store.root, LogKey(args.repo, pr=args.from_pr, branch=args.from_branch), jobs.clock)
            state = log.fork(parent)
            self.cli.out(f"limit: {state.limit}; rounds used: {state.rounds_used}")
        elif action == "close":
            log.close()
        elif action == "round":
            self.cli.out(f"round {log.record_round(args.job, args.base, args.through, dict(args.report))}")
        elif action == "pushed":
            log.mark_pushed(args.commit, functools.partial(worktree.git.is_ancestor, args.checkout))
        elif action == "decide":
            self.cli.out(log.decide(args.context, args.decision, args.supersedes))
        elif action == "grant":
            self.cli.out("granted" if log.grant(args.rounds, args.source) else "already applied")
        elif action == "open-findings":
            self.cli.out(str(log.record_open_findings(args.file)))
        else:
            return self._status(log, log.state(), args.expect_existing, args.json)
        return 0

    def _status(self, log: ReviewLog, state: LogState | None, expect_existing: bool, as_json: bool) -> int:
        if state is None:
            name, code = ("missing", MISSING) if expect_existing else ("absent", OPEN)
        elif state.closed:
            name, code = "closed", CLOSED
        else:
            name, code = ("spent", SPENT) if state.spent else ("open", OPEN)
        found = state is not None and state.open_findings_after == state.rounds_used
        fields = {
            "key": str(log.key), "state": name, "limit": state.limit if state else None,
            "rounds_used": state.rounds_used if state else 0, "spent": code in (SPENT, MISSING),
            "last_through": state.last_through if state else None,
            "last_pushed_through": state.last_pushed_through if state else None,
            "decisions": [{"id": row.id, "context": row.context, "decision": row.decision,
                           "supersedes": row.supersedes} for row in (state.decisions if state else [])],
            "open_findings": str(log.open_findings_path) if found else None,
            "open_findings_after_round": state.open_findings_after if found and state else None,
            "dir": str(log.dir)}
        if as_json:
            self.cli.out(json.dumps(fields, separators=(",", ":")))
            return code
        for field_name, value in fields.items():
            if field_name != "decisions":
                self.cli.out(f"{field_name}: {_text(value)}")
        for row in fields["decisions"]:
            supersedes = f" (supersedes {row['supersedes']})" if row["supersedes"] else ""
            self.cli.out(f"decision {row['id']}{supersedes}: {row['context']} | {row['decision']}")
        return code


def _text(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)
