from __future__ import annotations

import argparse

from ..goal import LAUNCH_AGENTS
from ..providers.jobs import JobsProvider
from .base import Command, job_id_arg


class CheckStartedCommand(Command):
    name = "check-started"
    usage = f"cure-job check-started ID {{{','.join(LAUNCH_AGENTS)}}}..."
    help = "record that the launch check agents of a job started"
    description = ("Record that the dispatcher started the launch check agents of a queued, held or awaiting-approval "
                   "job. cure-job next does not offer an agent whose latest start is younger than 15 minutes and has "
                   "neither a Brief review: line nor a checks-lost event after it; each start counts as a run. "
                   "Refused, with nothing recorded, while a named agent has a run with no Brief review: line")

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("id", metavar="ID", type=job_id_arg, help="job id")
        parser.add_argument("agents", metavar="AGENT", nargs="+", choices=LAUNCH_AGENTS, help="an agent started")

    def run(self, args: argparse.Namespace, jobs: JobsProvider) -> int:
        jobs.check_started(args.id, args.agents)
        return 0
