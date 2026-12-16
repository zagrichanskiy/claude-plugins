# Review policy

`<plugin-root>` is this file's path without its trailing `/skills/goal/review-policy.md`. Light and Full
jobs follow it. Solo has no review.

## Roster

A full review dispatches `reviewer`, `designer`, the prose reviewer the goal's Tools section names (it
reviews the commit message and the PR text each round) and the agents the table adds for each kind
present. A kind is present when a changed file (`git diff --name-only <base-ref>...HEAD`) falls in it. A
file falls in the first kind of this order that it matches.

| Kind | A changed file matches | Adds |
|---|---|---|
| CI | `.github/workflows/**`, `.gitlab-ci.yml`, `Jenkinsfile`, `.circleci/**`, `azure-pipelines.yml` | `architect` |
| tests | a path part `test`, `tests`, `__tests__`; a name `test_*`, `*_test.*`, `*.spec.*`, `*.test.*` | none |
| manifests and build | `*.yaml`, `*.yml`, `*.toml`, `*.json`, `*.tf`, `*.lock`, `Dockerfile*`, `requirements*.txt`, `kustomization.*`, `CMakeLists.txt`, `*.cmake`, `meson.build`, `Makefile`, `*.bb`, `*.bbappend`, `*.bbclass`, `*.inc`, `*.conf` | `architect` |
| documents | `*.md`, `*.rst`, `*.adoc`, `docs/**` | none |
| UI | `*.tsx`, `*.jsx`, `*.vue`, `*.svelte`, `*.css`, `*.scss`, `*.html`, `templates/**` | `ui-reviewer`, `ux-reviewer` |
| code | every other file | none |

The security-relevant check runs apart from the table and adds `security-expert` to the set of the first-match
kind. It applies to the files of the kinds CI, tests, manifests and build, and code: such a file is
security-relevant when its path or an added line (`git diff -U0`) matches this pattern (`grep -Ei`, ERE):

```
\b(auth\w*|secret\w*|token\w*|credential\w*|passw\w*|crypt\w*|tls|ssl|rbac|permission\w*|keys?|chmod|sudo|subprocess|exec|pickle|deserial\w*|jwt|oauth\w*|ssh|cors|csrf)\b
```

- A full review is the review of a PR's whole change, or of a later job's own new commits on the PR. It
  runs the set above and `reference-check` (`rules.md` "Proposal-blind review"), carries no `Round:` line and
  counts as one round.
- A round with a `Round:` line dispatches `reviewer`, `designer`, the prose reviewer, and each other roster
  agent with an open finding. The model adds no agent and drops none.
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
| `init --limit <N>` | A new branch or PR whose log does not exist (`--branch` until the PR exists) |
| `attach-pr --branch <branch> --pr <n>` | The session creates the PR |
| `round --job <id> --base <reviewed-base> --through <commit> --report <agent>=<path> ...` | The round's merged findings are written. `--report` carries each agent's report and `reference-check=<path>`; `through` is the commit that holds the reviewed change and none of its fixes. A repeat of the last round adds nothing |
| `pushed --through <commit>` | After the push |
| `decide --context <text> --decision <text> [--supersedes <id>]` | A row of a round; it prints its id |
| `grant --rounds <k> --source <quote>` | A user `Review rounds:` Decision |
| `open-findings --file <path>` | The stop |
| `close` | The PR is merged or closed |
| `status [--expect-existing] [--json]` | Work item 1, the budget gate |

- When the reviewed change is uncommitted, the session commits it (the commit-message bullet of `rules.md`)
  before the fix step, then runs `round`. The fixes are new commits after it; a commit a `round` names is
  not amended. Until that commit exists, the round's diff file adds `git diff HEAD` and
  `git diff --no-index /dev/null <file>` for each untracked file. A resumed job repeats a round whose
  `round` call did not run.
- A row binds every reviewer, in one wording used for rows only (the brief's `Decision log:` line,
  `reviewer.md`, `designer.md`): do not raise or reverse it, except a behaviour defect (a bug, a security
  hole or data loss) in a scenario the row did not consider; cite the row. A Decision of the goal has no
  such exception. Such a defect supersedes the row by a new row (`--supersedes`) that cites the old one. Any
  other finding that contradicts a row is dropped.
- Budget gate. `review-log status --repo <owner/repo> --pr <n> --expect-existing` (an open PR) or `--branch
  <branch>` returns the one definition of "budget spent":

  | Exit | State | Meaning |
  |---|---|---|
  | 0 | open | Rounds used are below `limit`, or no log exists for a branch with no PR |
  | 3 | spent | Rounds used are at or above `limit` |
  | 4 | missing | An open PR has no log: treated as spent; the gap goes to the ledger, a retrospective `Wn` row and the finish report |
  | 5 | closed | The PR is merged or closed; the log is not counted |

  A spent budget (exit 3 or 4) means the confirmation pass of `rules.md` "Review round" only. A job whose
  work is fixes of logged findings is refused on a spent budget; a job whose work is new gets a full
  review of its own commits, then the confirmation pass. A `delivery: commit` job keys its log by branch.
  The refusal is a report with the open findings (`open_findings` of `status --json`), never a question. Only a user Decision `Review rounds: <k> more, fix-only. Scope:
  PR #<n>. Source: «…»` adds rounds (`grant`, once per source, run before `status`); those rounds are fix-only.
- `cure:split` `apply` creates, for each part's PR, a log with `init`, the parent's `round` entries and
  `decide` rows, and moves the log of the branch to part 1's PR with `attach-pr`.

## Rounds across jobs

- `limit` is min(`reviews.<tier>`, or the higher Light count of the repository's `CLAUDE.md`, 3) rounds,
  a full review included; `init --limit` writes it. Later jobs use the logged value. No other count
  applies.
- Range: the change under review. For a PR's whole change it is `git log -p --first-parent --no-merges
  <base-ref>..HEAD`; for a later round or a later job's own commits it is the same with
  `<reviewed-through>..HEAD` (`last_through` of `status --json`). Then `git diff HEAD` of the working tree
  and `git diff --no-index /dev/null <file>` for each untracked file. The orchestrator writes it to the
  round's diff file and passes the file as `Diff:` beside `Target: <range>`. Work item 1 runs
  `git merge-base --is-ancestor <reviewed-through> origin/<branch>`; on failure the rounds still count and the
  diff base is `last_pushed_through`.
- A full review is the first round of a PR and of each later job's new work; its number is `rounds_used` + 1.
  It runs once per PR for the PR's whole change.
- Rounds 2..N dispatch the agents of "Roster". Each gets `Previous: <its own r<k>-<agent>.md>`. The change under review is the caller's `Target: <range>` and its `Diff:` file.
- A job with several PRs counts per PR. Round k dispatches for the PRs with k <= `limit`; a PR whose
  budget is spent gets the confirmation pass only.
- The gate runs where a job is created on a PR's branch (`cure:goal` job mode at `draft`; the gap-fix job of
  `dispatch`; the dispatcher's goal step): with several PRs, a job is refused only when every PR's budget is spent.

## Boundary

- Goal Settled: `Components:` `<path globs of the ticket's components, tests included>` and
  `Threat model:` `<the attacker and the trust boundaries of those components on the base>`. In a full
  review `security-expert` validates the `Threat model:` line against the change and the base; a disagreement
  is a finding. The line binds as decision row D1 (`review-log decide`) only after that validation. Without
  the line, its statement of the boundary becomes D1.
- The goal writer's `Components:` includes the repository's version and lock files the work must touch.
- After each writing agent the session lists `git diff --name-only HEAD` plus
  `git ls-files --others --exclude-standard` (the agent's uncommitted output only) and checks the paths
  against `Components:`. A path outside it, tracked or untracked, is reported and left out of the staged
  paths of the `commit` operation; nothing is discarded or deleted. It goes to the ledger and the finish
  report.
- A committed path outside `Components:` (listed by `git log --first-parent --no-merges --name-only
  --format= <base commit>..HEAD`) is reported only.
- A finding beyond the boundary is marked `beyond boundary` and ranked `NITPICK` (`security-expert`
  grades it `low`; it does not affect the verdict). It is not fixed. It goes to the decision log and the finish
  report.

## Size budget

- `Estimate: ~N changed lines, M files` is the budget (M is the goal's value when present, else the consult's
  count recorded in the ledger); tests and lock files count (`sizing.md`). `split.limit` is the split trigger.
- A diff over N lines: drop the changes unrelated to the ticket first, never the tests; when the PR diff is
  still over `split.limit`, `cure:split` cuts it (stacked parts, by files, horizontal or vertical). The reason goes to
  a retrospective `Wn` row and the PR body.
- Files over M: a `Wn` row and the PR body state the reason.
- A dependency is refused as `sizing.md` states.

## Tests

- Tests cover only the code the change writes. A service deployed from a third-party chart or package is
  verified by the deployer's health checks plus one smoke test, not by tests of the vendor's or the
  platform's behaviour. The reference pattern: Flux `wait` health checks
  (https://fluxcd.io/flux/components/kustomize/kustomizations/#wait and #health-checks) and the `helm test` smoke
  test (https://helm.sh/docs/topics/chart_tests/). They are examples of the pattern; no tool is required.
- `tests` is an artifact kind of the brief's `Reference:` block (`dispatch/fields.md` "Reference per
  artifact kind"). Reviewers judge a test plan against that pattern and reject a plan that departs from it.
- In a full review `designer` refuses a test of vendor or platform behaviour (a `MUST-FIX` in its assessment).

## Stop

A `MUST-FIX` or `SHOULD-CONSIDER` still open after round `limit` and its confirmation ends the job. Under
`delivery: pr` the job pushes its new commits first. It takes the failure exit with each open finding as
`<id>: <rank>: <file:line>: <why it is open>` in the retrospective Outcome, the final message, the
`finish` report and `review-log open-findings --file <path>`. It starts no further round, never calls the
change clean and asks no question.
