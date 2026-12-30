use strict;
use warnings;
use Text::ParseWords;

my $MARK = qr/\x01(\d+)\x01/;
my $COMMENT_START = qr/(?<![^\s;&|()])#/;
my $QUOTED = qr/'[^']*'|\$'(?:[^'\\]++|\\.)*+'|"(?:[^"\\]++|\\.)*+"/s;
my $ESCAPED = qr/\\.#*/;
my $EXPRESSION = qr/\(\((?:(?!\(\(|\)\))[^"'])*+\)\)|(?<!\()\(\([^()"']*\)[^()"']*\)|\[[^\[\]"'\n]*+\]|\$\{[^{}"'\n]*+\}/;
my $UPSTREAM = qr/\A(?:(?:$QUOTED|$ESCAPED|[^\x01"'\\|\$]++|\$)*+(?<!>)\|)+/;
my $INTERPRETER = qr/(?:a|ba|c|da|fi|k|tc|z|s)?sh|su|sudo\s(?:[^|]*\s)?-(?:i|s|-login|-shell)|eval|source|\./;
my $MESSAGE_OPTION = qr/-[a-zA-EG-Z]*?m|-b|--(?:message|title|body)(?![\w-])/;
my $FILE_OPTION = qr/-[a-zA-Z]*?F|--(?:file|body-file)(?![\w-])/;
my $PLAIN = qr/(?<!\\)\\ |[^\s"'|<>()\$`*?\[{]|\$\w+|\$\{\w+\}/;
my $PATH = qr{(?![^<>|]*\$[^/<>|]*(?:[<>|]|$))((?:$PLAIN|"(?:$PLAIN| )*"|'(?:$PLAIN| )*')++)};
my $STORES = qr{\A(?:[^|]*\|(?=[^|]*\b(?:cat|tee|dd|install|cp)\s))*[^|]*(?:(?<!\s2)(?<!>)>>?+(?!&[\d-]|\s*/dev/null)|\btee\s|\bof=|/dev/stdin|\|&?\s*\z)};
my $INSPECTS = qr/^\s*(?:git(?:\s+-C\s+\S+)?\s+(?:add|status|diff\s+--stat|commit(?=.*\s$MESSAGE_OPTION\s*[^\s"'\$]))|wc|ls|test|\[|chmod)\s[^|<>&()`]*(?:[12]?>\s*\/dev\/null\s*|2>&1\s*)*$/;
my $OPENS = qr/(?:\A|[|&])\s*(?:(?:!|time|-p|--|coproc(?:\s+\w+)?)\s+)*(?:(?:if|while|until|for|case|select|function)\b|[({]|[\w-]+\s*\(\))/;
my $CLOSES = qr/^\s*(?:[})]|(?:done|esac|fi)\b)/;

sub join_lines {
  my ($text) = @_;
  return $text =~ /\A\$?'/ ? $text =~ s/\\\n/ /gr : $text =~ s/(?|(\\[^\n])|()\\\n)/$1/gr;
}

sub extract_heredocs {
  my ($rest) = @_;
  my ($shown, $open, @heredocs) = ("", "");
  $rest =~ tr/\x01\x02//d;
  while ($rest =~ s/\A([^\n]*\n)//) {
    my $line = $1;
    my $comment = $open eq "" && $line =~ s/\A([^"'\\]*?)($COMMENT_START.*)\z/$1/s ? $2 : "";
    (my $mask = "$open$line") =~ s/$QUOTED|$ESCAPED|$EXPRESSION|$COMMENT_START.*/"\x02" x length $&/ge;
    my $string = $mask =~ s/\A(?:\Q$open\E(?<!\())?+[^"']*?\K(?:\(\(.*|"(?:[^`\$]++|\$(?!\()|\$\([^()]*\)|`[^`]*`)*|'.*)/"\x02" x length $&/ser;
    $open = $mask =~ /\$?["']|\(\(|[^\s;&|()]\\\K\n/ ? $& =~ s/\(\(/(((/r : "";
    $line =~ s{(?<!<)<<(-?)[ \t]*(?:'([^'\n]+)'|"([^"\n]+)"|\\?([\w.-]+))}{
      my ($operator, $tabs, $end, $bare) = ($&, $1 ? "\t*" : "", $2 // $3 // $4, defined $4);
      my $hidden = substr($string, $-[0] - length $line, 1) eq "\x02";
      if ($rest =~ s/\A((?:[^\n]*\n)*?)$tabs\Q$end\E(?:\n|(?=\))|\z)//
        || $rest =~ s/\A((?:[^\n]*\n)*?)[ \t]*\Q$end\E[ \t]*(?:\n|(?=\))|\z)//) {
        my $text = $1;
        my $expands = $bare && $operator !~ /\\/ && $text =~ /(?<!\\)(?:\\\\)*(?:\$\(|`)/;
        push @heredocs, { text => $text, expands => $expands, script => $hidden, checked => $hidden };
        $hidden ? $operator : "\x01$#heredocs\x01";
      }
      else { $operator }
    }ge;
    $shown .= $line . $comment;
  }
  $shown .= $rest;
  $shown =~ s{(?|($QUOTED|$ESCAPED)|(?:(?<=[^\s;&|()])|(?<=[^\\]\\.))(?:\\\n)+(#+)|()\\\n|($COMMENT_START(?:[^\n]*[^\\&|\s])?)[\\&|\t ]*)}{join_lines($1)}ge;
  return ($shown, \@heredocs);
}

sub command_parts {
  my ($used, $heredocs, $publish) = @_;
  1 while $used =~ s{(?<head>(?:$publish)[^;&|<>\n]*?\s$MESSAGE_OPTION(?:=|\s*))(?:'[^'\$`\x01]*'|"(?:[^"\\\$`\x01]|\\.|\$(?=\w))*"|(?<quote>"?)\$\(\s*cat\s*\x01(?<mark>\d+)\x01\s*\)\k<quote>)}{
    $heredocs->[$+{mark}]{message} = 1 if defined $+{mark};
    "$+{head}_";
  }se;
  $used =~ s/(&&|\|\|)((?:[ \t]*(?:$COMMENT_START[^\n]*)?\n)+)/$2$1 /g;
  $used =~ s/\|[ \t]*\n/| /g;
  my @pieces = split /((?!(?<=[^\\]\\);#);|&&|\|\||\n)/, $used;
  my ($separator, $quote, $commented, $opened, $published, @parts) = ("", "");
  while (@pieces) {
    my ($text, $next) = splice @pieces, 0, 2;
    push @parts, {
      text => $text,
      runs => 1,
      quoted => $quote ne "",
      certain => !$opened && !$published && $separator !~ /&&|\|\|/,
    } if $text !~ $INSPECTS;
    $commented &&= $separator ne "\n";
    $opened ||= "$quote$text" =~ s/$QUOTED|$ESCAPED|$COMMENT_START.*|["'].*/_/gsr =~ $OPENS;
    while (!$commented && $text =~ /\\[^']#*|(?<escape>\\?)(?<opening>\$?(?<quote>["']))|(?<comment>$COMMENT_START)/g) {
      $commented = $+{comment} && $quote eq "";
      next if !$+{quote} || $+{escape} && $quote ne "'";
      $quote = $quote =~ /$+{quote}$/ ? "" : $quote || $+{opening};
    }
    $published ||= $text =~ /$publish/;
    $separator = $next // "";
  }
  return \@parts;
}

sub assign_targets {
  my ($parts, $heredocs, $publish) = @_;
  my ($last_close) = grep { $parts->[$_]{text} =~ $CLOSES } reverse 0 .. $#$parts;
  for my $n (0 .. $#$parts) {
    my $part = $parts->[$n];
    my @fed = map { $heredocs->[$_] } $part->{text} =~ /$MARK/g or next;
    my $grouped = ($last_close // -1) > $n;
    (my $plain = $part->{text}) =~ s/$MARK/ /g;
    (my $writer = $part->{text}) =~ s/$UPSTREAM|(?:$QUOTED|$ESCAPED)(*SKIP)(*FAIL)|$MARK|$COMMENT_START.*/ /g;
    if (@fed == 1 && !$part->{quoted} && ($writer =~ /^\s*cat\s*>(>?)\s*$PATH\s*()$/
      || $writer =~ /^\s*(?:cat\s*\|\s*)?tee(\s+-a)?\s+$PATH\s*((?:>\s*\/dev\/null\s*)?)$/)) {
      my ($append, $path, $silenced) = ($1, $2, $3);
      my $target = $path =~ tr/"'\\//dr;
      $part->{target} = $fed[0]{target} = $target;
      $fed[0]{overwrites} = !$append && $part->{certain} && !(grep { /\\/ } $path =~ /$QUOTED|\\\\/g)
        && !grep { mentions($_, $target) && $_->{text} !~ /$publish/ } @$parts[$n + 1 .. $#$parts];
      $fed[0]{checked} = $target =~ m{^&|^/(?:dev|proc)/|(?:^|/)\.git/|MSG$}
        || $grouped && $plain =~ /\btee\b/ && !$silenced;
    }
    elsif ($plain =~ /^\s*(?:cat\s*\|\s*)?(?:$publish)\s(?:[^|]*\s)?$FILE_OPTION(?:=|\s*)-(?:\s[^|]*)?$/) {
      $_->{message} = 1 for @fed;
    }
    elsif ($plain =~ m{(?:^|[\s(|/"'])(?:$INTERPRETER)(?:["'\s]|$)}) { $_->{script} = 1 for @fed }
    elsif ($grouped || $part->{quoted} || $writer =~ $CLOSES || $writer =~ $STORES) { $_->{script} = $_->{text} =~ /$publish/ for @fed }
  }
}

sub patterns {
  my ($text) = @_;
  my @patterns;
  for my $glob (grep { /[*?\[\{\$]/ } split /[\s;&|()<>`="']+/, $text =~ s/\\\n//gr) {
    $glob =~ s/\\|^-\w*F//g;
    $glob =~ s/\$(?:\{[^{}]*\}|\w+)/\x02/g;
    1 while $glob =~ s/\{(?=[^{}]*\})[^{}]*(?:,|\.\.)[^{}]*\}/*/g;
    1 while $glob =~ s/\[[^\[\]]+\]/?/g;
    $glob =~ s/^.*\///;
    next if $glob =~ /^\x02*$/;
    $glob =~ tr/*\x02/*/s;
    $glob = join "", map { $_ eq "*" ? ".*" : $_ eq "?" ? "." : quotemeta } split //, $glob;
    push @patterns, qr/(?:^|\s)$glob(?:\s|$)/;
  }
  return \@patterns;
}

sub mentions {
  my ($source, $path) = @_;
  my ($name) = $path =~ m{([^/]*)$};
  return 1 if index($source->{plain} //= $source->{text} =~ s/\\\n//gr =~ tr/"'\\//dr, $name) >= 0;
  return $source->{runs} && grep { $name =~ $_ } @{ $source->{patterns} ||= patterns($source->{text}) };
}

sub judge_reuse {
  my ($parts, $heredocs, $publish) = @_;
  for my $heredoc (@$heredocs) {
    $heredoc->{checked} ||= !defined $heredoc->{target};
    $heredoc->{script} ||= !defined $heredoc->{target} && $heredoc->{text} =~ /subprocess|system|popen|exec|spawn/i;
    $heredoc->{runs} = $heredoc->{script} || $heredoc->{expands} || defined $heredoc->{target} && $heredoc->{checked};
  }
  my @sources = (@$parts, grep { !$_->{message} || $_->{expands} } @$heredocs);
  my $found = 1;
  while ($found) {
    $found = 0;
    for my $heredoc (grep { !$_->{checked} } @$heredocs) {
      next if !grep { ($_->{target} // "") ne $heredoc->{target} && mentions($_, $heredoc->{target}) } @sources;
      $heredoc->{checked} = $heredoc->{runs} = $found = 1;
    }
  }
  $_->{script} ||= $_->{checked} && $_->{text} =~ /$publish/ for grep { defined $_->{target} } @$heredocs;
}

sub message_texts {
  my ($command, $shown, $heredocs, $publish) = @_;
  my @scripts = map { $_->{text} } grep { $_->{script} } @$heredocs;
  return if join("\n", $shown, @scripts) !~ /$publish/;
  my @words = shellwords($shown);
  my $moves = @scripts || $shown =~ /(?:^|[\s;&|(])(?:cd|pushd|popd|checkout|restore|stash|reset)\b/;
  my ($whole, @texts) = @words ? 0 : (1, $command);
  push @scripts, $shown if $whole;
  push @words, "", map { split " ", s/["'(),;]/ /gr } @scripts;
  push @words, "", map { shellwords($_) } map { /$COMMENT_START.*|(?:$QUOTED|$ESCAPED|[^\s"'\\();&|<>`])++/g } map { ($_, split /\n/) } map { ($_, s/(?<=["']),|,(?=["'])/ /gr) } map { s/\\\n//gr } @scripts;
  for my $n (0 .. $#words) {
    my $next = $words[$n + 1] // "";
    if (!$whole && $words[$n] =~ /^(?:$MESSAGE_OPTION|-t)=?(.*)/s) {
      my $value = length $1 ? $1 : $next;
      $value =~ s{$MARK}{ $heredocs->[$1]{checked} = 0; $heredocs->[$1]{text} }ge;
      push @texts, $value;
    }
    elsif ($words[$n] =~ /^$FILE_OPTION=?(.*)/s) {
      my $name = length $1 ? $1 : $next;
      next if !-f $name || !$moves && grep { $_->{overwrites} && $_->{target} eq $name } @$heredocs;
      open my $file, "<", $name or next;
      local $/;
      push @texts, <$file>;
    }
  }
  return @texts, map { $_->{text} } grep { $_->{checked} } @$heredocs;
}

my $publish = $ENV{PUBLISH};
my $command = do { local $/; <STDIN> };
my ($shown, $heredocs) = extract_heredocs($command);
my $parts = command_parts($shown, $heredocs, $publish);
assign_targets($parts, $heredocs, $publish);
judge_reuse($parts, $heredocs, $publish);
print join "\n", map { s/\A(?=\s*(?:[(`]|https?:))/.\n/r } message_texts($command, $shown, $heredocs, $publish);
