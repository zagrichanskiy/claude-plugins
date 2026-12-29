---
description: Turn the problems seen in three or more retrospectives in ~/.claude/retros/ into GitHub issues and delete each retrospective once all its events are decided. Run by the user, never by a job. Use when the user asks to process, triage or apply retrospectives, or runs /cure:retro.
allowed-tools: Read, Grep, Glob, Bash
---

# Retro

Input: `~/.claude/retros/????-??-??-*.md`, written by `cure:goal`.

A retrospective has the sections Outcome, "Where it went wrong" (rows `W1…Wn`) and Proposed changes
(`| Target | Change | Evidence (Wn) | Expected effect |`, at most one row in a present file). A legacy retrospective has a Measurements
section and free-form proposals.

| Target form | Meaning |
|---|---|
| `<plugin>:<path>` | A file in a plugin, for example `cure:skills/goal/rules.md` |
| `repo:CLAUDE.md`, `repo:AGENTS.md` | The instruction file of the goal's own repository. Its code and tests are not a target. |
| `user:CLAUDE.md` | The user's global instructions |

Create, mark and delete nothing before step 6.

## 1. Collect

- List `~/.claude/retros/????-??-??-*.md`.
- Report the other files in one line and leave them.
- Run `cure-job list --json`. Its rows have `id` (`<ticket>-<repo>-<slug>`, or `<yymmdd>-<hhmm>-<repo>-<slug>` without a ticket), `state` and `dir`. A job matches a retrospective when its id ends in `-<repo>-<slug>`. For an id that `cure-job new` cut to 60 characters, the id holds, after the ticket or time part, a prefix of `<repo>`, a `-`, then a prefix of `<slug>`. Example: repo `video-core-firmware-images-and-more` and slug `report-pass-from-signal-and-more` give `abc-1-video-core-firmware-images-report-pass-from-signal-an`. The job is open in any state except `done`, `failed` or `abandoned`. Skip a retrospective whose job is open.

## 2. Read the events

- Read "Where it went wrong" and Proposed changes of each retrospective.
- An event is a `Wn` row without a mark; in a legacy file without such rows, a proposal without one.
- A mark is `[<date>: issue #N]`, `[<date>: by hand]` or `[<date>: dropped]`, at the end of the row's last cell or of the legacy proposal. A marked event is never counted again, so a problem that returns after its issue closed starts again at zero from new files.

## 3. Group and check

- A problem is the events with one cause, so that one rule change would have prevented each. Its count is the number of different retrospective files, not of rows. Keep every source in `Seen in`.
- Count three or more: the problem is promoted. Its change comes from the sources' proposals; without one, write it, starting `replace "<rule>" in "<section>":`, `remove "<rule>" in "<section>"` or `add, no rule exists:`.
- Count below three: the problem is not promoted and its files are kept.
- Map a legacy proposal, or a change you write, to a Target by judgement. Mark it `?` when unsure.

For each promoted problem, and for one the user takes as `create`, run these checks and "Resolve the repository":

- A `repo:` change whose file is not `CLAUDE.md` or `AGENTS.md` gets Proposed action `drop` and the status `not a target`.
- Check the change against the current target file. If the file already holds it, the status is `in <file>:<line>`.
- Check the change against `gh issue list --state all --limit 1000 --json number,title,state` of its repository. A match with an open issue is `open #N` and is dropped, not commented. A match with a closed issue is `closed #N`.

## 4. Resolve the repository

| Target | Repository |
|---|---|
| `<plugin>:` | Through the `installed_plugins.json` and `known_marketplaces.json` files of the Claude plugin directory |
| `repo:` | The origin of the goal's repository |
| `user:` | None. The user applies it by hand. |

## 5. Review

Show the promoted problems in one table:

`| # | Problem | Target | Change | Seen in | Status | Proposed action |`

| Column | Value |
|---|---|
| Status | `new`, `open #N`, `closed #N`, `in <file>:<line>` or `not a target` |
| Proposed action | `create`, `drop` or `by hand` |

- Propose `drop` only for a change the target holds, an open issue or `not a target`.
- Show the problems below three that hold a data loss or a security event in a second table `| Problem | Seen in | Evidence |`; give the others as one count.
- List the retrospectives to be deleted below the tables.
- The user may override any row, `not a target` included, take a problem below three as `create`, or `drop` it. Take the overrides, then ask for one confirmation.

## 6. Execute

- Create each accepted issue with `gh issue create`. The body is self-contained: copy the evidence, do not link to the retrospective.
- Append the mark to every event of each decided problem: issue created, dropped, or marked by hand.
- A failed `gh issue create` leaves the events of that problem unmarked.
- Delete a retrospective only when all its events are marked, or it has none.
- Print the created issue numbers and the deleted files.
