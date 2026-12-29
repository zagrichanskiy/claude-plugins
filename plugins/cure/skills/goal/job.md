# Job run

The caller invokes the skill with a handoff file and a job directory. The skill never asks the user
in this mode.

## Input

- The job directory is the handoff's directory. The job id is that directory's name.
- Read the handoff, and `<job>/conversation.md` in pages when it exists, only to choose the tier and
  find blockers. From the handoff the goal takes: the run lines of `## Settled` (Estimate, Split,
  Split cap, Base, Stacked on, Branch, Resource risk, Checked, Review rounds), copied verbatim into
  Settled; `## Tools`, copied into the goal's `## Tools` (Light and Full); and the blockers of `##
  Open`. Nothing else enters the goal, the lines of an old-form handoff (`## Decisions`, `##
  Proposals`, `## Work`, `## Done when`) included; it is accepted, and the run reads them as
  proposals, the user's words quoted under `Source:` excepted.
- Read the `CLAUDE.md` files and the `.claude/` of each repository in `repos`. The `CLAUDE.md` files
  are the repository's own and each ancestor directory's up to `$HOME`.
- Read `handoff.delivery`, `handoff.branch`, `handoff.resource-risk`, `split.limit` and `worktree.root`
  with `cure-job config get <key>` before writing the goal; never read the config file. Do not ask a fork a
  value answers; mark the Settled line that records it `(default)`.
- Branch: when the handoff omits `branch`, apply `handoff.branch` (default `new`). A job with `after`
  and no `branch` uses its predecessor's branch, unless Settled has `Stacked on <id>: overlapping
  files`. `new` writes `<ticket>_<slug>` (`<slug>` without a ticket; a GitHub ticket `#N` is
  `issue-<N>`), the same in every repository, from `base`; `current` does the same from the base the
  next bullet sets; any other value is a literal name. Write the resolved name, never `new` or
  `current`.
- Base of a job without `after`: the `base` the handoff states. Otherwise, under `current`, the branch
  checked out in the user's checkout of each repository. Otherwise the default branch of each
  repository in `repos`: `git -C <repo> symbolic-ref --short refs/remotes/origin/HEAD` (strip the
  `origin/` prefix), else `gh repo view --json defaultBranchRef -q .defaultBranchRef.name` run in the
  repository. When both fail, write the base as an `## Open` blocker. A job with `after` follows "Base
  per repository".
- When the handoff's `## Tools` names no prose reviewer or has no `Structure review:` line, look for
  them in those `CLAUDE.md` files, the `AGENTS.md` they name or that stands beside them or alone,
  and `.claude/`.
- Copy each `handoff.resource-risk` entry whose scope matches into Settled as its `text`, marked
  `(default)`, unless the handoff states a risk for the same resource. A scope `all` matches every
  job. A scope `device: <name>` matches a handoff whose `device` value is `<name>`. A scope `repo:
  <path>` matches a handoff whose `repos` lists `<path>`. Never shorten or drop a `Resource risk:`
  line to save characters.
- Find each repository's PR by `gh pr list --head <branch> --state open --json number`, else key its log by branch. When the budget gate of `review-policy.md` "Review log" refuses the job, write no goal and return `review budget spent: PR #<n>; open: <id> (<class>), …`. With several repositories, write no goal only when it refuses every PR.

## Base per repository

When the job's row in `cure-job list --json` has `after`, read
`<plugin-root>/skills/goal/base-chain.md` and follow it.

`Brief review:` lines in an older `goal.md` are plain text.

## Goal content

The title is the handoff `outcome`. `## Context` holds where the work happens, the absolute paths of
`<job>/conversation.md` (when it exists) and `<job>/handoff.md`, and `Settled:`. It has no
`Decisions:` or `Proposals:` block, and no `Components:` or `Threat model:` line. These work items and
done-when items replace those of `SKILL.md` "Anatomy" between the fact check and the size check. Fill
the paths and agent names and add nothing about the work. `<implement agent>` is the `Implement:` agent
of `## Tools`, else `implementer`; `<structure judge>` is its `Structure review:` agent, else
`architect`.

Work items, after item 1:

2. (Light and Full) `<implement agent>` reads the conversation, the handoff and its sources and writes
   the statement table and the plan to `<plan path>`. Solo: the session writes the table.
3. (Light and Full) The first design step, by `<structure judge>`, and the `designer` consult with the
   `architect` pass over it, when `rules.md` states them.
4. Carry out the plan (Solo: the task).
5. Search for duplicates and the faults the user pointed out, and compare the result with the plan
   (Solo: none) and the table, and a document with its design (Light and Full;
   `fresh-reader.md`).
6. (Light and Full) The first measurement of `size-check.md`, then the review rounds; in Full also `test-author` and `verifier`.

Done when:

1. The table is printed. Each `applies` row names its evidence in the result, every other row its disposition and reason; none is open.
2. The outcome is shown by the command, rendered page or verifier check the plan names (Solo: the
   session).
3. The repository's tests, linters and skill checks pass: `<commands>`. Holds on the base.
4. (Light and Full) The first design step is answered. After the last review round no false statement
   and no behaviour defect is open, and each other open `MUST-FIX` or `SHOULD-CONSIDER` is listed in the
   final message and in the shown `finish`.

The delivery check, the retrospective, clean-up and `finish` items follow, as in "Anatomy". The plan
path is `.notes/<slug>-plan.md` beside the ledger, a working file that the clean-up item deletes. So is
`.notes/<slug>-design.md`, when `rules.md` states it.

## Writing the goal

- The job works in one worktree per repository, `<worktree.root>/<repo name>/<job id>`, where
  `<repo name>` is the basename of `git -C <repo> rev-parse --show-toplevel`. Write each path of the
  goal and each done-when command with the worktree path, expanded to an absolute path without `~`,
  or `git -C <worktree>`, never the repository path the handoff lists. The worker starts in the worktree of the first repository.
- When the handoff's first repository is inside a `repo` tool workspace (the nearest ancestor that
  holds `.repo/`), the job works in a workspace slot instead, which `cure-job launch` picks. Write
  each path under that workspace as `<slot>/<path relative to the workspace root>`, with the literal
  `<slot>`, in each path, done-when command, `git -C` and build claim (`build:<slot>/<build dir>`).
  The worker starts in the slot copy of the first repository.

## Short holds in the goal

A handoff with `device: bench` declares bench use and adds no `device:bench` to the job's resources.
The read-first line of such a goal, and of any goal that claims short holds, also names
`<plugin-root>/skills/goal/short-holds.md`. The goal repeats none of its rules.

## Where it goes

| File | Path |
|---|---|
| Goal | `<job>/goal.md`. The `.notes/` exclusion is skipped for it. |
| Ledger | `.notes/ledger-<slug>.md` in the worktree or slot copy of the handoff's first repository |

A Solo goal has no ledger. Apply the `.notes/` exclusion for the ledger, as the `note` skill
describes.

## Questions

The goal writer settles only the run; the run settles the forks of the work (`rules.md` "Asking").

- `## Answers` is the last section of `goal.md` and is append-only, one `- ` line each: a user's answer
  with their quoted words, who and when; a policy's `Do` as `(policy)` with `question-policies.md,
  <policy>`; the recommended option as `(recommended)`; an owning session's answer without quoted
  words as `(session)`.
- A blocker (`rules.md` "Asking") is one `- ` item under a heading spelled exactly `## Open`,
  stating the situation and what the user must do, on one line; a handoff `## Open` blocker stays
  there. Settle any other item, and a fork `config get` does not answer, by a policy in
  `${XDG_CONFIG_HOME:-~/.config}/cure/question-policies.md`, else by the recommended option, under
  `## Answers`. A base both lookups leave unresolved is a blocker.
- When the caller passes answers, each answered item moves to `## Answers`. When no item is left,
  remove the `## Open` heading.

After `needs-input`, add the user's answers under `## Answers` the same way. Then add one line under
Settled, for a resume or a new session alike: "Run <n>: the questions of the earlier `needs-input`
exit are answered under `## Answers` and closed; continue from `<ledger path>`" (Solo: "earlier work
is in the tree" in place of the ledger).

When a goal is extended after a `done` run, the new Settled line names the commits (`<base>..HEAD`)
as the state, and the retrospective when that file still exists. The ledger is deleted.

A job goal's Waiting line reads: "Waiting: asks the owning session with `cure-job ask` and waits with `cure-job await-answer`; takes the `needs-input:` exit only when `ask` or the send fails."

## Template text

Fill `<plugin-root>` with the plugin root from `SKILL.md` and `<id>` with the job id.

The template's read-first line becomes:

```markdown
Before work item 1, read `<plugin-root>/skills/goal/rules.md` and follow it. Read it again after a
context compaction and before an exit.
```

Closing done-when item, after the template's last item:

```markdown
N+1. Reported: `<plugin-root>/bin/cure-job finish <id> --status done` exited 0 and the `notify:` line
   it printed was sent with `SendMessage`, or its error is shown. A `finish` that exits 1 with an error that names pr or
   retro is run again with the value fixed (not counted as a failure); exit 2: fix the arguments;
   any other non-zero exit is run once more.

Met when items 1-N are each demonstrated or listed in the shown `finish --unproven` with a reason
in the final message, and N+1 is demonstrated. Unproven only when the worker cannot obtain the
proof, never when its check ran and failed.
```

Exits, in the template's exits slot. Every tier carries the exit protocol:

```markdown
Every exit runs in this order: (1) `<plugin-root>/bin/cure-job finish <id> --status <status>`
(`<plugin-root>/bin/cure-job finish --help` lists the options; never write `result.md` yourself); (2) `SendMessage`
with the `notify:` line `finish` printed; (3) the final message. The `finish` command, its output
and the `SendMessage` or its error are in the transcript before the final message. The final message
restates each done-when item with its evidence (after a split, a table row a moved plan step owns has the branch of its part as its evidence, as `size-check.md` states; an item that names a dropped element has its `not built:` line as its evidence, only when the element is a means and the item's requirement is still met). An item is unproven only when its proof is
unavailable (a device, a login, a manual check), never when its check ran and failed; give a reason
for each. `finish --status done` and `failed` carry each unanswered `user choice:` line and each `not built:` line as one `--question`, and the final
message repeats it. Keep the goal file and the retrospective; list the retrospective with
`--retro`. Never touch the job directory.

Also done when (a) <turns> turns have passed, or <rounds> rounds ended on a measured failure, or
<review cause>, or `git fetch` or
a tool check failed, or `finish` exited non-zero twice (not counting an exit 1 that names `--pr` or `--retro`), or the
title's outcome is unachievable; and (b) the retrospective's summary, naming the cause, is in the
transcript; and (c) reported as in N+1 with `--status failed`, unless `finish` failed
twice as counted in (a); and (d) the final message starts with `failed:`.

Also done when a question is open that the owning session cannot receive (`ask` failed or the send failed), with no clean-up: the ledger and the
working files stay, the session stays alive, and `finish` runs with `--status needs-input`, one
`--question` per question and one `--kept` per kept file, and no `user choice:` or `not built:` line; the final message starts with
`needs-input:`. A resumed run reads `## Answers` and Settled: when they hold an answer, the questions of the earlier
`needs-input:` exit are closed and the run continues from the ledger at the work item that stopped.
When it holds none, the final message starts with `no-answer:`, the run calls no `finish`, and the
run exits at once.
```

Record the effective `delivery` under Settled; the size check passes it to `cure:split`.

Review cause: `delegation.md` "Agent tier". When the handoff's `delivery` is `commit` (the default),
the generated text carries no pull-request wording.

Clean-up work item: write "The failure and `needs-input` exits skip this item." in place of "The
failure path skips this item."

A Solo exit has (a) without `<rounds>` and `<review cause>`, then the report clause as (b) and the
final-message clause as (c).

## Launch line

Report the absolute path of `<job>/goal.md`.
