# Re-check mode (review-change step 1a)

| Agents | Condition |
|---|---|
| Resumed from the previous round | None on diff size. A resumed agent re-checks a diff range of any size. |
| Freshly dispatched | The diff since the last round touches 5 files or fewer and 200 changed lines or fewer (`git diff --stat <last-round-ref>..HEAD`; with a caller's `Target:` range, the caller's `Diff:` file). |

The per-leg budget of step 1 still applies.

- Give each resumed agent the ledger ids still open, from `.notes/<slug>-ledger.md`, and a diff range
  (`git diff <last-round-ref>..HEAD`; with a caller's `Target:` range, the caller's `Diff:` file) instead of a digest.
- Give a fresh agent the diff range and its `Previous:` line, with no ledger ids.
- Add the caller's brief `Round:` line, if it has one, to every agent, resumed or fresh. Give each agent the caller's `Conversation:`, `Table:`, `Decision log:`, `Threat model:` and `Previous:` lines. `Previous:` is the agent's own earlier report, not a topic brief; carry-over of other agents' findings stays with the merge.
- Do not re-run the collector. `<last-round-ref>`: see step 5.
- For a C++ change, the previous round's gating stands. Skipped agents stay skipped and are listed
  again in the report. Resume every gated-in `cg-*` agent of the previous round, not only those that
  raised the round's ids.
