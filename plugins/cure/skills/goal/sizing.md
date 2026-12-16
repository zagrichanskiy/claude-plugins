# Sizing a goal and the retrospective

## Sizing a goal

Bound a goal by deliverables: one reviewable concern, one PR, and a done-when list the user can
re-run. A change past the split cap is split at the size check into stacked parts (`cure:split`).
Size never stops or fails a job.

- Count changed lines per repository: insertions plus deletions of `git diff --shortstat <base commit>`
  (work item 1's record; for a branch that took `update-branch`, the sum over its segments of the net
  `git diff --numstat <segment start> <segment end>`: a segment runs from the base commit or a merge
  commit to the next merge's first parent, or to `HEAD`), plus the lines of untracked files
  (`git ls-files -z --others --exclude-standard | xargs -0 cat | wc -l`), excluding the paths of the
  dirty-tree baseline. For each merge commit in the range, add the changed lines of
  `git log --remerge-diff -1 <merge>`. Do not use `git add -N`; its entries break `git stash` and `git rebase`.
- In a Light or Full goal, record the cap in Settled at draft time: read
  `<plugin-root>/bin/cure-job config get split.limit` and write "Split cap: <limit> changed lines".
  The size check reads the cap from there.
- The estimate rule. The unit is insertions plus deletions.
  - Estimate tests apart from code, at 2x the code they cover. Validator tests are estimated per key.
    A legacy parser is estimated separately.
  - Deleted, moved and regenerated files (such as SVGs) count in full.
  - List the callers of each changed symbol and the docs that state a changed term. Estimate the lines
    that change in each, not the file in full.
  - A `designer` or `architect` consult estimates raw changed lines, without the reserve. The goal
    takes the larger of its raw estimate and the consult's.
  - Add a review reserve of 50% on top of that.
  - The Settled line may end `, M files` (`Estimate: ~N changed lines, M files`; M from the consult).
  - A dependency whose lock or generated files add more than 100 changed lines for one import is refused: the job finds another way or leaves it out, and reports it.
- The test-author brief states a line budget, the test estimate, beside the list of behaviours to
  cover.
- A goal with a test-author step has a work item between the implementer item and the test-author
  item. It measures the diff as above and prints the count.
- The cut line divides a change into a delivered part and a rest. The goal writer plans it. Under
  `delivery: pr`, it rewords the ticket to the delivered part and opens a new ticket for the rest.
  With no usable tracker it applies no cut. Each ticket has one PR per repository per part, and the PR does
  not reference the split.
- To size a goal from earlier ones, run `<plugin-root>/bin/cure-job stats --repo <repository
  directory name>` (the basename of the goal's first repository; median turns, tokens and lines per
  tier) and `grep '| <repo> |' ~/.claude/retros/stats.md` (read-only history). Do not read the
  retrospectives for this.

## Size-check item

Write the item directly before the push item (K), after the last review round and commit. Under
`delivery: commit` there is no push item: it sits directly before the retrospective item. Copy this
text into the item, with `<plugin-root>` filled in:

```markdown
Size check, as `<plugin-root>/skills/goal/size-check.md` states. The item runs `cure:split` when
the PR diff (`size-check.md` defines it) passes the cap (`split.limit`), whatever `split.factor`
found. A job diff past `split.factor` × the estimate only adds a `Wn` row and a proposal to the
retrospective file. Actions it may
run, directly or through `tracker`: those of `skills/split/SKILL.md`,
`skills/split/git.md` and `agents/tracker.md`. Under `delivery: commit` it pushes nothing and creates
no ticket or pull request.
```

## The retrospective

A Solo goal writes none. The format is the retrospective bullet of `rules.md` "Light and Full".

- It lives in `~/.claude/retros/`, never in `.notes/`. The user runs `/cure:retro`, which turns its
  proposals into issues and deletes it.
- "Where it went wrong" rows (`W1…Wn`) cite the turn, agent, finding id or command: rework, stale
  facts in the goal file, a stop, a permission prompt, a round that found only `NITPICK`.
- It holds no measurements: `cure-job finish` records a job's measurements (`cure-job stats`); a
  direct run records none. Assumptions and answered questions stay in the ledger, and the printed
  summary lists them.
- The session writes proposals only. It never edits a plugin or a skill.
