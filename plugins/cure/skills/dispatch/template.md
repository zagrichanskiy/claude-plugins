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

## Understanding

This may be wrong; where it differs from the conversation, the conversation wins.

At most one page: what the session thinks is wanted and what it proposed. It names the repositories and the files or directories the change is expected to touch.

## User's words

- "the user's words, verbatim" (who, date; the ticket or <path> §<section>). Only when `cure-job new` asks for this section; otherwise omit it.

## Sources

- <path or URL>: what it holds.

## Settled

- Resource risk: <resource>: <the user's words>. Omit when the user said nothing.
- Branch: <why this branch>. Omit for other work.
- Checked: <fact>; command: `<read-only command>`; at <ISO time>. Omit when the work relies on no live state.
- Review rounds: 2 more. Scope: PR #<n>, finding <id> of round <k>. Source: «the user's words». Omit unless such a finding is open and the user's words grant rounds.
- Estimate: ~N changed lines (N counts the lines this job changes, without an existing branch diff). A job with several repositories has one line per repository: "Estimate: ~N changed lines in <repo>". A split part also has "Split: part k of n".

## Tools

- Build: the repository's build agent or command.
- Implement: the name of the agent that writes the change. Never only "implementer".
- Review: the repository's review agent.
- Structure review: the repository's reviewer of the structure of a plan or outline of this kind of deliverable, with the skill that states how to run it (`plugin:skill`), or none.
- Verify: the repository's verify agent or command.
- PR: the repository's pull request skill.
- Prose review: the prose reviewer the repository's `CLAUDE.md`, an ancestor `CLAUDE.md` or the repository's `.claude/` names, or none.

## Open

- A blocker only the user can clear, as `skills/goal/rules.md` "Asking" lists them, with the options and the consequence of each. Omit the section when there are none.
