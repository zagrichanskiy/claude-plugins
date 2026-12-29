# Review policy

`<plugin-root>` is this file's path without its trailing `/skills/goal/review-policy.md`. Light and Full
jobs follow it. Solo has no review.

## Roster

A full review always dispatches `reviewer`, `designer` and `architect`, the prose reviewer the goal's Tools
section names (it reviews the commit message and the PR text each round) and the agents the table adds for
each kind present. `designer` and `architect` each review every file of the round's change (Range), tests,
CI workflows, manifests, scripts and documents included, and report one row per file (`core.md` "Job review
rounds"); no kind gates either of them. A kind is present when a path of the round's Diff file falls in it.
A file falls in the first kind of this order that it matches.

| Kind | A changed file matches | Adds |
|---|---|---|
| CI | `.github/workflows/**`, `.gitlab-ci.yml`, `Jenkinsfile`, `.circleci/**`, `azure-pipelines.yml` | none |
| tests | a path part `test`, `tests`, `__tests__`; a name `test_*`, `*_test.*`, `*.spec.*`, `*.test.*` | none |
| manifests and build | `*.yaml`, `*.yml`, `*.toml`, `*.json`, `*.tf`, `*.lock`, `Dockerfile*`, `requirements*.txt`, `kustomization.*`, `CMakeLists.txt`, `*.cmake`, `meson.build`, `Makefile`, `*.bb`, `*.bbappend`, `*.bbclass`, `*.inc`, `*.conf` | none |
| documents | `*.md`, `*.rst`, `*.adoc`, `docs/**` | none |
| UI | `*.tsx`, `*.jsx`, `*.vue`, `*.svelte`, `*.css`, `*.scss`, `*.html`, `templates/**` | `ui-reviewer`, `ux-reviewer` |
| code | every other file | none |

The security-relevant check runs apart from the table and adds `security-expert` to the set of the first-match
kind. It applies to the files of every kind except documents: such a file is security-relevant when its
path or an added line (`git diff -U0`) matches this pattern (`grep -Ei`, ERE; a case-insensitive substring
match, no word boundaries):

```
auth|secret|token|credential|passw|crypt|tls|ssl|rbac|permission|key|chmod|sudo|subprocess|exec|pickle|deserial|jwt|oauth|ssh|cors|csrf
```

A full review also adds `security-expert` whenever the run states a `Threat model:`.

- A full review is the review of a PR's whole change, or of a later job's own new commits on the PR: the
  first round of a PR and of each later job's new work. It runs once per PR for the PR's whole change,
  runs the set above, carries no `Round:` line and counts as one round, numbered `rounds_used` + 1.
- A round with a `Round:` line dispatches `reviewer`, `designer`, `architect`, the prose reviewer, and each
  other roster agent with an open finding. The model adds no agent and drops none. These agents re-check only
  the previous round's fixes and findings.
- Before each round the orchestrator writes the rows of `review-log status --json` (`decisions`) as lines
  `<id> | <context> | <decision>` to `.notes/<slug>-decisions.md`. It runs `review-change` with the lines
  `Roster: <plugin-root>/skills/goal/review-policy.md`, `Decision log: <that file>` and `Report dir:` (the `dir` of
  the status); in a round with a `Round:` line it passes the agents of the rule above as the caller's list.

## Review log

`cure-job review-log` (`<plugin-root>/bin/cure-job review-log <action> ...`) keeps one append-only log per
PR under the CLI state root, and per branch before the PR exists. The key of every action is
`--repo <owner/repo>` and `--pr <n>` or `--branch <branch>`. The session that runs the goal calls it; no
file of the log is written by hand. The limit, the rounds used and the pushed state are derived from it.

| Action | When |
|---|---|
| `init --limit <N>` | A new branch whose log does not exist (`--branch` only; `--pr` is refused) |
| `adopt` | An open PR with no log (gate exit 4): creates the log spent; `grant` can then raise it |
| `attach-pr --branch <branch> --pr <n>` | The session creates the PR; a no-op when no log exists |
| `round --job <id> --base <reviewed-base> --through <commit> --report <agent>=<path> ...` | The round's merged findings are written. `--report` carries each agent's report; `through` is the commit that holds the reviewed change and none of its fixes. A repeat of the last round adds nothing |
| `pushed --commit <HEAD> --checkout <worktree>` | After the push |
| `decide --context <text> --decision <text> [--supersedes <id>]` | A row of a round; it prints its id |
| `grant --rounds <k> --source <quote>` | A `Review rounds:` line quoted verbatim from the handoff or the goal (Settled, `## Answers` or a Decision); never for a round the job wants itself |
| `open-findings --file <path>` | The stop |
| `close` | The PR is merged or closed |
| `status [--expect-existing] [--json]` | Work item 1, the budget gate |

- When the reviewed change is uncommitted, the session commits it (the commit-message bullet of `rules.md`)
  before the fix step, then runs `round`. The fixes are new commits after it; a commit a `round` names is
  not amended. Until that commit exists, the round's diff file adds `git diff HEAD` and
  `git diff --no-index /dev/null <file>` for each untracked file. A resumed job repeats a round whose
  `round` call did not run.
- A row binds every reviewer (the brief's `Decision log:` line, `reviewer.md`, `core.md` "REVIEW"): do
  not raise or reverse it, except a behaviour defect (a bug, a security hole or data loss) in a scenario
  the row did not consider; cite the row. A Decision of the goal, or the user's own words, has no such
  exception. Such a defect supersedes the row by a new row (`--supersedes`) that cites the old one. Any
  other finding that contradicts a row is dropped.
- Budget gate. The sequence, run in this order: `review-log attach-pr` when a log exists for the branch of an
  open PR; `review-log status --repo <owner/repo> --pr <n> --expect-existing` (an open PR) or `--branch
  <branch>`; `review-log adopt --repo <owner/repo> --pr <n>` on exit 4; `review-log grant` for each
  `Review rounds:` line of the handoff or the goal (once per source); `status` again. The last `status`
  returns the one definition of "budget spent":

  | Exit | State | Meaning |
  |---|---|---|
  | 0 | open | Rounds used are below `limit`, or no log exists for a branch with no PR |
  | 3 | spent | Rounds used are at or above `limit` |
  | 4 | missing | An open PR has no log: `adopt` creates it spent, and the sequence goes on; the gap goes to the ledger, a retrospective `Wn` row and the finish report |
  | 5 | closed | The PR is merged or closed; the log is not counted |
  | 1 | error | Take the failure exit |

  A spent budget (exit 3 or 4) means the confirmation pass of `rules.md` "Review round" only. A job on a
  spent budget is refused, whether its work is fixes of logged findings or new work. The refusal is a
  report with each open finding and its class (`open_findings` of `status --json`, or, when it is
  null, each finding of the last round's reports that the PR's head still holds; "Stop"; for a file
  without classes, from the finding's text), never a question. Only a line `Review rounds: 2 more. Scope:
  PR #<n>, finding <id> of round <k>. Source: «…»` adds rounds (`grant`, with the whole line as
  `--source`). The finding is an open false statement or behaviour defect; one seen after the stop is named
  in a few words in place of the id. `Source:` quotes the user, a standing rule in their `CLAUDE.md`
  included. For any other open finding no line is written, no round starts, and the user gets the list. The
  user's own words that name another number or reason hold. The first granted round is
  a full review when the job's work is new, else a re-check. A `delivery: commit` job keys its log by
  branch.
- `cure:split` `apply`: part 1 keeps the parent's log (its branch is the parent's). Parts 2..n run
  `review-log fork --repo <owner/repo> (--from-pr <n> | --from-branch <branch>) --branch <part branch>`, which
  copies every parent event (init or adopt, grants, rounds, decisions, report files), then `attach-pr` when the
  part's PR opens.

## Rounds across jobs

- `init --limit` writes `limit` (`delegation.md` "Agent tier"), a full review included. Later jobs use
  the logged value. No other count applies.
- Range: the change under review. For a PR's whole change it is `git log -p --first-parent --no-merges
  <base-ref>..HEAD`; for a later round or a later job's own commits it is the same with
  `<reviewed-through>..HEAD` (`last_through` of `status --json`). Then `git log --remerge-diff -1 <merge>` for
  each merge commit in the range, then `git diff HEAD` of the working tree
  and `git diff --no-index /dev/null <file>` for each untracked file. The orchestrator writes it to the
  round's diff file `.notes/<slug>-r<N>.diff` and passes the file as `Diff:` beside `Target: <range>`. The
  files of a round's change are the paths of the `diff --git` headers of that Diff file. Work item 1 runs
  `git merge-base --is-ancestor <reviewed-through> origin/<branch>`; on failure the rounds still count and the
  diff base is `last_pushed_through`.
- Rounds 2..N dispatch the agents of "Roster". Each gets `Previous: <its own r<k>-<agent>.md>`. The change under review is the caller's `Target: <range>` and its `Diff:` file.
- A job with several PRs counts per PR. Round k dispatches for the PRs with k <= `limit`; a PR whose
  budget is spent gets the confirmation pass only.
- The gate runs where a job is created on a PR's branch (`cure:goal` job mode at `draft`; the gap-fix job of
  `dispatch`; the dispatcher's goal step): with several PRs, a job is refused only when every PR's budget is spent.

## Boundary

- `Components:` `<path globs of the ticket's components, tests included>` and `Threat model:` `<the
  attacker and the trust boundaries of those components on the base>` are stated by the plan in a job
  run (`rules.md`) and under Settled in a direct run. In a full review `security-expert` validates the
  `Threat model:` line against the change and the base; a disagreement is a finding. The line binds as
  decision row D1 (`review-log decide`) only after that validation. Without the line, its statement of
  the boundary becomes D1.
- `Components:` follows the accepted plan and includes the repository's version and lock files the
  work must touch.
- After each writing agent the session lists `git diff --name-only HEAD` plus
  `git ls-files --others --exclude-standard` (the agent's uncommitted output only) and checks the paths
  against `Components:`. A path outside it, tracked or untracked, is reported and left out of the staged
  paths of the `commit` operation; an untracked path is not deleted. A tracked path is saved with
  `git -C <repo> diff --binary -- <paths> > .notes/<slug>-<repo>-outside-<n>.patch` (one patch per save; `n`
  is the next unused number, never an overwrite), then restored with the `restore` operation of `git.md`,
  only for paths not in the dirty-tree baseline. The ledger and the finish report name every patch.
- A committed path outside `Components:` (listed by `git log --first-parent --no-merges --name-only
  --format= <base commit>..HEAD`) is reported only.
- A finding beyond the boundary is marked `beyond boundary` and ranked `NITPICK` (`security-expert`
  grades it `low`; it does not affect the verdict). It is not fixed. It goes to the decision log and the finish
  report.

## Tests

- Tests cover only the code the change writes. A service deployed from a third-party chart or package is
  verified by the deployer's health checks plus one smoke test, not by tests of the vendor's or the
  platform's behaviour. No tool is required.
- In a full review `designer` refuses a test of vendor or platform behaviour (a `MUST-FIX` in its assessment).

## Stop

A finding is open when it is a `MUST-FIX` or `SHOULD-CONSIDER` that remains after round `limit` and its
confirmation. The confirmation brief asks the agent that keeps it open for its class; a finding without
one counts as a behaviour defect.

| Class | Meaning | The job |
|---|---|---|
| `false statement` | A text says what the code, the configuration, its source or the user's words contradict | fails: under `delivery: pr` it pushes its new commits, then takes the failure exit |
| `behaviour defect` | A bug, a security hole or data loss | fails, as above |
| `other` | Every other finding | delivers and ends `done`, unless a done-when item fails |

Every open finding, of any class, is one line `<id>: <rank>: <class>: <file:line>: <why it is open>` in
the retrospective Outcome, the final message and `review-log open-findings --file <path>`, and in a job
one `finish --question` of the form `not built: fix of <id> (<class>, <file:line>): <the finding>; loses: <what>;
done-when: <n or none>`. No further round starts, the change is never called clean and no question is
asked.
