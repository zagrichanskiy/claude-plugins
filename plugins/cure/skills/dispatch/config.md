# Dispatch configuration

The configuration file is `${CURE_JOB_CONFIG:-${XDG_CONFIG_HOME:-~/.config}/cure/config.json}`. One file serves all jobs. A missing file means the built-in defaults. The defaults live only in the key table of `config.py`. `config.example.json` in this directory is generated from that table and is never read at runtime.

Read a value with `<plugin-root>/bin/cure-job config get <key>`; it prints JSON. Never read the file.

## Config errors

A config error is a parse error, a bad value, an unknown key, a removed key, or a `config.json` at the
old location `${CURE_JOB_ROOT:-~/.claude/cure}/config.json` while the new path is missing
(`cure-job config init` moves it). A bad key takes its default; an unparseable file gives all defaults.

## Keys

| Key | Used for |
|---|---|
| `handoff.delivery` | `delivery`, when the user did not state it. |
| `handoff.branch` | Values: `new` (default), `current`, or a literal branch name. `cure:goal` applies it when the handoff omits `branch` (`skills/goal/job.md` Input). |
| `reviews.Solo`, `reviews.Light`, `reviews.Full` | Review rounds per tier; one round is one reviewer pass (bounds: Solo 0, Light 1 to 3, Full 2 to 3; defaults 0, 2, 3). `skills/goal/delegation.md` "Agent tier" states how the goal uses them. |
| `launch.allow-rules` | Permission rules a job session loads in addition to the built-in launch set (`${CLAUDE_PLUGIN_ROOT}/knowledge/dispatcher/checks.md`, "Permission rules the worker loads"). |
| `split.limit` | Integer from 100 to 5000 (default 1200). The cap: the split threshold, the largest changed-line count of a part and the PR-diff threshold of the goal size check. |
| `split.factor` | Number from 1.0 to 1.9 (default 1.5). `cure:goal` uses it only for the overrun check: a job diff past `split.factor` × the estimate adds a retrospective row. It neither triggers `cure:split` nor changes the cap. |
| `split.tracker` | Where a ticket for split-off work is created. Values: `github` (default; an issue in the delivering repository, through `gh`), `jira` (through a Jira command or MCP tool of the dispatching session) or `clickup` (through the ClickUp MCP tools of the dispatching session). `cure:split` picks the tracker by the ticket form, and by this key only with no ticket; a `KEY-N` ticket is ClickUp when this key is `clickup`, else Jira. |
| `split.jira-command` | Shell command template with `<title>`, `<body>` and an optional `<project>` (the project key of the ticket of the job's branch) that creates a Jira ticket and prints its key (default empty). Used only by `cure:split` when `tracker` has no Jira MCP tool; `jira` there fails preflight while it is empty. |
