# AGENTS.md

See [README.md](README.md) for what this repository contains and how to install it. This file
records only what reading the files will not tell you.

## Editing a plugin has no effect until its version is bumped

Installed plugins are cached at `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`, keyed
by the `version` in `plugin.json` — not by file mtime. Editing anything under `plugins/<name>/`
leaves the installed copy serving the old snapshot.

Bump the version once per branch, not per commit.

After any content change: bump `version`, then

```sh
claude plugin marketplace update zagrichanskiy
claude plugin update cure@zagrichanskiy
```

and restart Claude Code.

## An agent with the wrong frontmatter keys fails silently

An agent file needs `name:` and `tools:`. Omit `name:`, or write `allowed-tools:` (the *skill* key)
instead of `tools:`, and the agent is skipped at load with no error — it simply never appears in the
agent list. Three agents in `cure` were broken this way before being moved here.

An *unknown* key is ignored just as quietly, so a typo costs the setting rather than the load:
`efort: high` is not a failure, it is an agent at default effort. `scripts/lint-plugin.py` is the
gate — it checks that every agent carries `name:` (matching the file name), `tools:` and
`description:`, that every skill carries `description:` and uses `allowed-tools:`, that no key is
unknown, and that `model:`, `effort:`, `autoCompactWindow:` and `maxTurns:` hold accepted values:

| Key | Accepted values |
|---|---|
| `model` | `opus`, `sonnet`, `haiku`, `fable`, `inherit` |
| `effort` | `low`, `medium`, `high`, `xhigh`, `max` |
| `autoCompactWindow` | an integer from 100000 to 1000000 |
| `maxTurns` | an integer from 1 to 1000 |

Run it before every commit; CI runs it on every pull request and every push to `main`. `claude plugin validate .`
checks the manifests only — it says nothing about agent or skill frontmatter, which is why the lint
exists.

`memory: user` sits on `architect`, `designer` and `security-expert`. The key is accepted by the
CLI; its exact effect on a plugin agent has not been verified here, so it was left where it was
rather than propagated to the other agents.

## Collection is separated from judgement on purpose

Two advisory agents (`architect` and `designer`) reviewing one pull request group independently
consumed 4.4 M weighted input tokens across 249 requests, and six findings were reached twice. The
cause was not the agents; it was that each ran its own collection pass over the same source.

`collector` plus `/cure:review-change` exist to fix that, and three properties are load-bearing:

- **The collector never judges.** A digest that contains a severity or a recommendation becomes the
  finding, and the reviewer that cites it inherits a judgement made by the cheap model.
- **The digest is a map, never evidence.** Every finding cites the source file. A digest may be
  wrong; a review built on one that was never checked is worth nothing.
- **Areas are deliberately not divided between reviewers.** Each agent chooses what to open. An
  assigned-area split would cost less again and would miss exactly the defects that cross a
  boundary, which are the ones worth the review.

The reading footer each agent ends with (`Read: N files in full, M sampled; digest: used | absent.`)
is the only measurement of whether this keeps working. Do not remove it from `core.md` or the agent
files.

## The brief reviewers' read-only limit is a hook keyed on the dispatcher's session

`hooks/brief-review-read-only.sh` denies `cure:designer` and `cure:architect` every tool but Read,
Grep and Glob while they run inside the dispatcher's session, where no one answers a permission
prompt. Hook input names only the subagent's type, never the session's `--agent` (hooks page,
common input fields), so the hook records each session whose main thread is `cure:dispatcher`
under `${CLAUDE_PLUGIN_DATA}/dispatcher-sessions/<session_id>` and matches a subagent's
`session_id` against it. An environment variable in the dispatcher's `--settings` was rejected:
`cure-job launch` starts job sessions from the dispatcher's shell, and they could inherit it.
`disallowedTools` was rejected: it applies to every run of the agent, and both agents write
documents.

## Advisor and reviewer knowledge is loaded by mode and by language, never all

`designer` and `architect` each read `core.md`, their mode's checklist and pattern catalogue, and
only their mode's supplement under `knowledge/design-advisor/lang/` for each language the target is
written in. Nothing language-specific belongs in the shared checklists or pattern catalogues: a C++
review should not carry Python advice in its context on every request, nor the other way round.
`reviewer` follows the same rule with `knowledge/reviewer/lang/<language>.md`. To add a language,
add `lang/<language>-design.md` and `lang/<language>-architecture.md` under `design-advisor/`,
`lang/<language>.md` under `reviewer/`, and a row to the extension tables in `core.md` and
`agents/reviewer.md`.

## Design review output has a required structure, and merges keep it

A review of log-manager dispatched `designer` with a brief that asked for coroutine lifetimes and
bugs, ranked by severity. All four of its must-fix findings came back as behaviour bugs, and the
merged report, ranked globally, reduced its class-level findings to one-line bullets and dropped
the proposed interfaces. Three things now prevent that, and each is load-bearing:

- `core.md` ground rule 5: a bug is listed under *Out of altitude*, never ranked, even when the
  brief asks for bugs.
- The review skeletons in both checklists: the per-type or per-component assessment and the
  pattern assessment are required and come before the findings.
- `review-change` step 4: one section per altitude at full depth, and agreement between agents is
  never a rank boost.

## Independent agents drop findings between rounds

Round 3 of the log-manager review ran on the same commit as round 2. Three round-2 must-fixes came
back from no agent: a use-after-free on SIGTERM, a NAND board given the eMMC storage profile, and a
web endpoint that still read the journal the change had made volatile. The merging session found
all three still present. The reviewer had missed the use-after-free in both rounds, although the
C++ supplement named the pitfall. Each of these guards addresses one miss; keep them:

| Miss | Guard |
|---|---|
| Earlier must-fix not raised again | `review-change` step 4 carry-over table; the merger re-checks before dropping |
| Use-after-free after `co_await` | `reviewer.md` teardown walk; `reviewer/lang/cpp.md` owner-destroyed item |
| Per-machine profile wrong for the board | `checklist-architecture.md` §4, check each selection against the machine file |
| Consumer of the replaced mechanism left behind | `checklist-architecture.md` §2 replacement item; `collector.md` §4 consumer sweep |
| "Nothing else syncs" built on a grep for `fsync` only | `core.md` rule 12 and `reviewer.md`: an absence claim names its search |

The earlier findings are deliberately not given to the agents. That would be a topic brief, which
`review-change` step 3 forbids; the carry-over check belongs to the merge. An agent's own earlier report in a continued round (`Previous:`) is not a topic brief; carry-over of other agents' findings stays with the merge.

## Goals that edit cure's own prompts

These rules apply to a goal written for this repository whose work changes a prompt under
`plugins/cure/`. All tiers follow them. Cure reads a repository's `CLAUDE.md`, not this file, so a
goal for this repository names `AGENTS.md`.

| Change | Rule |
|---|---|
| How a job is launched or resumed | The goal names `agents/dispatcher.md` and `knowledge/dispatcher/flows.md` in the work item that makes the change. |
| A format a run session follows | The goal names `skills/goal/rules.md` or `skills/goal/short-holds.md`, and its copy in `agents/orchestrator.md`, in the work item that makes the change. |
| A step added to the dispatcher | A statement under Decisions or Settled in the goal names each `cure-job next` action (a row of the Actions table in `agents/dispatcher.md`) whose procedure runs the step. |
| A review brief for `reference-check` | It carries `Target:`, `Diff:`, `Outcome:`, `Decisions:`, `Round:`, `Previous:` and `Task:` only, never Proposals, Reference or Settled: the agent is worth something only as an answer independent of the session's plan. It is started with the Agent tool as subagent `cure:reference-check`, never as a forked skill: other subagents that Claude starts with the Agent tool can still call `WebFetch` themselves (sub-agents page); observed on cure 0.94.0, 2026-12-13, the check run as a forked skill held only Read, Grep and Glob. Its web permission comes from a plugin `PreToolUse` hook scoped to that agent, never from web rules in the launch set: rules passed at launch reach the orchestrator and every subagent, which also hold push and `gh api` rights. |
| A rule, step or term moved, deleted or reassigned | The work item lists every file that holds it, found by a grep over the whole repository, README files included. |

## Git writes run in the job's main session

No agent of a job writes to git or opens a pull request. The orchestrator runs
`skills/goal/git.md`, the worker runs it in Solo, and the session that runs `cure:split` runs
`skills/split/git.md`.

The `delivery` agent did this until 2026-12-15. That day its `git -C <worktree> switch -c
<branch> …` was denied six times, also after allow rules and `autoMode.allow` were added. The
cause was the launch set of cure 0.95.0: its deny rule `Bash(git -C * -c *)` matches that
command, because `*` spans the path and `switch`, and a deny rule wins over every allow rule and
over `autoMode.allow` (permissions page). #175 narrowed it to `Bash(git -C * -c *.*=*)` and one
`Bash(git -C <dir> -c *)` per job directory. The user removed `delivery` all the same («прибереш
того агента взагалі, воно не працює з ним»: remove that agent entirely, it does not work; the
user, 2026-12-15). That is a decision, not a consequence of the cause. The `branch` operation
spells `switch --create`, so no rule that denies `-c` after `git -C`, in any launch set or
settings file, matches it.

A command that no rule of the launch set (`cli/src/cure_job/kinds.py`) matches is gated: in auto
mode the classifier decides it. A command the classifier denies, or a deny rule matches, is a
blocker: the job takes the `needs-input:` exit with an `auto-mode denied:` question.

## cure names no user's tracker

cure is generic. No code, config key, test or doc names a tracker that one user happens to work
with. Tracker access goes through generic interfaces only, such as a configured MCP server and the
tool it exposes.

The tracker-specific code already on `main` predates this rule.

## Marketplace names resembling official ones are rejected

`claude plugin marketplace add` refuses a manifest whose `name` looks like an official
Anthropic/Claude marketplace. `claude-plugins` was rejected on that ground; the marketplace is
therefore named `zagrichanskiy` while the repository is `claude-plugins`. The two do not match by
design.

## Bundled files are addressed through `${CLAUDE_PLUGIN_ROOT}`

Agents and skills that read files shipped alongside them (the `design-advisor` checklists) must use
`${CLAUDE_PLUGIN_ROOT}`, never `~/.claude/...` or a path relative to the working directory. The
plugin's install location varies.

## These agents and skills live only here

They were moved out of `~/.claude/` on each machine, and the user-level copies deleted:

| Machine | Backup |
|---|---|
| macOS | `~/.claude/backups/pre-cure-plugin-20260903-222803/` |
| Linux | `~/.claude/backups/pre-cure-plugin-linux-20260903-231956/` |

There is no user-level copy to fall back on, so a broken commit here removes the agent everywhere.

The Linux machine carried an older, self-contained `designer.md` predating the split into
`knowledge/design-advisor/`. It was discarded, not merged — the split version supersedes it.

## A status line cannot be a plugin component

Claude Code loads plugin components from a fixed set — `skills`, `agents`, `hooks`, `mcp`, `lsp`,
`output-style`, `channel`. `statusLine` is not among them; it is read only from a settings file
(user, project or policy). `plugins/cure/statusline/statusline.sh` therefore ships here but is
reached through `~/.claude/statusline-command.sh`, a shim that globs
`~/.claude/plugins/cache/zagrichanskiy/cure/*/statusline/statusline.sh` and execs the highest
version. The shim is the one piece that has to exist on each machine outside this repository; it
carries no logic that changes, so a version bump needs no edit to it.
