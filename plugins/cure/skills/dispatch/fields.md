# Dispatch fields: rarely used rows

## ticket-summary

Omit the key from the draft. With a `ticket`, read its title once now:

- A `KEY-N` ticket with `split.tracker` `clickup`: `mcp__clickup__clickup_get_task`, field `name`.
- Another `KEY-N` ticket: `mcp__atlassian__getJiraIssue`, field `summary`.
- A GitHub ticket: `gh issue view <N> --repo <owner/repo> --json title`.

Pass the title to `cure-job new` as `--ticket-summary`, in the form of "Writing the handoff" in `SKILL.md`. `cure-job new` writes the key. When the read fails, pass no title.

## base and delivery

Set them only when the user stated them. Set `base` also when the job is stacked on a predecessor's branch without `after`. Otherwise omit the key. `cure:goal` resolves an omitted `base` from the branch checked out in the user's checkout under branch `current`, else from the default branch of each repository. `delivery` is `commit` or `pr`; an omitted `delivery` comes from `handoff.delivery`.

## after

Set `after` when this job builds on the result of an open job (any state other than `done`, `failed` or `abandoned`), or when it edits or may edit the same files as an open job. The value is that job's id, one only. Otherwise omit the key.

- Overlap: for each open job in `<plugin-root>/bin/cure-job list --json`, read `handoff.md` in its `dir`. When its `repos` share a repository with this job and this job edits or may edit the same files as its `## Work`, stack this job on it with `after` (on the latest of several) and name it in the report to the user. Write the Settled line `Stacked on <id>: overlapping files`; the job then gets its own branch by `handoff.branch`, and `after` only orders it and gives its base.
- Its `base` is the predecessor's branch.
- `cure-job new` refuses an id with no job.
- The successor stays `held` until the predecessor is `done`.

## Resource risk

Write one `## Settled` line per resource the user rated in the session, in the user's words, for example "Resource risk: bench is a test stand; any action on it is approved". Omit when the user said nothing.

## Decisions, proposals and reference

A line is a decision only with `Scope:` and `Source:`. `Source:` holds the user's words in quotes with who and when, or names a ticket or document that states the decision; a decision taken from a note or another document carries the user's words that source quotes, never a paraphrase. `Scope:` names the work the decision was made for (a job, a ticket, a component). Copy a decision into a handoff only when its scope covers that handoff's outcome. Any other line goes under `## Proposals` with `Reason:`, which names the alternative not taken. A `Source:` on the session's own idea is a false decision: it removes the idea from review.

## Reference per artifact kind

`## Reference` covers every kind of artifact the job changes: configuration and manifests, code, tests, CI workflows, documents, and any other. Each kind has a `Pattern: <kind>:` line with a URL and its `Unchanged: <kind>:` and `Differs: <kind>:` lines, or `None: <kind>: <where it was looked for>`. For tests, the pattern is `review-policy.md` "Tests" unless the handoff names a better source. Open each page and read it before writing `Unchanged:` and `Differs:`. The brief review reports a kind the Work changes with neither line; `cure:reference-check` reports a `None:` line that a source answers.

## Form

A handoff records what and why: the outcome, the user's decisions with their quotes, and the constraints a source states, cited by file and section. It never fixes the form of code, tests or CI: file layout, language, whether a step is inline or a script, its length or style, the shape of a test. The job's design step decides form, and `cure:designer` judges it against `## Reference`. A repository convention binds through its file and section, not through a sentence of the session.

## Method

Before writing `## Work` and `## Reference`, name the standard method of the job's kind, an analysis, a survey, a measurement or a research job included, and open its primary sources: official documentation, the reference implementation, engineering publications of established companies. Write each of these into `## Reference` as `Method: <the tool, rule or effect>; <source URL>`, because the launch check reads `## Reference` and never `## Work`; the Work uses them without restating them:

- the tools the standard names for the task;
- the sampling or selection rule, with its source, when the job reads a subset;
- the side effects the work has on each system it reads from, such as a sync client that downloads each file it opens, a cache that fills or a rate limit.

A search query names technologies and patterns only, never a repository, host, customer or ticket. A launch-check departure that one of these sources answers is a defect of the brief.

## Live facts

A statement about live state (a folder empty, a branch absent, a service down, a file count) goes under `## Settled` as `Checked: <fact>; command: `<command>`; at <ISO time>`, from a read-only command the session ran. Work item 1 of the job runs the command again. The dispatcher does not run it before approval: its permission set holds only `cure-job` and `git clone`, and a prompt in its session is never answered.
