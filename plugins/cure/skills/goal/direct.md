# Direct run

The user invokes `/cure:goal` in a working session and runs the goal in a session of their own.

## Where it goes

`.notes/goal-<slug>.md` in the repository the work happens in, `.notes/` excluded through
`$(git rev-parse --git-path info/exclude)` as the `note` skill describes.

A goal file is a working file. Its end is the merge of the work it describes. Say so in the report,
and delete it when that lands.

## Questions

Before the question round, follow `skills/dispatch/fields.md` "Method" for the goal's Work and Reference.

In the question round, ask with `AskUserQuestion` and wait for the answer.

Record a fork with no user-visible effect as an assumption.

Before the question round, write the launch input to `<repo>/.notes/tmp/launch-input.md` in the
form of `${CLAUDE_PLUGIN_ROOT}/skills/dispatch/template.md`: the frontmatter `repos`, `device: none`
and `outcome`, then `## Decisions` (the user's, with `Source:`) and `## Reference`. Run
`${CLAUDE_PLUGIN_ROOT}/bin/cure-job reference-brief <repo>/.notes/tmp/launch-input.md` and start
subagent `cure:reference-check` with the `Agent` tool: its prompt is the command's stdout verbatim,
then the line `Task: plan check.`, as a direct run has no dispatcher. When the Agent call
returns the report itself, that result is the report. When it returns only a start, wait for the
completion notification before the question round. When a failure notification
arrives or the report has no `Reference check:` line, tell the user and ask how to go on; never skip
the check silently. A report whose `Reference check:` line says `not run: no web tool` is complete:
record the line under Settled, never start the check again for it, and form no question and no
`departure:` item. Delete the input file once the check's report is recorded. Settle each `departure:` line by its recommended option, record it under Proposals and show it in one line of the question round.

## Template text

The template's mode slots take the text below. Delete the slot text that stays unused. The
read-first line is the template's, naming `rules.md` only.

Exits, in the template's exits slot. There is no closing done-when item.

```markdown
Also done when (a) <turns> turns have passed, or <rounds> rounds ended on a measured failure, or
<review cause>, or `git fetch` or
a tool check failed, or the title's outcome is unachievable, or an
asked question was dismissed or left unanswered; and (b) the retrospective's summary, naming the
cause, is in the transcript; and (c) the final message starts with `failed:`.
```

Wait exit, when the user asked the session to wait. A wait request is not a dismissed question.

```markdown
Also done when the user asked the session to wait; the final message starts with `waiting:`. `/goal @.notes/goal-<slug>.md` resumes.
```

A Solo exit has (a) without `<rounds>` and `<review cause>`, then the final-message clause as (b).

## Launch line

```
/goal @.notes/goal-<slug>.md
```

Say once when handing it over:

- Run it in the mode its Rules state. A mode other than auto mode, including the one a Permission mode line names, stops the goal at every unapproved tool call.
- A rate limit does not clear a goal. Claude Code waits and continues. An exhausted credit balance,
  an auth failure, an unrecoverable context overflow and an unavailable model do clear it, with a
  warning; `/goal` again resumes.
