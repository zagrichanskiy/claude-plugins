# Dispatch estimate and split: procedure

The effective `delivery` is the stated value, else `cure-job config get handoff.delivery`. The cap is
`cure-job config get split.limit`. Run `cure-job` as `<plugin-root>/bin/cure-job`.

## Sequence

| # | Action |
|---|---|
| 1 | Estimate the change per repository (section "Estimate"). |
| 2 | Add the current diff of the target PR, for the size decision of rows 3 and 4 only. Run `git -C <repo> fetch`, then `git -C <repo> diff --shortstat origin/<base>...<branch>`, insertions plus deletions; M is the result. `<base>` is the handoff `base`, resolved as `job.md` Input resolves an omitted `base`; when `origin/<base>` is absent, use the local `<base>...<branch>`. `<branch>` is the handoff `branch`, resolved as `job.md` resolves an omitted `branch`. When the local ref of `<branch>` is absent, use `origin/<branch>`. M = 0 when `<branch>` is absent locally and on `origin` (check each with `git rev-parse --verify -q`), as with the branch of an `after` predecessor. Skip this row for a small change (see `ticket`, `branch` in `SKILL.md` Fields). The sum of estimate and M, per repository, goes into no handoff. |
| 3 | No repository sum above the cap: the work stays in one ticket and one pull request, even when it holds several features. Add the Settled line "Estimate: ~N changed lines" (N is the repository estimate, without the diff; "in <repo>" and one line per repository when there are several) and write one handoff. Done. |
| 4 | Otherwise cut the work into parts by the split rule and draft one handoff per part. When the existing diff takes the sum over the cap, the PR stays as it is. Part 1 commits on the PR's own branch with the budget cap minus M. When that budget is 0 or less, part 1 gets no new work and is not queued, and new work starts at part 2 (see `after`, `base` and `branch` in "Part handoffs"). Further parts (2 to n) have the budget cap and are stacked on part 1's branch (the draft's `branch:`, else the head branch of the PR) through `after`; under `delivery: pr` each has a new ticket and branch. |
| 5 | Only with the effective `delivery: pr`, create the tickets of parts 2 to n (read `split-tickets.md`). Part 1 keeps the ticket and branch of the unsplit draft. A repository with no usable tracker is a case where the work cannot be cut: no ticket and no split. When the work cannot be cut, write one handoff with the Estimate line and tell the user in the report why. |
| 6 | Keep the drafts. Write nothing yet. |

## Estimate

1. From the conversation, `## Understanding` and `## Sources`, list every file the work changes: new, edited, deleted, tests, docs. Read each file to be edited.
2. Per file, estimate added plus deleted lines with a one-phrase basis. Apply the per-file items of the estimate rule in `<plugin-root>/skills/goal/sizing.md` "Sizing a goal"; the reserve and the consult comparison belong to step 3.
3. Sum per repository, then add a review reserve of 50%. The unit is insertions plus deletions of `git diff --shortstat <base>`. When the raw estimate of a `designer` or `architect` consult is larger than the raw sum, use it before the reserve.
4. Run `<plugin-root>/bin/cure-job stats --repo <repository directory name>` (the basename of the first repository) and `grep '| <repo> |' ~/.claude/retros/stats.md` (read-only history). `cure-job stats` counts the lines of a job's repositories together, filed under its first repository: compare the total of a multi-repository estimate, not one repository's sum, against the lines median of each tier shown, and against the `lines` of a row that is a similar goal.

## Part handoffs

| Field | Value |
|---|---|
| `outcome`, `## Understanding`, `device` | Per part. `## Understanding` follows "Part spec rules". `device: bench` only if the part needs the bench. |
| `## Settled` | The applicable lines, plus "Estimate: ~N changed lines" (N is the part's own estimate, without the diff; "in <repo>" and one line per repository when there are several) and "Split: part k of n". A `Review rounds:` line goes only into the part on that PR's branch. Part 2 with part 1 not queued also has "Base: the PR branch of split part 1". |
| `## User's words`, `## Sources`, `Resource risk:` lines, `## Tools` | Copied verbatim into each part. |
| `--since` | The same for each part. |
| `## Open` | Each item goes into the first part it affects. |
| `after` | Part 1: the `after` of the unsplit draft, if any. Part k > 1: the job id of part k-1, printed by `cure-job new`; part 2 with part 1 not queued: the `after` of the unsplit draft. |
| `base` | Part 2 with part 1 not queued: the head branch of the PR. Other parts: as the unsplit draft. |
| `ticket` | Part 1: the `ticket` of the unsplit draft. Part k > 1, `delivery: pr`: the part own ticket. Part k > 1, `delivery: commit`: the session ticket. |
| `branch` | Part 1: the `branch` of the unsplit draft (omitted when the draft omits it). Part k > 1, `delivery: pr`: `<ticket>_<slug>`, with the ticket in the branch form of `skills/split/SKILL.md` section "Tickets" (`<tid>`). Part k > 1, `delivery: commit`: the `branch:` value of part 1, else the head branch of the PR; the parts stack as commits on it. |
| `--ticket-summary` | The title of the part's `ticket`, read as in `fields.md`. |
| Slug | `<slug>-part<k>`, for parts k > 1. |

## Part spec rules

Each part's `## Understanding` and ticket body, including any list of events or scope items in the ticket body, follow them:

1. List only the items this part owns. Mark each item an earlier part delivers as "delivered by part j", and each item a later part delivers as "owned by part k", in a separate list, not as work. The marking applies to the handoff only. The ticket body lists the delivered items as prerequisites present at the base, omits the later parts' items, and names no part or ticket.
2. For each config key the text cites, say whether it exists at the base of this part. A key that a later part adds is marked "not yet".
3. Name each line a downstream reader parses, with its exact form: the file, the line text and the parser.
4. A part that creates a file format includes the format's frontmatter block.
5. A state whose action a later part adds gets an interim procedure in this part: what the user or dispatcher does meanwhile.
6. A "no references" acceptance criterion excludes migration code. Name the paths it excludes.
7. Name fields as they are in the file: handoff `repos`, not the row field `resources`.

## Split rule

1. Cut only the repository over the cap.
2. A whole feature is the packing unit. A single feature over the cap is cut by layer: types and interfaces, implementation, callers and wiring, removal of what was replaced, docs.
3. Use the fewest parts, each at or below the cap. Pack whole features into the parts up to the cap. A part may hold several features. One part per feature is not required.
4. Tests go with the code they test.
5. No part leaves a caller of something that does not exist yet. Each part builds and passes its tests alone.
6. A repository at or under the cap stays whole and goes with the part that needs it. That part lists both repos, the delivering repo first.
7. With two repositories over the cap, the provider repository parts come first.
8. The parts form one linear chain.
