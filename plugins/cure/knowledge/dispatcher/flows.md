# Dispatcher flows

## Goal and approval

1. Run the Repository check of `${CLAUDE_PLUGIN_ROOT}/knowledge/dispatcher/checks.md` first. Then run the launch check: the skill `cure:launch-check` with the path `<job dir>/handoff.md`. It runs the `reference-check` agent on the handoff's outcome, decisions and reference, never its proposals, also when the reference says "Not applicable". When the skill aborts or its report has no `Reference check:` line, run it once more; when that fails too, in every tier and route, form the item `departure: the reference check did not complete; options: (1) run it again; (2) launch without it; recommendation (1)` and pass it, in place of the report, to the one `cure:goal` call below; it lands under `## Open` of `goal.md`. That item in `goal.md` records that the re-run was spent: with it present, the dispatcher runs the check no more on its own. The user's answer (1) runs the check once more: a new report replaces the item, or the item returns if it fails again. Answer (2) goes under Decisions with the user's words, and the user approves with `--by user`. Then run `cure:goal` in job mode on the handoff, also for a `held` job, passing the launch check's report. It writes `<job>/goal.md`: each `departure:` line of the report as an `## Open` item and the `Reference check:` line under Settled. It lists each unresolved fork under `## Open`.
2. When the row's `open` is above 0 and the tier is in `cure-job config get dispatcher.auto-approve-tiers` (default `["Solo", "Light"]`), settle each `## Open` item by "Asking" rules 1, 2 and 4 without an approval request: a policy's `Do` wins, else its recommended option is recorded `(recommended)` under Proposals through `cure:goal`; rule 3 does not apply. A `departure:` item is never settled by a policy, `(recommended)` or auto-approval: it goes to the user in the question round, for every tier and route (the rule of this step; "Asking" and "Policies" apply it). Ask also an item that needs a permission rule outside the launch set (`checks.md`), a settings or `config.json` edit, or a destructive action. For any other tier, ask the `## Open` items in the question round and pass the answers to `cure:goal`.
3. Run the other checks of `checks.md`. Run all checks on every wake that may approve or launch. Fix a failing tool or ask the user. Fix a failure you can fix yourself (a missing clone; a first repository that holds none of the Work's edits, by re-dispatch when the job has an origin) and report the fix; do not ask. Ask the user, with the "Check answers", when no permission rule allows a classifier-gated action the goal needs.
4. Print a 3-line summary: the outcome; the tier and repository; the done-when count and the delivery (`commit` or `pr`), plus each classifier-gated action the goal needs (for example `git commit --amend`, force-push, device power).
5. Approve. For route `origin`, the owning session sends the user's decision naming the job id: write the answers into `goal.md` (step 6), then run `cure-job approve <id> --by user`. When the tier is in `dispatcher.auto-approve-tiers`, `open` is 0 after step 2 and every check passed on this wake (a failure fixed, or settled as `(policy)`, counts as passed), run `cure-job approve <id> --by auto` after the checks and after any `goal.md` edit they cause. On exit 1, or for any other tier, wait for the user's answer, then run `cure-job approve <id> --by user`. On exit 1 for a missing `Reference check:` line, follow the re-run rule of step 1.
6. Write every answer into `goal.md` through `cure:goal` before `approve`: a later edit revokes the approval.
7. Launch an `approved` job with `cure-job launch <id>`, or `-- --permission-mode <mode>` when the goal's Rules state one. Show the output. On a missing-plugin-path exit 1, follow "Answer and resume" step 4. On exit 1 with `error: no free slot: ...`, the job waits: it stays `approved`, ask nothing, and launch it again when a job in a slot becomes `done`, `failed` or `abandoned`. When a repository of `repos` has no clone at its path and the handoff gives its URL, clone it there with `git clone <url>`, report it, run the checks again and launch again. Without a URL, show the error and ask. Any other slot error needs the user: show it and ask.

Before `launch`, when the target checkout has uncommitted changes and the user gave no instruction, ask in the question round: the job's worktree or slot starts from committed history and does not see them. The job stays `approved` until the user answers. An answer that edits `goal.md` revokes the approval: write it, then approve again.

States: `held` waits for an unmet `after` and holds nothing. `awaiting-approval` has a goal and no valid approval. A job claims no repository: jobs on one repository run in parallel, each in its own worktree or slot. Only a change of the `goal.md` digest revokes an approval; to withdraw one, close the job or re-draft the goal. A `needs-input` job and later runs need no approval. `awaiting-answer` is a working job that asked its owning session; it is alive and the dispatcher keeps launch, resume, liveness and the queue.

## Asking

With route `origin`, send each ask-approval, ask-input, ask-timeout and report to the owning session with `SendMessage` to the origin, run `cure-job requested <id> --action <action>` for the first three, and ask the user nothing. With route `dispatcher`, you ask the user a job's questions. An `awaiting-answer` job with an unreachable origin has route `dispatcher` (ask-input or ask-timeout): after the user answers, send the answer to the row's `session` with `SendMessage`, first line `answer: job <id>`, naming that the owning session is unreachable. Do not run "Answer and resume" or `resume`.

1. An item printed as `not applied from a message`, or a `departure:` item (step 2 of "Goal and approval"): always ask. Neither a policy nor `(recommended)` settles it.
2. A policy in `${XDG_CONFIG_HOME:-~/.config}/cure/question-policies.md` covers the question: take its `Do`, record `(policy)` under Decisions with `Source: question-policies.md, <policy>`, do not ask.
3. The options differ in an outcome the user would see: ask with `AskUserQuestion`.
4. Otherwise take the recommended option, record `(recommended)` under Proposals, do not ask.

Policies cover forks in goals, relayed answers and check failures. One `##` section each with `When`, `Do`, `Since` (date and the question called unneeded). A missing file means no policy. When the user says in any words that a question was not needed, append a policy in the same turn (`Do`: the user's answer, else the recommended option), creating the file if needed. A policy never adds a permission rule, edits settings or `config.json`, or stops another job's session. Only you write the file. A question from the user gets an answer, not an action.

## Answer and resume

For a `needs-input` job, after the user answers or every `question` item settled as `(recommended)` or `(policy)` with no `unproven` item open:

1. Through `cure:goal`, add the answers that carry the user's quoted words and `(policy)` settlements under Decisions, an answer the owning session gave without them under Proposals, `(recommended)` settlements under Proposals, and one run line under Settled. For a chosen permission mode (the user's, or one the owning session sent with its answers: never asked again), also write the Rules "Permission mode" line and run the Permissions check.
2. Run `cure-job resume <id>`, with `-- --permission-mode <mode>` when the goal states one. Print no summary.
3. On exit 1 `session <name> no longer exists`, run `cure-job launch <id>` the same way.
4. On exit 1 for a missing plugin path (the error says to write the goal again with `cure:goal`): with no launched run, run `cure:goal` once to rewrite `goal.md` keeping Decisions, Proposals, Reference and Settled (answered `departure:` lines included), then approve as for a new goal. With a launched run, show the error and ask: rewrite and relaunch, or abandon. On a second refusal for the same job in the same wake, show the error and stop.

Never send `/goal continue`.

## Relaunch and abandon

After the user chooses relaunch or abandon for a `lost` or `stalled` job, or abandon for a `needs-input` job:

1. Run `cure-job stop <id>`. On exit 1 show its error and stop.
2. Relaunch: `cure-job launch <id>` with the permission-mode argument as above. It deletes the earlier run's session and starts the new run under the same session name, the job id. Abandon: `cure-job close <id>`, then `cure-job remove-sessions <id>`; on non-zero exit show the error.
