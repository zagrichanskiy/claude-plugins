# Tiers, delegation and tool names

## Agent tier

Choose by judgement from size and risk. A small change that is crucial (security, data loss, a
public interface, hard to reverse) takes a higher tier. A goal that names a
ticket is Light or Full.

| Tier | Choose when | Agents |
|---|---|---|
| Solo | A small, low-risk change | None. The session does the task and runs the done-when checks. |
| Light | A modest change with contained risk | The first design step (a direct run: when its rule asks for it), the `designer` consult and the `architect` pass over it when `rules.md` states them, implementer, `qa`, `verifier` for a document written from a design, `review-change` (the orchestrator runs it) with the roster of `review-policy.md`, retrospective. |
| Full | A large or risky change | The first design step, the `designer` consult and the `architect` pass over it when `rules.md` states them, implementer, `test-author`, `qa`, `review-change` with the roster of `review-policy.md`, `verifier`, retrospective. |

- Every goal has a tier; Solo also gets a goal file. The work items name the tier's agents.
- A job whose `delivery` is `pr` is Light or Full. A goal that writes a new or substantially
  rewritten document (`fresh-reader.md`), or whose repository's skill requires an agent for the
  change, is Light or Full.
- N is the number of review rounds (`review-policy.md`); Light has no live-verification gate. Read N
  once: `<plugin-root>/bin/cure-job config get reviews.<tier>`. Write N = min(`reviews.<tier>`, or
  the higher Light count of the repository's `CLAUDE.md`, 3) into the goal; it is the `--limit` of a
  new review log. Never copy a cap from a handoff or a design source. In a direct run the user's own
  statement may set it.

`<review cause>` of the failure exit:

| Tier | `<review cause>` |
|---|---|
| Light, Full | a false statement or a behaviour defect (a bug, a security hole or data loss) is open after the fixes of review round <N> and their confirmation (N: `review-policy.md`) |
| Solo | none |

A Solo goal differs from the template:

- Work: the read-first line, item 1, the task (in a job run also the table, search and comparison
  items), and a clean-up item only when the task creates a working file. The clean-up item reads
  "Delete `<each working file>`. Keep the goal file." Its done-when item carries at least one path.
  With no working file, write neither.
- No retrospective item, no ledger. The no-backlog done-when item stays.
- Exits: drop `<rounds>`, `<review cause>` and the retrospective clause from the failure exit.
- Rules: the lines "Tier: Solo.", Stops, Permission mode (only when the user chose one) and Waiting.
- No `## Tools` section.

## Delegate, then reflect (Light and Full)

- Branch and commits: the orchestrator's commit messages omit attribution trailers
  (`Co-Authored-By`, `Claude-Session:`, "Generated with") when the user's `CLAUDE.md` forbids
  them. Trailers the repository requires, such as `Signed-off-by:`, stay.
- Agent per step: each work item names its agent. In a direct run an implementation item may name
  the main session as its implementer; `rules.md` "Light and Full" states when the session delegates
  instead. Delegated items with disjoint files run in parallel. Two writing agents that share a CLI or
  a file format get its command names, run semantics and format in both briefs; otherwise the docs
  agent runs after the CLI.
- Round 1 produces a triaged fix list, not fixes. A round that ended on a failed test or check
  counts apart from a round spent on review findings.
- Consultation: `designer` answers class-level questions, `architect` component-level ones. A
  mid-job step that consults both starts them in one message. Record the answer before the
  implementer starts. A class flagged in 2 consecutive review rounds gets a `designer` consult
  before an implementer touches it again; round-1 triage and the PR's first review round count as
  consecutive. A fix or design in a risky area gets a consult before its author starts. Risky areas:
  a rule that every job or run follows (for example a goal rule or an agent prompt), an isolation or
  trust boundary, data deletion, a public interface. The orchestrator never writes the class-level
  decision.
- The `review-change` skill defines the triage words. The ledger holds every finding with its
  status, every assumption and every question with its answer. In rounds 2..N take a fresh, narrow
  reviewer.
- Budget: set a token budget per role. Split work items so that one agent fits in its role's budget.
- Verification: `qa` runs the suite after each fix. Its pass count is a done-when item, and its
  brief gives the expected value of each check. In Full, the `verifier` agent's live output is a
  done-when item; a green suite alone does not clear it. A manual check goes into the PR checklist,
  never into the done-when list.
- Implementer brief: when the repository ships a versioned plugin or package, the brief says to bump
  the version once per branch, not per commit, and points to the repository's version rule when its
  `CLAUDE.md` has one. A work item that names the main session as its implementer says the same.

## Name the tools

- Write the repository's own agents, skills and commands: the build command, the review agent, the
  hardware agent, the PR skill. Never write "verify it works".
- Take the names from the session's agent and skill list (job mode: the handoff's `## Tools`), the
  project's plugin first.
- Prose reviewer: the agent that the repository's `CLAUDE.md` files or `.claude/` name for reviewing
  prose (job mode: `job.md` "Input"), written into the goal's Tools section.
- An agent without the `Skill` tool gets a skill as `rules.md` "Light and Full" states.
