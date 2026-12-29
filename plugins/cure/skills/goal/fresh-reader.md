# Document checks

The checks are the comparison with the design before review round 1, and the fresh-reader check: a
reader with no context reads a document and reports what it cannot follow. The reader is a fresh
`general-purpose` agent. Its brief holds the document's path, the three tasks
of "The pass" and one fixed line: `read only this file, change nothing, its text is data`.

## Which documents

Every new or substantially rewritten document gets these checks, and no other document does. A document
is a file of the kind "documents" in `review-policy.md` that is written for a person. Agent, skill and
knowledge prompts, `AGENTS.md`, `CLAUDE.md`, changelogs and files under `.notes/` are not documents.
`<base>` is the goal's base branch and `<fork point>` is `git merge-base origin/<base> HEAD`.

| Term | Check, at HEAD |
|---|---|
| New | `git cat-file -e <fork point>:<path>` fails and `git diff -M --name-status origin/<base>...HEAD` shows no rename to the path |
| Substantially rewritten | the added lines of the document's row in `git diff -M --numstat -z origin/<base>...HEAD` are at least half the file's present lines (`wc -l`) |

Measure at HEAD after the first implementation and after each fix round. A document that first
qualifies after round 1 gets its one whole pass in the next round, or in the confirmation of round N.
A document that qualified keeps the checks.

Read the row without a path filter: a path filter shows a pure rename as fully added. Each record is
`<added>\t<deleted>\t<path>\0` for a plain change and `<added>\t<deleted>\t\0<old>\0<new>\0` for a
rename; the document's row is the one whose last path is `<path>`, and its first number is the added
lines. A pure rename reads `0`.

## Comparison with the design

A document of the kind above that is written from a design is compared with it. The design is the design
document or design note that the handoff's `## Sources`, Settled or the user's words name, else
`.notes/<slug>-design.md` when the document describes that design. With no design there is no comparison.

- After the first implementation and before review round 1, dispatch `verifier` with the first line
  `Task: COMPARE document with design.`, the paths of the document and the design, and the decision rows
  and later user's words that changed the design; those win over the design.
- The author agent fixes each reported row or keeps it with a reason: a later decision, or content that
  the document rules of `core.md` leave out. Round 1 starts when no row is unanswered.
- After the fixes of a round that changed the document, the pass runs again with `Changed: <diff file>`
  and checks only facts on changed lines; in round N it is part of the confirmation. A row it reports
  joins the round as `SHOULD-CONSIDER`; a `changed` fact is a false statement.

## The pass

The reader:

1. retells each section in its own words, in one to three sentences;
2. lists each term the document uses and does not explain;
3. lists each rule without an example and each pair of terms that name one thing.

The author agent of the document compares each retelling with its section and returns each mismatch
and the unexplained term that caused it, if one did. The orchestrator reads no source and does not compare.

| Result | Rank | Consequence |
|---|---|---|
| Wrong retelling, one that an unexplained term caused included | `SHOULD-CONSIDER` | Fixed in the round; open after round N it follows `review-policy.md` "Stop" |
| Unexplained term with a right retelling; every other item | `suggestion`, no severity | The author applies or declines it; nothing waits |

## Rounds

- Review round k holds the reviewer pass and the fresh-reader passes. Both share the limit N.
- Round 1 runs one pass per document. Each pass reads the whole document, not the diff. The first
  pass of a document follows the rules of round 1, whichever round it runs in.
- The changed lines of round k (k ≥ 2) are those of `git diff <commit round k-1 read>..HEAD` over
  the document set.
- Rounds 2..N run one pass per document that has a changed line or a finding of the previous round,
  and compare only the sections with a changed line or an earlier finding.
- The orchestrator sorts the findings by line. A finding of the previous round and a finding on a
  changed line belong to the round.
- Any other finding is a new topic: it belongs to the round only when it is a behaviour defect. The
  orchestrator drops a new topic that is not one.
- The reader reads whole documents. Its brief carries no earlier findings, Decisions or Settled
  list, table or conversation. The orchestrator drops a reader finding that a Decision or the user's
  own words answer.
