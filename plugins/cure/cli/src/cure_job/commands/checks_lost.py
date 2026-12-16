from __future__ import annotations

import argparse

from ..providers.jobs import JobsProvider
from .base import Command


class ChecksLostCommand(Command):
    name = "checks-lost"
    usage = "cure-job checks-lost"
    help = "record that the launch check agents started so far are gone"
    description = ("Record, in every job whose launch check agent is running, that the agents started before now are "
                   "gone: the dispatcher runs it once on start. Each such start still counts as a run. Prints the id "
                   "of each job it records in")

    def run(self, args: argparse.Namespace, jobs: JobsProvider) -> int:
        for job_id in jobs.checks_lost():
            self.cli.out(job_id)
        return 0
