---
description: Review a change with more than one agent without paying for the same reading twice: collect a source digest once, dispatch the reviewing agents against it in parallel, merge their findings into one report with a section per altitude. Use it whenever the user asks for a design, architecture or multi-agent review of a pull request, a branch, a pull request group or a change ("review this PR with the designer and architect", "do a design review of this branch", "review the change" on more than a handful of files), and whenever two or more of reviewer, designer and architect would otherwise each read the same tree. Prefer it to dispatching those agents directly.
argument-hint: "[target] [--with architect] [--with designer]"
allowed-tools: Read, Grep, Glob, Bash, Write, Edit, Agent, Skill
---

# Review change

Collect once, then judge in parallel. Assign no areas and forbid no files: each reviewer decides
what to open.

## 1. Fix the target

State in one line before dispatching: the base, the branches or pull requests, the repositories, the
token budget, and whether the target is a **C++ change**. Resolve it with
`git diff --stat <base>...HEAD`, `gh pr view`, `gh pr diff`. Never substitute a local `git diff` for
an unchecked-out pull request. Every agent inherits this boundary. A caller's `Target: <range>` is the boundary; step 1a never widens it. For a range target the diff is `git log -p --first-parent --no-merges <range>` and the stat `git log --first-parent --no-merges --numstat <range>`; with uncommitted work the diff adds `git diff HEAD` and the untracked files, and the stat adds `git diff --numstat HEAD`.

- A C++ change has at least one *Changed C++ file*, as `${CLAUDE_PLUGIN_ROOT}/agents/collector.md`
  *Gating signals* defines it. It runs step 3a; any other change runs step 3.
- Record `--with architect` and `--with designer` when passed; steps 3 and 3a use them.
- Token budget: 400k tokens per agent per round unless the caller states another figure. When an
  agent's per-leg usage (step 5) nears it with findings open, stop the agent, take what it returned,
  and say so in the close-out.
- Find earlier review reports of the same target (under `.notes/`, a published report the user
  names, an earlier digest, and the directory of the caller's `Decision log:` path (`r<k>-*.md`)). Record each and the commits since. Do not pass their findings to the
  agents; step 4 uses them.
- For a C++ change, read `${CLAUDE_PLUGIN_ROOT}/skills/review-change/cpp-change.md` §Registration check
  before dispatching anything.

## 1a. Re-check mode

Skip the collector and dispatch straight to step 3 when the agents are resumed from the previous
round, or are fresh and the diff since the last round is 5 files and 200 lines or fewer. Read
`${CLAUDE_PLUGIN_ROOT}/skills/review-change/recheck.md` before dispatching in this mode. A fresh
agent over the threshold forces the full pipeline from step 2.

## 2. Collect once

Dispatch `collector` with the target (for a range target: `Target: <range>; the change is `git log -p --first-parent --no-merges <range>` then the working tree, file <diff path>; never `git diff <range>``) and a digest path (default `.notes/<slug>-digest.md` at the
repository root, per the `note` skill). Wait for it.

Run it once per target. Re-run it only when the target changes materially, and say the digest is
stale. Skip it for a handful of files in one repository, never for a C++ change.

## 3. Judge in parallel

For a C++ change, dispatch by step 3a instead of this table. A caller that passes `Roster: <path>` gets the agents of that file's "Roster" in round 1; in a round with a `Round:` line, the agents the caller lists (`review-policy.md` "Rounds across jobs"); this table does not choose. Otherwise dispatch the agents the
change warrants, in one message so they run concurrently:

| Agent | Dispatch it when |
|---|---|
| `reviewer` | Always. |
| `designer` | `--with designer` was passed, or the change adds or reshapes a component, or changes class decomposition, an interface contract, a design pattern, an ownership model or an error strategy. |
| `architect` | The change touches a boundary, a resource budget, a deployment surface, or hardware, or introduces or changes an architectural pattern. |
| `security-expert` | The change touches authentication, keys, trust boundaries, or a network protocol. |
| `ui-reviewer`, `ux-reviewer` | The change has a user interface. |
| `reference-check` | Always in round 1; in a re-check round while it has an open finding. Started with the Agent tool as `cure:reference-check`, with the brief path, only when the caller has not run it. A report whose `Reference check:` line says `not run: no web tool` is complete: merge it as one line, never start the check again for it, and form no question and no `departure:` item. |
| The prose reviewer | The caller names one (a goal's Tools section). A caller that states none skips the lookup. A caller that states nothing falls back to the repository's `CLAUDE.md` files (its own and each ancestor directory's up to `$HOME`) or its `.claude/`, if one names it. |

Give each agent this brief and nothing that constrains its reading. `reviewer`, `security-expert`,
`designer`, `architect` and the `cg-*` agents hold `Write` for the report path only. Name each path
distinctly:

```
Target: <the boundary from step 1; for a range target: `<range>; the change is `git log -p --first-parent --no-merges <range>` then the working tree, file <diff path>; never `git diff <range>``>
Digest: <path> — read it first; it is a map, not evidence. Cite the source for every finding.
Report path: .notes/<slug>-<agent>-r<N>-report.md — write your report there yourself; do not return it in full to the caller.
Token budget: <the figure from step 1>
Decisions: <the caller's Decisions, as decided; do not raise them. Omit when the caller states none>
Proposals: <the caller's Proposals, the author's plan; raise one that departs from standard practice. Omit when none>
Reference: <the caller's Reference block: the pattern per artifact kind, or `None:`; judge against it, not against the Proposals. Omit when none>
Settled: <the caller's Settled facts and run lines, as requirements; do not raise them. Omit when none>
Decision log: <the caller's review log path; a row is a Decision: do not raise or reverse it, except a behaviour defect (a bug, a security hole or data loss) in a scenario the row did not consider; cite the row. Omit when none>
Threat model: <the caller's Settled line; a finding beyond it is marked `beyond boundary` and ranked NITPICK. Omit when none>
Round: <the caller's Round line, word for word. Omit when the caller's brief has none>
Previous: <in a re-check round, the agent's own report of the last round>
Task: REVIEW. Decide for yourself which files to open.
```

- `ui-reviewer` and `ux-reviewer` hold no `Write`: omit the `Report path` line and add
  `Return your report in full in your reply.` Read the other reports from disk.
- `reference-check`: when the caller states the reference review is already run, read its report
  at the path the caller gives and merge it; run nothing. Otherwise (a direct `/cure:review-change`)
  write `.notes/<slug>-r<N>-brief.md` with these lines: `Target:`, `Diff:` (written to
  `.notes/<slug>-r<N>.diff`: `gh pr diff <number>` for a pull request not checked out; for a
  checkout with uncommitted changes `git diff --merge-base <base>` plus `git diff --no-index /dev/null <file>` for
  each untracked file; otherwise `git diff <base>...HEAD`; `<base>` is the base step 1 fixed; with a
  caller's `Target:` range, the policy's range),
  `Outcome:` (what the caller states the change is for), `Decisions:`
  (only what the caller states as the user's decisions, with their source; omit when none),
  `Round:` when the caller gives one and `Previous:` (the saved report of the earlier round) in a
  re-check round, and `Task: REVIEW. What would the standard solution be, from sources you open,
  and how does this differ?`. Never Proposals, Reference or Settled. Start subagent `cure:reference-check` with the `Agent` tool, prompt `Brief: <path>. Read it and the diff file it names. Task: REVIEW, as the brief states it.`,
  wait for its report (the call's result, or the completion notification when the call returns only a start), save it as
  `.notes/<slug>-r<N>-reference-report.md` and merge it. Its findings
  gate like the others.
- Add project context if useful. Add no topics: no area, defect class or earlier finding to look at.
- The prose reviewer's `Target` is the prose of the diff: added or changed code comments, documents,
  the commit message and the PR text. When it holds no `Write`, brief it as the `ui-reviewer` bullet
  says. Its findings merge like any agent's. The caller passes the diff file and the absolute worktree paths of the changed documents; the reviewer raises only text the diff adds or changes. A C++ change dispatches it in wave 1 of step 3a.

## 3a. C++ change: two waves

Read `${CLAUDE_PLUGIN_ROOT}/skills/review-change/cpp-change.md` before dispatching. It holds the
gating table, the wave briefs and the skip lines. Run wave 1, wait, then run wave 2 (`designer`). With `Roster:`, `architect` and `security-expert` are also dispatched when the roster selects them.

## 4. Merge

Read `${CLAUDE_PLUGIN_ROOT}/skills/review-change/merge-rules.md` before merging. You may delegate
the assembly to a `general-purpose` agent, which holds `Read` on the source; brief it as
`merge-rules.md` §Delegating the merge states.

Check the assembled report against the rules before closing the round. Resume an agent that stopped
on a usage or rate limit with `SendMessage` once the limit resets; do not dispatch a new one.

## 5. Close the run

- State plainly, before the summary counts, whether the round passes the severity floor: it passes
  when no `MUST-FIX` or `SHOULD-CONSIDER` finding is open in any section. `NITPICK`s and
  `enhancement`s do not hold the round open. The caller's fix step fixes them, except `beyond boundary`, with each round's
  fixes; those of the last round go in one fix pass that the tests and lint verify.
- Report each agent's reading footer and per-leg token usage (for a resumed agent, the difference
  from its previous report, never the cumulative figure), and the number of agents dispatched. Compare
  the per-leg figure with the budget. Flag any agent at or over budget.
- The fix step commits each round with explicit paths, new files included, before the round closes.
  Record HEAD at the start of the round (before the fix commit) as `<last-round-ref>` for step 1a,
  and update `.notes/<slug>-ledger.md` with the round's finding ids and status.
- A fix that changes a rule beyond its finding needs a test in the same round. The fix brief tells
  the implementer to return such a change as a question, and states each finding's cause scope:
  local to the cited line, or also present elsewhere. It carries the finding and its scenario, not
  the reviewer's text, and a grep of the changed fact's key terms over the document set and its
  siblings. The fixer changes only the words the finding names, and their copies among the grep hits,
  and checks the result against the code. A grep hit that states the same fact is a copy, edited
  within an "also present elsewhere" cause scope; the fixer reports any other hit.
- Sweep the digest once the report is delivered, per the `note` skill. Persist a report the author
  works from over several sessions where the project keeps documents, and hand back the path.

## Never

- Never dispatch the same agent twice over one target for confidence. Dispatch a second kind
  of agent or verify the finding.
- Never merge the altitudes into one ranking.
- Never re-run the collector to answer one question.
- Never drop an earlier must-fix without checking it. Not raised this round is not resolved.
