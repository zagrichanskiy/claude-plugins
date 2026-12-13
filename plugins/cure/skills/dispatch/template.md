---
repos:
  - /absolute/path/to/git/toplevel
device: none
outcome: One sentence naming the result the job delivers.
ticket: ABC-123
ticket-summary: <written by cure-job new --ticket-summary; omit>
branch: feature/name
base: main
delivery: commit
after: <job id of the predecessor; omit when the job has none; part k of a split: part k-1>
---

## Decisions

- A decision the user stated. Source: "the user's words", or the ticket, the user's message of <date>, or <path> §<section>. Omit the section when there are none.

## Proposals

- A choice the session made. Reason: <why>. Omit the section when there are none.

## Reference

- Pattern: <the reference implementation or documented pattern>, <URL>
- Unchanged: <what the change takes from it as it is>
- Differs: <what differs>. Reason: <why>
- Alternatives to the three lines above: `None: <where the reference was looked for>`, or for a small change `Not applicable: <reason>`.

## Settled

- Resource risk: <resource>: <the user's words>. Omit when the user said nothing.
- Branch: <why this branch>. Omit for other work.
- Estimate: ~N changed lines (N counts the lines this job changes, without an existing branch diff). A job with several repositories has one line per repository: "Estimate: ~N changed lines in <repo>". A split part also has "Split: part k of n".

## Work

1. First step of the work, in the order it runs.

## Done when

1. A check the job can run and show the output of.

## Tools

- Build: the repository's build agent or command.
- Implement: the name of the agent that writes the change. Never only "implementer".
- Review: the repository's review agent.
- Verify: the repository's verify agent or command.
- PR: the repository's pull request skill.
- Prose review: the prose reviewer the repository's `CLAUDE.md`, an ancestor `CLAUDE.md` or the repository's `.claude/` names, or none.

## Open

- A question only the user can answer, with the options and the consequence of each.
