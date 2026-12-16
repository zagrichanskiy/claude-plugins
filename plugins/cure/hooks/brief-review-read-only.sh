#!/bin/sh
payload=$(cat)

[ -n "$CLAUDE_PLUGIN_DATA" ] || exit 0
sessions="$CLAUDE_PLUGIN_DATA/dispatcher-sessions"

session=$(printf '%s' "$payload" | jq -r '.session_id // "" | select(test("^[A-Za-z0-9-]+$"))' 2>/dev/null)
[ -n "$session" ] || exit 0

role=$(printf '%s' "$payload" | jq -r '
  if .agent_type == "cure:dispatcher" and (.agent_id // "") == "" then "dispatcher"
  elif (.agent_type // "" | IN("cure:designer", "cure:architect"))
       and (.tool_name // "" | IN("Read", "Grep", "Glob", "SubagentHandback") | not) then "reviewer"
  else "" end' 2>/dev/null)

case "$role" in
  dispatcher)
    [ -e "$sessions/$session" ] && exit 0
    mkdir -p "$sessions" && : > "$sessions/$session"
    find "$sessions" -type f -mtime +30 -delete 2>/dev/null
    ;;
  reviewer)
    [ -e "$sessions/$session" ] || exit 0
    jq -n '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny",
      permissionDecisionReason: ("a brief review in the dispatcher reads with Read, Grep and Glob"
        + " and reports with SubagentHandback only")}}'
    ;;
esac
exit 0
