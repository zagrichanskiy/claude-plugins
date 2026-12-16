# Review policy

`<plugin-root>` is this file's path without its trailing `/skills/goal/review-policy.md`. Light and Full
jobs follow it. Solo has no review.

## Roster

Round 1 dispatches `reviewer`, `designer` and the agents the table adds for each kind present. A kind is
present when a changed file (`git diff --name-only <base-ref>...HEAD`) falls in it. A file falls in the
first kind of this order that it matches.

| Kind | A changed file matches | Adds |
|---|---|---|
| CI | `.github/workflows/**`, `.gitlab-ci.yml`, `Jenkinsfile`, `.circleci/**`, `azure-pipelines.yml` | `architect` |
| tests | a path part `test`, `tests`, `__tests__`; a name `test_*`, `*_test.*`, `*.spec.*`, `*.test.*` | none |
| manifests and build | `*.yaml`, `*.yml`, `*.toml`, `*.json`, `*.tf`, `*.lock`, `Dockerfile*`, `requirements*.txt`, `kustomization.*`, `CMakeLists.txt`, `*.cmake`, `meson.build`, `Makefile`, `*.bb`, `*.bbappend`, `*.bbclass`, `*.inc`, `*.conf` | `architect` |
| documents | `*.md`, `*.rst`, `*.adoc`, `docs/**` | the prose reviewer the goal names |
| UI | `*.tsx`, `*.jsx`, `*.vue`, `*.svelte`, `*.css`, `*.scss`, `*.html`, `templates/**` | `ui-reviewer`, `ux-reviewer` |
| code | every other file | none |
| security-relevant | any kind: a changed path or an added line (`git diff -U0`) matches, case-insensitive, `auth\|secret\|token\|credential\|password\|crypt\|\btls\b\|\bssl\b\|rbac\|permission\|\bkey\b\|chmod\|sudo\|subprocess\|\bexec\b\|pickle\|deserial\|jwt\|oauth\|ssh\|cors\|csrf` | `security-expert` |

- Rounds 2..N: `reviewer`, `designer`, and each other roster agent with an open finding.
- `reference-check` runs in round 1 as `rules.md` "Proposal-blind review" states.
- The orchestrator runs `review-change` with the lines `Roster: <plugin-root>/skills/goal/review-policy.md`
  and `Decision log: <path of log.md>`. The model adds no agent and drops none, except one the goal's Tools section names. In a round with a
  `Round:` line the orchestrator passes the agents of the rule above as the caller's list.

## Review log

One log per PR, outside the CLI state root: `~/.claude/cure-reviews/<owner>/<repo>/pr-<n>/log.md`. Each
round's per-agent report is saved beside it as `r<k>-<agent>.md`. Before the PR exists the directory is
`branch-<branch, "/" written "__">/`; the session renames it when it creates the PR. A PR's jobs run on
one machine, the dispatcher's.

- The session that runs the goal writes it, with `Bash` heredocs, and copies each report after the merge.
- Frontmatter: `pr:`, `limit:`, `rounds-used:`, `decisions:` (one entry per applied `Review rounds:`
  Decision: its Source quote and k). The session rewrites the frontmatter through a temporary file and
  `mv`, never in place.
- Each round appends a block `## Round <k>: job <id>, PR #<n>, base <reviewed-base>, through <commit>,
  pushed: yes|no`. `through` is the commit that holds the round's reviewed change and none of its fixes.
  When that change is uncommitted, the session commits it (the commit-message bullet of `rules.md`)
  before the fix step; the fixes are new commits after it, and a commit a block names is not amended
  after the block is written. Until that commit exists, the round's diff file adds `git diff HEAD` and
  `git diff --no-index /dev/null <file>` for each untracked file. Its rows are decisions (`| context | decision | status |`), not finding text. The
  session sets `pushed: yes` after the push. After each size check it appends `Size: <PR diff lines>,
  <files> files`.
- A round counts in `rounds-used` once its merged findings are written. A resumed job repeats a round
  that is not written.
- A row binds every reviewer, in one wording used for rows only (the brief's `Decision log:` line,
  `reviewer.md`, `designer.md`): do not raise or reverse it, except a behaviour defect (a bug, a security
  hole or data loss) in a scenario the row did not consider; cite the row. A Decision of the goal has no
  such exception. Such a defect supersedes the row by a new row that cites the old one. Any other finding that
  contradicts a row is dropped.
- Work item 1 reads the log. A PR that is open with no log gets one (`rounds-used: 0`) and the gap goes to
  the ledger, a retrospective `Wn` row and the finish report. A log whose PR is merged or closed is
  renamed `pr-<n>.closed` and not counted. `cure:split` `apply` writes a log for each part's PR with the
  parent's rounds and rows, and renames `branch-<branch>/` for part 1.

## Rounds across jobs

- `limit:` is min(`reviews.<tier>`, or the higher Light count of the repository's `CLAUDE.md`, 3) rounds,
  round 1 included. It is written when the log is created. Later jobs use the written value. No other
  count applies.
- Round 1 reviews the whole change (`<base-ref>...HEAD` and the working tree) once per PR. A later job's
  change is `git log -p --first-parent --no-merges <reviewed-through>..HEAD`, then `git diff HEAD` of the
  working tree, then `git diff --no-index /dev/null <file>` for each untracked file, all written to the
  round's diff file (the one definition of the range; `update-branch` merges list no base commit), and its first round is round
  `rounds-used` + 1. Work item 1 runs `git merge-base --is-ancestor <reviewed-through> origin/<branch>`;
  on failure the rounds still count and the diff base is the `through` of the last block with
  `pushed: yes`.
- Rounds 2..N dispatch the agents of "Roster". Each gets `Previous: <its own r<k>-<agent>.md>`. The change under review is the caller's `Target: <range>`.
- A job with `rounds-used` >= `limit` runs the confirmation pass of `rules.md` "Review round" only. A job
  whose work adds more than fixes of logged findings runs one round 1 over its own commits, counted in
  the log.
- A job with several PRs counts per PR. Round k dispatches for the PRs with k <= `limit`; a PR at the
  limit gets the confirmation pass only.
- Before a job is created on a PR's branch (`cure:goal` job mode at `draft`; the gap-fix job of
  `dispatch`), a log with `rounds-used` >= `limit` and no `Review rounds:` Decision absent from its
  `decisions:` starts no job (with several PRs, only when every PR is at its limit). The creator reports
  in one line that the PR's review budget is spent, with the open findings. It is a report, not a
  question. Only a user Decision `Review rounds: <k> more, fix-only. Scope: PR #<n>. Source: «…»` adds k to
  `limit`; those rounds are fix-only. A `Review rounds:` Decision whose Source is already in `decisions:`
  adds nothing. Work item 1 adds k to `limit` and records the Decision.

## Boundary

- Goal Settled: `Components: <path globs of the ticket's components, tests included>` and
  `Threat model: <the attacker and the trust boundaries of those components on the base>`. Without a
  `Threat model:` line, round 1's `security-expert` states the boundary; it becomes log row D1.
- The goal writer's `Components:` includes the repository's version and lock files the work must touch.
- After each writing agent the session lists `git diff --name-only HEAD` plus
  `git ls-files --others --exclude-standard` (the agent's uncommitted output only) and checks the paths
  against `Components:`. A tracked path outside it is restored with the `restore` operation (`git.md`:
  `git restore --source=HEAD --staged --worktree -- <paths>`; committed work is never touched). An
  untracked one is reported and left out of the commit's paths (never deleted). Both go to the ledger and
  the finish report.
- A committed path outside `Components:` (listed by `git log --first-parent --no-merges --name-only
  --format= <base commit>..HEAD`) is reported, never restored.
- A finding beyond the boundary is marked `beyond boundary` and ranked `NITPICK` (`security-expert`
  grades it `low`; it does not affect the verdict). It is not fixed. It goes to the log and the finish
  report.

## Size budget

- `Estimate: ~N changed lines, M files` is the budget (M is the goal's value when present, else the consult's count recorded in the ledger); tests and lock files count
  (`sizing.md`). `split.limit` is the split trigger.
- A diff past the budget at the size check: the reason goes to a retrospective `Wn` row and the PR body.
- A dependency is refused as `sizing.md` states.

## Tests

- Tests cover only the code the change writes. A service deployed from a third-party chart or package is
  verified by the deployer's health checks plus one smoke test, not by tests of the vendor's or the
  platform's behaviour. The reference pattern: Flux `wait` health checks
  (https://fluxcd.io/flux/components/kustomize/kustomizations/#health-checks) and the `helm test` smoke
  test (https://helm.sh/docs/topics/chart_tests/). They are examples of the pattern; no tool is required.
- `tests` is an artifact kind of the brief's `Reference:` block (`dispatch/fields.md` "Reference per
  artifact kind"). Reviewers judge a test plan against that pattern and reject a plan that departs from it.
- In round 1 `designer` refuses a test of vendor or platform behaviour (a `MUST-FIX` in its assessment).

## Stop

A `MUST-FIX` or `SHOULD-CONSIDER` still open after round `limit` and its confirmation ends the job. The
job pushes its new commits, then takes the failure exit with each open finding as
`<id>: <rank>: <file:line>: <why it is open>` in the retrospective Outcome, the final message, the
`finish` report and the log. It starts no further round, never calls the change clean and asks no
question.
