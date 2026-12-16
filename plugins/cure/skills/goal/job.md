# Job run

The caller invokes the skill with a handoff file and a job directory. The skill never asks the user
in this mode.

## Input

- The job directory is the handoff's directory. The job id is that directory's name.
- Read the handoff file as the conversation. The caller passes the launch check's report
  (`reference-check`: its table, its `departure:` lines and its `Reference check:` line) and the brief review's two reports (`brief:` lines and the `Brief review:` line), or in place of a report its `not completed` line. Copy a Proposal's `Reason:` as written, its rejected alternative included; `SKILL.md` "Keep rejected options out of the file" applies to options the goal writer itself rejected. A report whose `Reference check:` line says `not run: no web tool` is complete: write that line under Settled word for word, and never start the check again for it. When `goal.md` exists (`rerun-check`), edit it: apply the report as "Questions" states and add its
  line under Settled beside the earlier `not completed` line. A `brief:` fix whose quoted text is no
  longer in `goal.md` becomes a step of the design step.
- Sort the handoff into the goal's blocks (`SKILL.md` "What goes in it"): `## Decisions` lines
  (those with `Source:`) become Decisions, `## Proposals` lines and `## Decisions` lines without `Source:` Proposals, `## Reference` lines
  Reference, run lines of `## Settled` Settled. A handoff without `## Reference` is in the old form:
  copy each `## Settled` line that is not a run line (Estimate, Split, Split cap, Base, Stacked on, Branch,
  Resource risk, Checked) under Proposals with `Reason: as written; handoff in the old form`.
- Read the `CLAUDE.md` files and the `.claude/` of each repository in `repos`. The `CLAUDE.md` files
  are the repository's own and each ancestor directory's up to `$HOME`.
- Read `handoff.delivery`, `handoff.branch`, `handoff.resource-risk`, `split.limit`, `split.factor` and `worktree.root`
  with `cure-job config get <key>` before writing the goal. Each prints JSON. Never read
  `${CURE_JOB_CONFIG:-${XDG_CONFIG_HOME:-~/.config}/cure/config.json}` itself. Do not ask a fork a
  value answers; mark that decision `(default)` under Proposals.
- Branch: when the handoff omits `branch`, apply `handoff.branch` (default `new`). A job with `after`
  and no `branch` uses its predecessor's branch, as `base` does (see "Base per repository");
  `handoff.branch` does not apply. The exception is a handoff whose Settled has `Stacked on <id>:
  overlapping files`: `handoff.branch` applies. `new` gives the job its own branch from `base`: write
  the literal name `<ticket>_<slug>` (`<slug>` without a ticket; a GitHub ticket `#N` is `issue-<N>`),
  the same in every repository. `current` works as `new`, from the base the next bullet sets. Any
  other value is a literal name. Write the resolved name in the goal, never `new` or `current`.
- Base of a job without `after`: the `base` the handoff states. Otherwise, under `current`, the branch
  checked out in the user's checkout of each repository. Otherwise the default branch of each
  repository in `repos`: `git -C <repo> symbolic-ref --short refs/remotes/origin/HEAD` (strip the
  `origin/` prefix), else `gh repo view --json defaultBranchRef -q .defaultBranchRef.name` run in the
  repository. When both fail, write the base as an `## Open` blocker. A job with `after` follows "Base
  per repository".
- Take the repository's build, implement, review and verify agents, its prose reviewer and its PR
  skill from the handoff's `## Tools` section. When the handoff names no prose reviewer, look for one
  in those `CLAUDE.md` files and `.claude/`.
- Copy each `Resource risk:` line of the handoff's Settled into the goal's Settled verbatim. Copy
  each `handoff.resource-risk` entry whose scope matches into Settled as its `text`, marked
  `(default)`, unless the handoff states a risk for the same resource. A scope `all` matches every
  job. A scope `device: <name>` matches a handoff whose `device` value is `<name>`. A scope `repo: <path>` matches a handoff whose `repos` lists `<path>`. Never shorten
  or drop these lines to save characters.
- Copy the handoff's Settled line "Base: the PR branch of split part 1" into the goal's Settled verbatim. `rules.md` keys the base check on it.
- Write `Components:` (path globs of the ticket's components, tests included, and the repository's version and lock files the work must touch) and `Threat model:` (the attacker and trust boundaries of those components on the base) into Settled.
- Find each repository's PR by `gh pr list --head <branch> --state open --json number`, else key its log by branch. When the budget gate of `review-policy.md` "Review log" (a `grant` for each `Review rounds:` Decision of the handoff first, then `status`) refuses the job, write no goal and return `review budget spent: PR #<n>; open: <ids>`. With several repositories, write no goal only when it refuses every PR.
- A handoff with `device: bench` declares bench use. The goal must carry the short-hold claim and
  release (below).

## Base per repository

When the job's row in `cure-job list --json` has `after`, read
`<plugin-root>/skills/goal/base-chain.md` and follow it. Without `after`, see Input.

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
- A work item that launches interactive or `--bg` `claude` (not `claude -p`) in a directory names
  the directory as a literal absolute path under a trusted ancestor.

## Short holds in the goal

`device: bench` does not add `device:bench` to the job's resources. The goal tells the claimant:

- Claim `device:bench` before each step that uses the bench, and `build:<absolute path>` before each
  step that runs `bitbake`, `devtool` or `kas`. Release at the end of the step.
- The rules are in `<plugin-root>/skills/goal/short-holds.md`. The goal repeats none of them and
  names the build directory of each build step.
- Verify steps that use the bench carry their own claim and release in the work items.

## Where it goes

| File | Path |
|---|---|
| Goal | `<job>/goal.md`. The `.notes/` exclusion is skipped for it. |
| Ledger | `.notes/ledger-<slug>.md` in the worktree or slot copy of the handoff's first repository |

A Solo goal has no ledger. Apply the `.notes/` exclusion for the ledger, as the `note` skill
describes. The goal never deletes the job directory.

## Questions

Record each fork in `<job>/goal.md`.

- A fork with options is settled here and never asked: a policy in
  `${XDG_CONFIG_HOME:-~/.config}/cure/question-policies.md` that covers it goes under Decisions as
  `(policy)`, `Source: question-policies.md, <policy>`; any other goes under Proposals as
  `(recommended)`, with its options and reason on one line. A handoff `## Open` item that is a
  blocker (`rules.md` "Asking") stays under `## Open`; settle any other, and a fork `config get`
  does not answer, this way. A base both lookups leave unresolved is a blocker.
- Each `departure:` line of the launch check is settled by its recommended option. Option (1):
  apply its change as a `brief:` fix is applied, to the Work or Proposal text it names; a change
  that needs a source opened or a command run becomes a step of work item 1 or of the design
  step; when it names a pattern for an artifact kind, add `Pattern: <kind>: <pattern>, <URL>
  (launch check)` to the Reference block. Option (2): change nothing. Copy the line under
  Proposals verbatim, ending `Settled: option <n> (recommended); applied.` It stays a Proposal:
  the job's reviewers may raise it. Write the `Reference check: <date>; departures: <n>; sources:
  <URLs>` line under Settled in the same write.
- Each `brief:` line of the brief review: apply its `Fix:` to the text it quotes. A `form` line
  leaves Work and Proposals; a decision whose scope does not cover the outcome moves under
  Proposals with `Reason: brief review: made for <scope>`. A fix that needs work (a source to open,
  a command to run) becomes a step of work item 1 or of the design step, never an edit of
  Decisions or Reference. When a `brief:` line and a `departure:` line name the same text, the
  `departure:` line's option wins. Copy each line under Proposals ending `Settled: applied.` Copy
  each agent's `Brief review:` line under Settled word for word, one per agent. When two `brief:`
  lines quote the same text with different fixes, apply neither; add a step to the design step that
  names both. The fixes get no confirmation pass: the job's review rounds judge the result, at no
  extra pair of Opus runs per job.
- A `not completed` line of the launch check or of the brief review goes under Settled word for
  word, beside any earlier one for the same agent: each line is one run, and `cure-job` counts them.
- A blocker (`rules.md` "Asking") is one `- ` item under a heading spelled exactly `## Open`,
  stating the situation and what the user must do, on one line.
- When the caller passes answers, each answered item moves under Decisions when the answer carries
  the user's quoted words, else under Proposals with `Reason:`. When no item is left, remove the
  `## Open` heading.

After `needs-input`, add the user's answers under Decisions the same way. Then add one line under
Settled: "Run <n>: the questions of the earlier `needs-input` exit are answered above and closed;
continue from `<ledger path>`". Solo: "Run <n>: the questions of the earlier `needs-input` exit are
answered above and closed; earlier work is in the tree".

The line holds for a resume of the kept session and for a new run in a new session.

When a goal is extended after a `done` run, the new Settled line names the commits (`<base>..HEAD`) as the state. The ledger is deleted. In Light and Full it also names the retrospective when that file still exists. Solo has no retrospective.

At run time the worker asks the owning session live with `cure-job ask` ("Asking" in `rules.md`). It takes the `needs-input:` exit only when `ask` exits non-zero or `SendMessage` fails, which happens when the owning session is unreachable.

A job goal's Waiting line reads: "Waiting: asks the owning session with `cure-job ask` and waits with `cure-job await-answer`; takes the `needs-input:` exit only when `ask` or the send fails."

## Template text

Fill `<plugin-root>` with the plugin root from `SKILL.md` and `<id>` with the job id.

The template's read-first line becomes:

```markdown
Before work item 1, read `<plugin-root>/skills/goal/rules.md` and follow it. Read it again after a
context compaction and before an exit.
```

When the goal claims short holds, the line also names `<plugin-root>/skills/goal/short-holds.md`.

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
restates each done-when item with its evidence (after a split, an item a moved work item owns has the branch of its part as its evidence, as `size-check.md` states). An item is unproven only when its proof is
unavailable (a device, a login, a manual check), never when its check ran and failed; give a reason
for each. Keep the goal file and the retrospective; list the retrospective with
`--retro`. Never touch the job directory.

Also done when (a) <turns> turns have passed, or <rounds> rounds ended on a measured failure, or
<review cause>, or `git fetch` or
a tool check failed, or `finish` exited non-zero twice (not counting an exit 1 that names `--pr` or `--retro`), or the
title's outcome is unachievable; and (b) the retrospective's summary, naming the cause, is in the
transcript; and (c) reported as in N+1 with `--status failed`, unless `finish` failed
twice as counted in (a); and (d) the final message starts with `failed:`.

Also done when a question is open that the owning session cannot receive (`ask` failed or the send failed), with no clean-up: the ledger and the
working files stay, the session stays alive, and `finish` runs with `--status needs-input`, one
`--question` per question and one `--kept` per kept file; the final message starts with
`needs-input:`. A resumed run reads Decisions, Proposals and Settled: when it holds an answer, the questions of the earlier
`needs-input:` exit are closed and the run continues from the ledger at the work item that stopped.
When it holds none, the final message starts with `no-answer:`, the run calls no `finish`, and the
run exits at once.
```

When the handoff's Settled has "Estimate: ~N changed lines", record the estimate under Settled in the goal. Record the effective `delivery` under Settled too; the size check passes it to `cure:split`.

Review cause: `delegation.md` "Agent tier", except Full, written whole: "a `MUST-FIX` or
`SHOULD-CONSIDER` is open after the fixes of review round <limit> and their confirmation" (limit: `review-policy.md`). When the handoff's
`delivery` is `commit` (the default), the generated text carries no pull-request wording.

Clean-up work item: write "The failure and `needs-input` exits skip this item." in place of "The
failure path skips this item."

A Solo exit has (a) without `<rounds>` and `<review cause>`, then the report clause as (b) and the
final-message clause as (c).

## Launch line

Report the absolute path of `<job>/goal.md` and its `wc -c` count.
