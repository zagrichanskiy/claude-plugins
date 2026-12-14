#!/bin/sh
payload=$(cat)

match=$(printf '%s' "$payload" | jq -r '
  select(.agent_type == "cure:reference-check" and (.tool_name | IN("WebFetch", "WebSearch")))
  | "allow"' 2>/dev/null)

[ "$match" = allow ] || exit 0

jq -n '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "allow",
  permissionDecisionReason: "cure:reference-check opens its primary sources"}}'
