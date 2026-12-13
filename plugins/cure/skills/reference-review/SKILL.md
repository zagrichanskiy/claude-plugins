---
name: reference-review
description: Runs the proposal-blind review of a change by the reference-check agent from a brief file. Run by the orchestrator in round 1 of a Light or Full job, and by review-change when its caller has not, with the brief file path as the argument.
context: fork
agent: cure:reference-check
background: false
arguments: [brief]
allowed-tools: Read, WebFetch, WebSearch
---

Read the brief file at '$brief' and the diff file it names. Task: REVIEW, as the brief states it.
