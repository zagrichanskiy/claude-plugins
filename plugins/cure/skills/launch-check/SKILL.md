---
name: launch-check
description: Runs the reference check on a handoff before its goal is written. Use from the dispatcher's goal step (action `draft`) and from a direct goal run, never on a goal that is already approved.
context: fork
agent: cure:reference-check
background: false
arguments: [handoff]
allowed-tools: Read, Grep, Glob, WebFetch, WebSearch, Bash(${CLAUDE_PLUGIN_ROOT}/bin/cure-job reference-brief *)
---

Plan check input, built by `cure-job reference-brief`. It holds no proposal of the session:

!`${CLAUDE_PLUGIN_ROOT}/bin/cure-job reference-brief '$handoff'`

Task: plan check.
