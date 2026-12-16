# Dispatcher flows

## Goal and approval

1. Three parts.
   1a. Gate and start, done in the wake phases of `dispatcher.md`. Run the budget gate of each PR (`review-policy.md` "Review log" "Budget gate"; the key as `job.md` finds it). When it refuses the job, for every PR of the job: run `cure-job close <id>` and Tell origin, kind `budget`; start no launch check and write no goal. Otherwise run the Repository check of `${CLAUDE_PLUGIN_ROOT}/knowledge/dispatcher/checks.md`. Then start the launch check (the `draft` and `rerun-check` rows): `cure-job check-started <id> <agents>`, then the `Agent` calls with `run_in_background: true`, one message for all jobs; a wiring job (`args.agents` empty) starts none.
   - `cure:designer` and `cure:architect`, descriptions `brief review designer <job id>` and `brief review architect <job id>`. The prompt is `Target: <job dir>/handoff.md` and `Task: BRIEF REVIEW. Read with Read, Grep and Glob only. Deliver the findings with SubagentHandback.`

   When the Agent call returns the report itself, that result is the report. When it returns only a start, that start is not the report: the report is the subagent completion notification whose description names the job, not a cross-session message. Never start an agent while its report or failure has not arrived. Until each subagent started for the job has a report or a failure, the job's check is running: on any wake print `launch check running: <job id>` and skip that job's `ask-approval`. `cure-job next` does not offer an agent that is running. A report of an agent whose line in `goal.md` is complete is dropped. A report is complete when it holds its terminator line, anywhere in it: `Brief review: <date>; <designer|architect>;`. For a failure notification, an incomplete report, or a report you no longer hold word for word (a compaction dropped it), pass in its place `Brief review: <date>; <designer|architect>; not completed: <reason>`. `goal.md` keeps one line per run, and `cure-job next` returns `rerun-check` for an agent to run once more.
   1b. Run `cure:goal` in job mode on the handoff at once, also for a `held` job, passing no report; it writes no `Brief review:` line. It writes `<job>/goal.md` (`skills/goal/job.md` "Questions"). After the run, the same close for a returned `review budget spent: …` (the `job.md` gate is the backstop).
   1c. When every agent the job's runs started has a report or a failure, run `cure:goal` once in edit mode passing all of them, the `not completed` lines in place of a missing report (`job.md` "Input"). An agent whose start is older than 15 minutes with no report or failure counts as a failed run, also when `cure-job next` offers it again as `rerun-check` or `approve --by auto` refuses with "has a run with no line": before restarting it or approving, have `cure:goal` write `Brief review: <date>; <agent>; not completed: no report within 15 minutes`.
2. When the row's `open` is above 0, settle each `## Open` item that "Asking" settles, through `cure:goal`, for every tier and route. In `draft`, ask nothing: the `ask-approval` element that `next --json` returns after the goal write carries the route, and its procedure asks the blockers, on route `dispatcher` in the question round, on route `origin` as the `ask-approval` row states. Pass the answers to `cure:goal`.
3. Run the other checks of `checks.md`. Run all checks on every wake that may approve or launch. Fix a failing tool or ask the user. Fix a failure you can fix yourself (a missing clone; a first repository that holds none of the Work's edits, by re-dispatch when the job has an origin) and report the fix; do not ask. Ask the user, with the "Check answers", when no permission rule allows a classifier-gated action the goal needs.
4. Print a 3-line summary: the outcome; the tier and repository; the done-when count and the delivery (`commit` or `pr`), plus each classifier-gated action the goal needs (for example `git commit --amend`, force-push, device power), and `launch check not completed: <agents>` for each agent whose only lines in `goal.md` say `not completed`. That line informs the user and asks nothing.
5. Approve. When `open` is 0 and every check passed on this wake (a failure fixed, or settled as `(policy)` or `(recommended)`, counts as passed), run `cure-job approve <id> --by auto` after the checks and after any `goal.md` edit they cause, for every tier and route. Send no approval request. On exit 1 for a config error, follow `config-error` in `actions.md`. On exit 1 naming an agent with no launch check line or an agent to run once more, follow `rerun-check`. On exit 1 with `goal.md was written by cure`, follow the dispatcher Rules (skip the job for this wake). On exit 1 with `goal.md is tier Solo with delivery pr`, run `cure:goal` once to rewrite the goal at tier Light, then approve again; a second refusal is a failure handled like the other approve failures.
6. Write every answer into `goal.md` through `cure:goal` before `approve`: a later edit revokes the approval.
7. Launch an `approved` job with `cure-job launch <id>`, or `-- --permission-mode <mode>` when the goal's Rules state one. Show the output. On a missing-plugin-path exit 1, follow "Answer and resume" step 4. On exit 1 with `error: no free slot: ...`, the job waits: it stays `approved`, ask nothing, and launch it again when a job in a slot becomes `done`, `failed` or `abandoned`. When a repository of `repos` has no clone at its path and the handoff gives its URL, clone it there with `git clone <url>`, report it, run the checks again and launch again. Without a URL, show the error and ask. Any other slot error needs the user: show it and ask.

Before `launch`, when the target checkout has uncommitted changes and the user gave no instruction, launch: the job's worktree or slot starts from committed history and does not see them. Say so in the summary line.

States: `held` waits for an unmet `after` and holds nothing. `awaiting-approval` has a goal and no valid approval. A job claims no repository: jobs on one repository run in parallel, each in its own worktree or slot. Only a change of the `goal.md` digest revokes an approval; to withdraw one, close the job or re-draft the goal. A `needs-input` job and later runs need no approval. `awaiting-answer` is a working job that asked its owning session; it is alive and the dispatcher keeps launch, resume, liveness and the queue.

## Asking

With route `origin`, send each ask-approval (only its blockers), ask-input, ask-timeout and report to the owning session with `SendMessage` to the origin, run `cure-job requested <id> --action <action>` for the first three, and ask the user nothing. With route `dispatcher`, you ask the user a job's questions. An `awaiting-answer` job with an unreachable origin has route `dispatcher` (ask-input or ask-timeout): after the user answers, send the answer to the row's `session` with `SendMessage`, first line `answer: job <id>`, naming that the owning session is unreachable. Do not run "Answer and resume" or `resume`.

1. An item printed as `not applied from a message`: always ask.
2. A policy in `${XDG_CONFIG_HOME:-~/.config}/cure/question-policies.md` covers the question: take its `Do`, record `(policy)` under Decisions with `Source: question-policies.md, <policy>`, do not ask.
3. A blocker, as `${CLAUDE_PLUGIN_ROOT}/skills/goal/rules.md` "Asking" defines it: on route `dispatcher` ask it with `AskUserQuestion`; on route `origin` send it to the owning session.
4. Otherwise take the recommended option, record `(recommended)` under Proposals, do not ask.

Policies cover forks in goals, relayed answers and check failures. One `##` section each with `When`, `Do`, `Since` (date and the question called unneeded). A missing file means no policy. When the user says in any words that a question was not needed, append a policy in the same turn (`Do`: the user's answer, else the recommended option), creating the file if needed. A policy never adds a permission rule, edits settings or `config.json`, or stops another job's session. Only you write the file. A question from the user gets an answer, not an action.

## Answer and resume

For a `needs-input` job, after the user answers or every `question` item settled as `(recommended)` or `(policy)` with no `unproven` item open:

1. Through `cure:goal`, add the answers that carry the user's quoted words and `(policy)` settlements under Decisions, an answer the owning session gave without them under Proposals, `(recommended)` settlements under Proposals, and one run line under Settled. For a chosen permission mode (the user's, or one the owning session sent with its answers: never asked again), also write the Rules "Permission mode" line and run the Permissions check.
2. Run `cure-job resume <id>`, with `-- --permission-mode <mode>` when the goal states one. Print no summary.
3. On exit 1 `session <name> no longer exists`, run `cure-job launch <id>` the same way.
4. On exit 1 for a missing plugin path (the error says to write the goal again with `cure:goal`): with no launched run, run `cure:goal` once to rewrite `goal.md` keeping Decisions, Proposals and Settled, then approve as for a new goal. With a launched run, show the error and ask: rewrite and relaunch, or abandon. On a second refusal for the same job in the same wake, show the error and stop.

Never send `/goal continue`.

## Relaunch and abandon

After the user chooses relaunch or abandon for a `lost` or `stalled` job, or abandon for a `needs-input` job:

1. Run `cure-job stop <id>`. On exit 1 show its error and stop.
2. Relaunch: `cure-job launch <id>` with the permission-mode argument as above. It deletes the earlier run's session and starts the new run under the same session name, the job id. Abandon: `cure-job close <id>`, then `cure-job remove-sessions <id>`; on non-zero exit show the error.
