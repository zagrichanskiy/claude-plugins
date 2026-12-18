# Tiers, delegation and tool names

## Agent tier

Choose by judgement from size and risk. A small change that is crucial (security, data loss, a
public interface, hard to reverse) takes a higher tier. A goal that names a
ticket is Light or Full.

| Tier | Choose when | Agents |
|---|---|---|
| Solo | A small, low-risk change | None. The session does the task and runs the done-when checks. |
| Light | A modest change with contained risk | The first design step when its rule asks for it, implementer, `qa`, `review-change` (the orchestrator runs it) with the roster of `review-policy.md`, retrospective. |
| Full | A large or risky change | `architect` first design step, `designer` consult when the job writes code, implementer, `test-author`, `qa`, `review-change` with the roster of `review-policy.md`, `verifier`, retrospective. |

- Every goal has a tier; Solo also gets a goal file. The work items name the tier's agents.
- A job whose `delivery` is `pr` is Light or Full. A goal that writes a new or substantially rewritten
  document (`fresh-reader.md`) is Light or Full.
- Light has N review rounds (N: `review-policy.md`) and no live-verification gate. A repository's
  `CLAUDE.md` may set a higher count; it replaces `reviews.Light` before the min (`review-policy.md`).
- Read N once: `<plugin-root>/bin/cure-job config get reviews.<tier>`. Write N = min(`reviews.<tier>`, or the higher
  Light count of the repository's `CLAUDE.md`, 3) into the goal; it is the `--limit` of a new review log.
  Bounds of `reviews.<tier>`: Solo 0 (default 0), Light 1 to 3 (default 2), Full 2 to 3 (default 3). The CLI
  rejects other values; the min caps a `CLAUDE.md` count at 3. Never copy a cap from a handoff or a design source. In a direct run the user's
  own statement may set it.
- A review round is one reviewer pass, as `rules.md` "Light and Full" defines. A new or substantially rewritten
  document adds its fresh-reader passes, as `fresh-reader.md` defines.

`<review cause>` of the failure exit:

| Tier | `<review cause>` |
|---|---|
| Light | a `MUST-FIX` or `SHOULD-CONSIDER` is open after the fixes of review round <N> and their confirmation (N: `review-policy.md`) |
| Full | a `MUST-FIX` or `SHOULD-CONSIDER` is open after the fixes of a PR's review round <N> and their confirmation (N: `review-policy.md`) |
| Solo | none |

A Solo goal differs from the template:

- Work: the read-first line, item 1, the task, and a clean-up item only when the task creates a
  working file. The clean-up item reads "Delete `<each working file>`. Keep the goal file." Its
  done-when item carries at least one path. With no working file, write neither.
- No retrospective item, no ledger. The no-backlog done-when item stays.
- Exits: drop `<rounds>`, `<review cause>` and the retrospective clause from the failure exit.
- Rules: the lines "Tier: Solo.", Stops, Permission mode (only when the user chose one) and Waiting.
- No `## Tools` section.

## Delegate, then reflect (Light and Full)

- Orchestrator: the main session dispatches, tracks and checks, and runs every git write and pull request itself.
  - Job run: the `cure:orchestrator` session reads no source and edits no code.
  - Direct run: the main session may read source and implement an implementation item or a review
    fix itself, as `rules.md` "Light and Full" states.
- Branch and commits: the orchestrator runs each itself, with explicit paths. No work item
  or agent brief assigns them to `implementer`, `test-author` or `skill-author`; these refuse. The
  orchestrator's commit messages omit attribution trailers
  (`Co-Authored-By`, `Claude-Session:`, "Generated with") when the user's `CLAUDE.md` forbids
  them. Trailers the repository requires, such as `Signed-off-by:`, stay.
- Agent per step: each work item names its agent. In a direct run an implementation item may name
  the main session as its implementer; `rules.md` "Light and Full" states when the session delegates
  instead. Delegated items with disjoint files run in parallel, except that only one agent at a time
  builds, runs tests or runs the full lint in the job's tree. Two writing agents that share a CLI or
  a file format get its command names, run semantics and format in both briefs; otherwise the docs
  agent runs after the CLI.
- Review-then-fix split: round 1 produces a triaged fix list, not fixes. Fixes ship as small PRs per
  component, each with at most N review rounds (N: `review-policy.md`). The cap counts per PR. A round
  that ended on a failed test or check counts apart from a round spent on review findings. A
  `MUST-FIX` or `SHOULD-CONSIDER` open after the fixes of a PR's round N and their confirmation takes the failure exit; no round N+1
  starts. Rounds 2..N re-check only the previous round's fixes and findings and raise no new topic
  except a behaviour defect (a bug, a security hole or data loss), which the job fixes. The orchestrator commits each round's fixes with
  explicit paths, new files included, before the re-check. A pushed branch gets new commits only (`git.md`). The PR's rounds count across jobs
  (`review-policy.md`).
- First design step: Full always; Light only when the job adds a component, a data model, a store, a
  protocol, a public interface, a script or tool of its own, or a new design document; Solo never. One
  `architect` consult per job, with the line `Task: CONSULT, first design step.`, after the fact check
  and before any edit, then `designer` with the recorded answer, only when the job writes source code,
  a script or tests. No opponent agent and no exchange of replies. The user's own quoted words bind; an
  approval of a document covers the document, not each element in it. `rules.md` "Light and Full" has
  the full rule.
- Consultation (a mid-job consult answers only its own question): `designer` answers class-level questions, `architect` component-level ones. A mid-job step that consults both starts them in one message. Record
  the answer before the implementer starts. A class flagged in 2 consecutive review rounds gets a
  `designer` consult before an implementer touches it again; round-1 triage and the PR's first
  review round count as consecutive. A fix or design in a risky area gets a consult before its
  author starts. Risky areas: a rule that every job or run follows (for example a goal rule or an
  agent prompt), an isolation or trust boundary, data deletion, a public interface. After each
  consult, compare its line estimate plus the lines already changed with the split cap, as `rules.md`
  "Light and Full" states. The orchestrator never writes the class-level decision.
- Review loop: done when no `MUST-FIX` or `SHOULD-CONSIDER` is open. The caller's fix step fixes every `NITPICK` and `enhancement`-tagged finding, except a finding
  marked `beyond boundary`, with each round's fixes and writes no backlog
  file. Those of the last round are fixed in the single pass after the last round, which the tests
  and lint verify, with no further review round. A `SHOULD-CONSIDER`
  that needs only an owner decision on behaviour a fix introduced is asked before its round
  closes. The `review-change` skill defines the triage words. The ledger holds every finding with
  its status, every assumption and every question with its answer. In rounds 2..N take a
  fresh, narrow reviewer.
- Budget: set a token budget per role. Split work items so that one agent fits in its role's budget.
- Verification: `qa` runs the suite after each fix. Its pass count is a done-when item, and its brief
  gives the expected value of each check. In Full, a live-verification gate runs before merge: the
  `verifier` agent's output is a done-when item. A green suite alone does not clear it. A manual
  check goes into the PR checklist, never into the done-when list.
- Retrospective: the second-last work item and the done-when item before the clean-up item.
- Implementer brief: when the repository ships a versioned plugin or package, the brief says to bump
  the version once per branch, not per commit, and points to the repository's version rule when its
  `CLAUDE.md` has one. A work item that names the main session as its implementer says the same.

## Name the tools

- Write the repository's own agents, skills and commands: the build command, the review agent, the
  hardware agent, the PR skill. Never write "verify it works".
- Take the names from the session's agent and skill list (job mode: the handoff's `## Tools`).
  Prefer the project's plugin over a general one.
- Prose reviewer: the agent that the repository's `CLAUDE.md` files or `.claude/` name for reviewing
  prose (job mode: `job.md` "Input"). Write it into the goal's Tools section. When the repository
  names none, the Tools section states that the goal has no prose review step.
- `implementer`, `test-author`, `qa`, `reviewer` and the other agents without a `Skill` tool cannot
  invoke a skill. For such an agent write "the orchestrator passes the skill's `SKILL.md` path to the
  agent; the agent reads that file and the docs it routes to". The path is
  `<installPath>/skills/<skill>/SKILL.md`, with `installPath` read from the plugin's entry in the
  plugin directory's `installed_plugins.json`. For a cure skill it is
  `<plugin-root>/skills/<skill>/SKILL.md`.
