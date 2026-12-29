---
description: Write the goal file that `/goal @<file>` runs from, a self-contained brief a fresh session can execute unattended, either for a direct run in the current session or for a job run from a handoff file. Use when the user says "write a goal", "create a goal md", "capture this as a goal", or "/cure:goal", or when a caller passes a handoff path or a job directory.
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, AskUserQuestion
---

# Goal

`/goal <condition>` is a built-in command. A small model re-reads the condition after every turn and
judges only what the transcript holds. This skill writes the file behind `/goal @<file>`. Everything
in it must be something the session's own output can demonstrate.

## Mode

| Given | Mode | Read exactly one file |
|---|---|---|
| A handoff path or a job directory | Job run: a worker session runs the goal and ends through `done`, `failed:` or `needs-input:` | `${CLAUDE_PLUGIN_ROOT}/skills/goal/job.md` |
| Neither | Direct run: the user runs the goal in a session | `${CLAUDE_PLUGIN_ROOT}/skills/goal/direct.md` |

Read the mode file before the question round. Only this file has
`${CLAUDE_PLUGIN_ROOT}` expanded: write its value into every `<plugin-root>` slot of the template and
of the mode file's text.

Read `${CLAUDE_PLUGIN_ROOT}/skills/goal/delegation.md` before choosing the tier and the agents, and
`${CLAUDE_PLUGIN_ROOT}/skills/goal/sizing.md` in a Light or Full goal or when the goal has a test-author step.
Read `${CLAUDE_PLUGIN_ROOT}/skills/goal/done-when.md` before writing the Done when list, Settled, the
exits and the clean-up items.

## The question round

Ask every open question before writing the file, in one round, as the mode file says. A job run
follows `job.md` "Questions" in place of the bullets below, except the tier line.

- Settle first what you can: read the code, the recipe, the ticket. What survives is a real fork: two
  readings that produce different work.
- A choice that changes behaviour the user would see is a question, also when the source (conversation
  or design document) is silent or contradictory on it.
- Check each wording, example and name that Settled prescribes against the target document's
  definitions and the repository's conventions. A conflict is a question of this round.
- When the change makes a document or a caller in a repository outside the goal's repositories
  stale, the repository is a question of this round.
- When the goal creates a ticket, read the fields the project requires at creation from the
  workspace `CLAUDE.md` or the file it names, as `tracker.md` reads instance facts. When no source
  states them, the gap is a question.
- A mechanical choice that the code or conventions determine is decided and recorded as an
  assumption. A fork whose options differ in nothing the user would see takes the recommended option,
  recorded as an assumption.
- Each question carries the situation, the options you would recommend between (each an action the
  session or its tools can take), the consequence of each and a recommendation.
- Print the chosen tier and its reason in the round. With no question, print the tier alone. The user
  can override it.
- When a docs review may find two files that state one rule differently, one question asks for an
  ownership policy: the file whose topic the rule is, or an ordered list of files. The answer goes
  under Decisions.

Then write the file where the mode file says.

## What goes in it

A goal never switches off a step of a repository's skill. A job run takes its context, work items and
done-when items from `job.md` "Goal content"; the bullets below that name them are for a direct run.

- The file carries the context, not a design document; the ticket stays thin.
- Reference the repository's `CLAUDE.md`, code and recipes by file name. Hold outright the decisions
  taken in conversation and the reasoning that would be re-litigated.
- Record what and why, never the form of code, tests or CI (`skills/dispatch/fields.md` "Form").
- Measure the file with `wc -c <file>` after writing and report the count.
- Carry every work item inline, by id and text; never point at a note by `file:line`. Keep rejected
  options out of the file.
- A repository outside the goal's repositories whose document or caller the change makes stale goes
  out of scope only when the answer to its question keeps it out; Settled then says so.
- When the goal creates a ticket, put the values of its required fields in Settled.
- Write `## Context` with three labelled blocks: `Decisions` (the user's and earlier ones that bind
  the change, each with its `Scope:` and `Source:`, the user's quoted words; without them it is a
  Proposal; requirements no reviewer raises), `Proposals` (the session's plan; a reviewer raises one
  that departs from standard practice) and `Settled` (facts and run lines, `Components:` and `Threat
  model:` included, `review-policy.md` "Boundary"). The orchestrator copies them into briefs
  (`rules.md` "Brief constraints").

## Anatomy

```markdown
# <What is true when this is done>

## Context

<Where the work happens. Then the blocks `Decisions:`, `Proposals:`, `Settled:` (facts and run lines).>

<Job mode only: `## Open` after Settled, `## Answers` as the file's last section (`job.md` "Questions").>

## Tools

- Prose reviewer: <the prose reviewer the repository names (`delegation.md` "Name the tools"), or
  "none: the repository names no prose reviewer; no round has a prose review step">.
- Structure review: <the repository's reviewer of the structure of a plan or outline of this kind of
  deliverable, with the skill that states how to run it (`plugin:skill`), or none>.

## Work

Before work item 1, read `<plugin-root>/skills/goal/rules.md` and follow it. Read it again after a
context compaction and before an exit.

1. Fact check: `<base>` equals `origin/<base>` (for a base taken from a predecessor or marked
   "Base: the PR branch of split part 1", the check of `rules.md`); <ticket, branch, named files>;
   <each tool Done-when runs>; <each Settled fact, with the command of `rules.md`
   and its output in the ledger (Solo: the transcript)>; <each done-when check run on the base, which must fail there>.
   Print `date --iso-8601=seconds` as `<start>`.
2. <One step, its agent (direct run: or the main session, as `delegation.md` "Agent per step" states), its files. A step that writes to git or GitHub (branch, commit, amend, push, PR) is run by the session itself (`git.md`), never by an agent.>
   <A tracker step (read, comment, transition, field write, create) names `tracker` as its agent.>
   <Light and Full: the ticket status steps of `rules.md` are `tracker` `transition` steps. Put each into the work item that runs it. A status step adds no done-when item, and no done-when check reads its result. Its result goes to the ledger and the final message.>
K-1. (Light and Full) <the size-check item text of `sizing.md`>
K.   <The push and the pull request, when the job pushes, run by the session. K is the item before the retrospective.>
N-1. (Light and Full) Write the retrospective to `~/.claude/retros/<date>-<repo>-<slug>.md`; print
     its summary.
N. Delete `<ledger path>` and `<each working file>`. Keep the goal file and the retrospective.
   The failure path skips this item.

## Done when

1. <Measured by a command this session runs.>
N-1. (Light and Full) The retrospective has "Outcome", "Where it went wrong" and "Proposed changes" sections; its summary is printed.
N. `ls <ledger path> <working files>` reports "No such file" for each.
N+1. `ls -l --time-style=full-iso <repo>/.notes/*backlog*.md` shows no file with an mtime after
     `<start>`. It is the last item; number it after the last item the tier keeps.

<Mode file: the closing done-when item, if any.>

<Exits: the mode file's text. It holds the failure exit, with <review cause> from delegation.md.>

## Rules

- Tier: <Solo, Light or Full>. <Agent plan: steps, agents, parallel work, advisor.>
- Stops: this goal overrides the user's "run one step and stop" rule; it stops only at its exits.
- Permission mode: <a mode the user stated for this goal; omit otherwise>.
- Waiting: <job mode: the mode file's Waiting line. Direct mode: takes the `waiting:` exit of direct.md>.
```

Write the Permission mode line only when the user stated a mode (job runs: the caller passes it).

## Running it

Report the launch line the mode file gives. A job run of tier Light or Full starts with
`--agent cure:orchestrator`; a Solo job run and a direct run start as plain sessions. Do not start
implementing: write the file, report the path and the command, and stop.
