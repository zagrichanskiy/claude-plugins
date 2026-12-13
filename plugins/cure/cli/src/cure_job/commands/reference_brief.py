"""``cure-job reference-brief`` — print the input of the launch check."""
from __future__ import annotations

import argparse

from ..errors import CureJobError
from ..handoff import reference_brief
from ..providers.jobs import JobsProvider
from .base import Command


class ReferenceBriefCommand(Command):
    name = "reference-brief"
    usage = "cure-job reference-brief FILE"
    help = "print the outcome, repositories, sourced decisions and reference of a handoff"
    description = "Print the outcome, the repositories, the sourced ## Decisions lines and ## Reference of a handoff"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("file", metavar="FILE", help="handoff file")
        parser.set_defaults(config_mode="none")

    def run(self, args: argparse.Namespace, jobs: JobsProvider) -> int:
        try:
            with open(args.file, encoding="utf-8") as source:
                text = source.read()
        except (OSError, UnicodeDecodeError) as e:
            raise CureJobError(f"cannot read {args.file}: {e}") from e
        self.cli.out(reference_brief(text))
        return 0
