# Fresh-reader check

A fresh-reader check has a reader with no context read a document and report what it cannot follow.
The reader is a fresh `general-purpose` agent that gets only the document's path.

## Which documents

Every new or substantially rewritten document gets the check, and no other document does. A document
is a file of the kind "documents" in `review-policy.md` that is written for a person. Agent, skill and
knowledge prompts, `AGENTS.md`, `CLAUDE.md`, changelogs and files under `.notes/` are not documents.
`<base>` is the goal's base branch and `<fork point>` is `git merge-base origin/<base> HEAD`.

| Term | Check, on the commit round 1 reads |
|---|---|
| New | `git cat-file -e <fork point>:<path>` fails and `git diff -M --name-status origin/<base>...HEAD` shows no rename to the path |
| Substantially rewritten | `git diff -M --numstat origin/<base>...HEAD -- <path>` shows added lines of at least half the file's present lines (`wc -l`) |

## The pass

The reader:

1. retells each section in its own words, in one to three sentences;
2. lists each term the document uses and does not explain;
3. lists each rule without an example and each pair of terms that name one thing.

The author agent of the document compares each retelling with its section and returns each mismatch.
The orchestrator reads no source and does not compare.

| Result | Rank | Consequence |
|---|---|---|
| Wrong retelling; unexplained term | `SHOULD-CONSIDER` | Fixed in the round; open after round N it fails the job |
| Every other item | `suggestion`, no severity | The author applies or declines it; nothing waits |

## Rounds

- Review round k holds the reviewer pass and the fresh-reader passes. Both share the limit N.
- Round 1 runs one pass per document. Each pass reads the whole document, not the diff.
- The changed lines of round k (k ≥ 2) are those of `git diff <commit round k-1 read>..HEAD` over
  the document set.
- Rounds 2..N run one pass per document that has a changed line or a finding of the previous round,
  and compare only the sections with a changed line or an earlier finding.
- The reader reads whole documents and gets no briefing on earlier findings.
- The orchestrator sorts the findings by line. A finding of the previous round and a finding on a
  changed line belong to the round.
- Any other finding is a new topic: it belongs to the round only when it is a behaviour defect. The
  orchestrator drops a new topic that is not one.
- The reader's brief carries no Decisions or Settled list. The orchestrator drops a reader finding
  that a Decision answers.
