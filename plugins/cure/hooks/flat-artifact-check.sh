#!/bin/sh
# PreToolUse: deny writing a commit message, pull request, issue or MCP write whose text has an
# identifier without its name or a soft-offer closer. These texts outlive the session, so this is
# where a check can stop the text before anyone reads it. Code spans, fenced blocks and URLs are
# skipped, so quoting a pattern is not a violation. An MCP call is a write when the first read or
# write verb among the words of its action is a write verb.
payload=$(cat)
commit=

tool=$(printf '%s' "$payload" | jq -r '.tool_name // ""')

case "$tool" in
  Bash)
    command=$(printf '%s' "$payload" | jq -r '.tool_input.command // ""')
    printf '%s' "$command" | grep -Eq 'git([[:space:]]+-[Cc][[:space:]]+[^[:space:]]+)*[[:space:]]+commit|gh[[:space:]]+(pr|issue)[[:space:]]+(create|edit|comment)' \
      || exit 0
    printf '%s' "$command" | grep -Eq 'git([[:space:]]+-[Cc][[:space:]]+[^[:space:]]+)*[[:space:]]+commit' && commit=1
    text=$(COMMAND=$command perl -MText::ParseWords -e '
      my $command = $ENV{COMMAND};
      my @text;
      while ($command =~ /<<-?[ \t]*([\x27"]?)(\w+)\1[^\n]*\n(.*?)\n[ \t]*\2[ \t]*(?:\n|$)/gs) {
        push @text, $3;
      }
      my @words = shellwords($command);
      unless (@words) { print $command; exit }
      my %message = map { $_ => 1 } qw(-m --message -t --title -b --body);
      my %file = map { $_ => 1 } qw(-F --file --body-file);
      for my $i (0 .. $#words) {
        my $word = $words[$i];
        if ($message{$word} && $i < $#words) { push @text, $words[$i + 1] }
        elsif ($word =~ /^--(?:message|title|body)=(.*)/s) { push @text, $1 }
        elsif ($word =~ /^-m(.+)/s) { push @text, $1 }
        elsif ($file{$word} && $i < $#words) { push @text, "\0" . $words[$i + 1] }
        elsif ($word =~ /^--(?:file|body-file)=(.+)/s) { push @text, "\0" . $1 }
      }
      for (@text) {
        next unless s/^\0//;
        my $name = $_;
        $_ = "";
        next if $name eq "-" || !-f $name;
        open my $fh, "<", $name or next;
        local $/;
        $_ = <$fh>;
      }
      print join "\n", @text;
    ')
    ;;
  mcp__*)
    # The action is the last `__` segment, split into words on `_`, `-` and camelCase. Its first
    # read or write verb word decides: a write verb is checked; a read verb or no verb passes.
    verb=$(printf '%s\n' "${tool##*__}" \
      | sed -e 's/\([a-z0-9]\)\([A-Z]\)/\1_\2/g' -e 's/\([A-Z]\)\([A-Z][a-z]\)/\1_\2/g' \
      | tr '_-' '\n\n' | tr '[:upper:]' '[:lower:]' \
      | grep -xE 'get|search|filter|list|read|view|create|update|edit|add|post|send' | head -n 1)
    case "$verb" in
      create|update|edit|add|post|send) ;;
      *) exit 0 ;;
    esac
    text=$(printf '%s' "$payload" | jq -r '
      [.tool_input | .. | objects | to_entries[]
        | select(.key | IN("comment_text", "body", "description", "markdown_description", "name", "title", "content", "text", "message"))
        | .value | strings] | join("\n")')
    ;;
  *)
    exit 0
    ;;
esac

findings=$(printf '%s' "$text" | COMMIT=$commit perl -0777 -ne '
  s/```.*?```//gs;
  s/`[^`\n]*`//g;
  s{https?://\S+}{}g;
  # In a commit message, a work-item number, step number or step range is a reference.
  if ($ENV{COMMIT}) {
    s/\bwork\s+items?\s+#?\d+(?:\.\d+)?//gi;
    s/\bsteps?\s+\d+(?:-\d+)?//gi;
  }
  # An identifier with a number must carry its name in parentheses right after it.
  while (/\b((?:item|task|control|question|section|requirement|epic|milestone|step)s?\s+#?\d+(?:\.\d+)?|(?:RND|OPS|SEC)-\d+|(?:PR|issue)\s+#\d+)(?![\d.])(?!\s*\()/gi) {
    print "bare identifier: $1\n";
  }
  # Soft offers and permission-asking closers.
  while (/((?:want me to|would you like|do you want me|should i|shall i|say if you want|let me know if|if you want,? i)\b[^.?!\n]{0,60})/gi) {
    print "soft offer: $1\n";
  }
' | sort -u | head -12)

[ -n "$findings" ] || exit 0

reason="Flat register, fix and retry:
$findings
Write each identifier with its name in parentheses; drop soft offers."

jq -n --arg r "$reason" \
  '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $r}}'
