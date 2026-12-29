# Dispatcher flows

## Goal and approval

1. Run the budget gate of each PR (`review-policy.md` "Review log" "Budget gate"; the key as `job.md` finds it). When it refuses the job, for every PR of the job: run `cure-job close <id>`, Tell origin, kind `budget`, and write no goal. Otherwise run the Repository check of `${CLAUDE_PLUGIN_ROOT}/knowledge/dispatcher/checks.md`, then run `cure:goal` in job mode on the handoff, also for a `held` job; it writes `<job>/goal.md` (`skills/goal/job.md` "Questions"). The same close follows a returned `review budget spent: …`.
2. When the row's `open` is above 0, settle each `## Open` item that "Asking" settles, through `cure:goal`, for every tier and route. In `draft`, ask nothing: the `ask-approval` element that `next --json` returns after the goal write carries the route, and its procedure asks the blockers, on route `dispatcher` in the question round, on route `origin` as the `ask-approval` row states. Pass the answers to `cure:goal`.
3. Run the other checks of `checks.md`. Run all checks on every wake that may approve or launch. Fix a failing tool or ask the user. Fix a failure you can fix yourself (a missing clone; a first repository that holds none of the change's edits, by re-dispatch when the job has an origin) and report the fix; do not ask. Ask the user, with the "Check answers", when no permission rule allows a classifier-gated action the goal needs.
4. Print a 3-line summary: the outcome; the tier and repository; the done-when count and the delivery (`commit` or `pr`), plus each classifier-gated action the goal needs (for example `git commit --amend`, force-push, device power).
5. Approve. When `open` is 0 and every check passed on this wake (a failure fixed, or settled as `(policy)` or `(recommended)`, counts as passed), run `cure-job approve <id> --by auto` after the checks and after any `goal.md` edit they cause, for every tier and route. Send no approval request. On exit 1 for a config error, follow `config-error` in `actions.md`. On exit 1 with `goal.md was written by cure`, follow the dispatcher Rules (skip the job for this wake). On exit 1 with `goal.md is tier Solo with delivery pr`, run `cure:goal` once to rewrite the goal at tier Light, then approve again; a second refusal is a failure handled like the other approve failures.
6. Write every answer into `goal.md` through `cure:goal` before `approve`: a later edit revokes the approval.
7. Launch an `approved` job with `cure-job launch <id>`, or `-- --permission-mode <mode>` when the goal's Rules state one. Show the output. On a missing-plugin-path exit 1, follow "Answer and resume" step 4. On exit 1 with `error: no free slot: ...`, the job waits: it stays `approved`, ask nothing, and launch it again when a job in a slot becomes `done`, `failed` or `abandoned`. When a repository of `repos` has no clone at its path and the handoff gives its URL, clone it there with `git clone <url>`, report it, run the checks again and launch again. Without a URL, show the error and ask. Any other slot error needs the user: show it and ask.

Before `launch`, when the target checkout has uncommitted changes and the user gave no instruction, launch: the job's worktree or slot starts from committed history and does not see them. Say so in the summary line.

States: `held` waits for an unmet `after` and holds nothing. `awaiting-approval` has a goal and no valid approval. A job claims no repository: jobs on one repository run in parallel, each in its own worktree or slot. Only a change of the `goal.md` digest revokes an approval; to withdraw one, close the job or re-draft the goal. A `needs-input` job and later runs need no approval. `awaiting-answer` is a working job that asked its owning session; it is alive and the dispatcher keeps launch, resume, liveness and the queue.

## Asking

With route `origin`, send each ask-approval (only its blockers), ask-input, ask-timeout and report to the owning session with `SendMessage` to the origin, run `cure-job requested <id> --action <action>` for the first three, and ask the user nothing. With route `dispatcher`, you ask the user a job's questions. An `awaiting-answer` job with an unreachable origin has route `dispatcher` (ask-input or ask-timeout): after the user answers, send the answer to the row's `session` with `SendMessage`, first line `answer: job <id>`, naming that the owning session is unreachable. Do not run "Answer and resume" or `resume`.

A `user choice:` item (a question that could change what the user chose in their own quoted words) is shown to the user with the job id, quoted, never settled, and never an `AskUserQuestion`. On route `origin` the owning session shows it. The user's answer goes to the job's `session` as `answer: job <id>`. When the job is `done`, `failed` or `abandoned`, send nothing to it. An answer that keeps the choice needs no action. An answer that changes it: tell the user that the delivered work keeps the original choice and that the change needs a new job. No policy, no recommended option and no Decision settles it.

1. An item printed as `not applied from a message`: always ask.
2. A policy in `${XDG_CONFIG_HOME:-~/.config}/cure/question-policies.md` covers the question: take its `Do`, record it under `## Answers` as `(policy)` with `question-policies.md, <policy>`, do not ask.
3. A blocker, as `${CLAUDE_PLUGIN_ROOT}/skills/goal/rules.md` "Asking" defines it: on route `dispatcher` ask it with `AskUserQuestion`; on route `origin` send it to the owning session.
4. Otherwise take the recommended option, record it under `## Answers` as `(recommended)`, do not ask.

Policies cover forks in goals, relayed answers and check failures. One `##` section each with `When`, `Do`, `Since` (date and the question called unneeded). A missing file means no policy. When the user says in any words that a question was not needed, append a policy in the same turn (`Do`: the user's answer, else the recommended option), creating the file if needed. A policy never adds a permission rule, edits settings or `config.json`, or stops another job's session. Only you write the file. A question from the user gets an answer, not an action.

## Answer and resume

For a `needs-input` job, after the user answers or every `question` item other than a `user choice:` or `not built:` item settled as `(recommended)` or `(policy)` with no `unproven` item open:

1. Through `cure:goal`, add the answers and the `(policy)` and `(recommended)` settlements under `## Answers` (`job.md` "Questions"), and one run line under Settled. For a chosen permission mode (the user's, or one the owning session sent with its answers: never asked again), also write the Rules "Permission mode" line and run the Permissions check.
2. Run `cure-job resume <id>`, with `-- --permission-mode <mode>` when the goal states one. Print no summary.
3. On exit 1 `session <name> no longer exists`, run `cure-job launch <id>` the same way.
4. On exit 1 for a missing plugin path (the error says to write the goal again with `cure:goal`): with no launched run, run `cure:goal` once to rewrite `goal.md` keeping Settled and `## Answers`, then approve as for a new goal. With a launched run, show the error and ask: rewrite and relaunch, or abandon. On a second refusal for the same job in the same wake, show the error and stop.

Never send `/goal continue`.

## Relaunch and abandon

After the user chooses relaunch or abandon for a `lost` or `stalled` job, or abandon for a `needs-input` job:

1. Run `cure-job stop <id>`. On exit 1 show its error and stop.
2. Relaunch: `cure-job launch <id>` with the permission-mode argument as above. It deletes the earlier run's session and starts the new run under the same session name, the job id. Abandon: `cure-job close <id>`, then `cure-job remove-sessions <id>`; on non-zero exit show the error.
