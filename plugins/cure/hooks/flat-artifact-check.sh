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
    git_commit='git([[:space:]]+-[Cc][[:space:]]+[^[:space:]]+)*[[:space:]]+commit'
    publish="$git_commit|gh[[:space:]]+(pr|issue)[[:space:]]+(create|edit|comment)"
    printf '%s' "$command" | grep -Eq "$publish" || exit 0
    printf '%s' "$command" | grep -Eq "$git_commit" && commit=1
    text=$(COMMAND=$command PUBLISH=$publish perl -MText::ParseWords -e '
      my ($rest, $publish) = @ENV{qw(COMMAND PUBLISH)};
      my ($shown, @body, @target, @append, @script, @checked, @text) = ("");
      while ($rest =~ s/\A([^\n]*\n)//) {
        my $line = $1;
        $line =~ s{(?<!<)<<(-?)[ \t]*(?:\x27([^\x27\n]+)\x27|"([^"\n]+)"|\\?([\w.-]+))}{
          my ($operator, $tabs, $end) = ($&, $1 ? "\t*" : "", $2 // $3 // $4);
          if ($rest =~ s/\A((?:[^\n]*\n)*?)$tabs\Q$end\E(?:\n|(?=\))|\z)//
            || $rest =~ s/\A((?:[^\n]*\n)*?)[ \t]*\Q$end\E[ \t]*(?:\n|(?=\))|\z)//) { push @body, $1; "\x01$#body\x01" }
          else { $operator }
        }ge;
        $shown .= $line;
      }
      $shown .= $rest;
      $shown =~ s/\\\n/ /g;
      my $used = $shown;
      1 while $used =~ s/(?<head>(?:$publish)[^;&|<>\n]*?\s(?:-[mb]|--message|--title|--body)(?:=|\s*))(?:\x27[^\x27\$`\x01]*\x27|"(?:[^"\\\$`\x01]|\\.)*")/$+{head}_/s;
      my $path = qr/["\x27]?([^\s"\x27|<>()\$`*?\[{~]+)["\x27]?/;
      my $harmless = qr/^\s*(?:git(?:\s+-C\s+\S+)?\s+(?:add|status|diff\s+--stat|commit(?=.*\s-[a-z]*m\s*[^\s"\x27\$]))|wc|ls|test|\[|chmod)\s[^|<>&()`]*(?:[12]?>\s*\/dev\/null\s*|2>&1\s*)*$/;
      my @part = grep { !/$harmless/ } split /;|&&|\|\||\n/, $used;
      my %write;
      for my $n (0 .. $#part) {
        my @mark = $part[$n] =~ /\x01(\d+)\x01/g or next;
        (my $plain = $part[$n]) =~ s/\x01\d+\x01/ /g;
        if (@mark == 1 && ($plain =~ /^\s*cat\s*>(>?)\s*$path\s*$/
          || $plain =~ /^\s*(?:cat\s*\|\s*)?tee(\s+-a)?\s+$path\s*(?:>\s*\/dev\/null\s*)?$/)) {
          ($append[$mark[0]], $target[$mark[0]], $write{$n}) = ($1, $2, $2);
        }
        elsif ($plain =~ m{(?:^|[\s(|/"\x27])(?:(?:ba|da|z)?sh|ssh|eval|source|\.)(?:\s|$)}) { @script[@mark] = (1) x @mark }
      }
      for my $i (0 .. $#body) {
        if (!defined $target[$i]) {
          $checked[$i] = 1;
          $script[$i] ||= $body[$i] =~ /subprocess|system|popen|exec|spawn/i;
          next;
        }
        my ($name) = $target[$i] =~ m{([^/]*)$};
        my $others = join "\n", @part[grep { ($write{$_} // "") ne $target[$i] } 0 .. $#part];
        $others =~ s{[^\s;&|()<>`="\x27]+}{
          my $word = my $glob = $&;
          if ($glob =~ /[*?\[]|\{[^{}]*(?:,|\.\.)/) {
            $glob =~ s/\\|^-\w*F//g;
            $glob =~ s/\$\{?\w+\}?/*/g;
            1 while $glob =~ s/\{[^{}]*(?:,|\.\.)[^{}]*\}/*/;
            $glob =~ s/\[[^\]]+\]/?/g;
            $glob =~ s/^.*\///;
            $glob =~ tr/*//s;
            $glob = join "", map { $_ eq "*" ? ".*" : $_ eq "?" ? "." : quotemeta } split //, $glob;
            $word = $name if $name =~ /^$glob$/;
          }
          $word
        }ge;
        $others = join "\n", $others, @body[grep { $_ != $i } 0 .. $#body];
        $checked[$i] = index($others, $name) >= 0;
        $script[$i] = $checked[$i] && $others =~ m{(?:^|[\s(|/"\x27])(?:(?:ba|da|z)?sh|ssh|source|python[\d.]*|node|perl|ruby)(?:["\x27\s)]|$)}m
          || $others =~ m{(?:^|[(|])\s*(?:(?:\.|env|nohup|sudo|exec|time|timeout\s+\S+|then|do|else|!|\w+=\S*)\s+)*["\x27]?(?:[^\s"\x27]*/)?\Q$name\E(?=["\x27\s)]|$)}m;
      }
      my @run = @body[grep { $script[$_] } 0 .. $#body];
      exit unless join("\n", $shown, @run) =~ /$publish/;
      my @words = shellwords($shown);
      unless (@words) { print $ENV{COMMAND}; exit }
      my $start = $shown =~ /$publish/ ? $-[0] : 0;
      my $moves = join("\n", $shown, @run) =~ /(?:^|[\s;&|(])(?:cd|pushd|popd)\b/;
      my $file = sub {
        my $name = shift;
        return if !-f $name || !$moves && grep {
          ($target[$_] // "") eq $name && !$append[$_] && index($shown, "\x01$_\x01") < $start && $shown !~ /\|\|[^\n;&|]*\x01$_\x01/
        } 0 .. $#body;
        open my $fh, "<", $name or return;
        local $/;
        push @text, <$fh>;
      };
      push @words, "", map { split " ", s/["\x27(),;]/ /gr } @run;
      for my $n (0 .. $#words) {
        my $next = $words[$n + 1] // "";
        if ($words[$n] =~ /^(?:-[a-zA-EG-Z]*?m|-[tb]|--(?:message|title|body)(?:=|$))(.*)/s) { push @text, length $1 ? $1 : $next }
        elsif ($words[$n] =~ /^(?:-[a-zA-Z]*?F=?|--(?:file|body-file)(?:=|$))(.*)/s) { $file->(length $1 ? $1 : $next) }
      }
      print join "\n", @text, @body[grep { $checked[$_] } 0 .. $#body];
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
  s{\[([^\]\n]*)\]\((?:[^()\s]|\([^()\s]*\))*\)(?=[ \t]*\n?[ \t]*\()}{$1}g;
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
