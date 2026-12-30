# Size check

`<plugin-root>` below is this file's path without its trailing `/skills/goal/size-check.md`.

Compare each repository's PR diff with the cap (`split.limit`: the Settled line "Split cap", else
`<plugin-root>/bin/cure-job config get split.limit`) twice. The check asks the user nothing.

| When | Measured | Over the cap |
|---|---|---|
| After the tests pass, before the job's first review round | `git diff --shortstat $(git merge-base <base-ref> HEAD)`, so uncommitted work counts, plus the untracked lines, excluding the paths of the dirty-tree baseline (`sizing.md`) | The author agent drops each change of this job that no plan step or table row needs, never a test. Measure again and record both counts. Still over: record an expected split and start round 1 on the whole branch. Cut nothing, push nothing. |
| After the last review round and the final commit, before the push (the size-check work item) | The PR diff below | Call `cure:split` as below. |

A direct run has no table: there the measure is its work items. `delivery: commit` takes both
measurements. A later job on an open PR measures the whole PR diff the same way.

- After a split, `finish` passes `--pr` for each part's pull request, and the final message names each
  part, its branch and its pull request. The split is reported, never asked.
- The PR diff is the insertions plus deletions of `git diff --shortstat <base-ref>...<branch>`,
  committed refs only. `<base-ref>` is the local `<base>` when `<base>` is a predecessor's branch or
  Settled says "Base: the PR branch of split part 1"; else `origin/<base>` when it exists; else the
  local `<base>`. After the `--onto` rebase of work item 1's rules it is `origin/<default branch>`. Record the PR diff in the ledger.
- Call `cure:split` for each repository where the PR diff passes the cap, one call per
  repository, whatever the job's own diff, when `<plugin-root>/bin/cure-job list --json` shows no
  job whose `after` is this job. Otherwise the `Wn` row names the unmet condition, the retrospective
  is written and the job delivers its single branch.
- Compute R = PR diff − cap.
- The call passes the repository, the branch, the base ref, the base commit item 1 recorded, the
  delivery, the cap, R, the part tickets earlier calls of this job created (part number and id) and the plan's steps (each with files and tests).
  `cure:split` cuts the PR diff into as many parts as the cap needs. Record the tip of `<branch>`
  before the call.
- `pr`: the push and the pull requests are those of `cure:split`. When it stops before it pushes
  `<branch>`, it has rolled `<branch>` back to the recorded tip (its section "Roll back"). The job
  checks that `git -C <repo> branch --show-current` prints `<branch>` and that
  `git -C <repo> rev-parse <branch>` prints the recorded tip. Then it pushes and opens its single
  PR as planned. A failed check or a failed rollback takes the failure exit, and the job pushes
  nothing. When `cure:split` pushed `<branch>` and then failed, the job takes the failure exit with
  `--pr` for each pull request opened, pushes nothing further and names the work as left on the
  local stacked branches. The retrospective records why the split stopped. The report names any
  ticket `cure:split` created.
- `commit`: `cure:split` creates the stacked branches locally, with no ticket and no push, and the
  report names them. When it stops, the job runs the same two checks, then delivers its single
  branch. A failed check takes the failure exit.
- `cure:split` stops at its check 4 (a part of the chain is still over the cap after one re-cut): it
  has changed no branch. The job adds a `Wn` row naming the overrun in changed lines and delivers
  its single branch.
- After a successful split, re-run each done-when check that a moved plan step owns on the branch of
  the part the split report maps the step to (`qa` for a test run). The item counts as delivered
  when the check passes there, and the final message names that branch as evidence. A check on
  `<branch>` that fails only because the work moved is not a failure cause.
