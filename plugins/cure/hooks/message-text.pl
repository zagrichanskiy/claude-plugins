use strict;
use warnings;
use Text::ParseWords;

my $MARK = qr/\x01(\d+)\x01/;
my $INTERPRETER = qr/(?:ba|da|fi|k|z)?sh|ssh|eval|source|\./;
my $MESSAGE_OPTION = qr/-[a-zA-EG-Z]*?m|-b|--(?:message|title|body)(?![\w-])/;
my $FILE_OPTION = qr/-[a-zA-Z]*?F|--(?:file|body-file)(?![\w-])/;
my $PLAIN = qr/[^\s"'|<>()\$`*?\[{~\/]/;
my $PATH = qr{["']?((?:(?:$PLAIN|[~/]|\$\w+|\$\{\w+\})*["']?/)?$PLAIN+)["']?};
my $INSPECTS = qr/^\s*(?:git(?:\s+-C\s+\S+)?\s+(?:add|status|diff\s+--stat|commit(?=.*\s$MESSAGE_OPTION\s*[^\s"'\$]))|wc|ls|test|\[|chmod)\s[^|<>&()`]*(?:[12]?>\s*\/dev\/null\s*|2>&1\s*)*$/;
my $OPENS = qr/^\s*(?:(?:if|while|until|for|case|select|function)\b|[({]|[\w-]+\s*\(\))/;
my $CLOSES = qr/^\s*(?:[})]|(?:done|esac|fi)\b)/;

sub extract_heredocs {
  my ($rest) = @_;
  my ($shown, @heredocs) = ("");
  $rest =~ tr/\x01\x02//d;
  while ($rest =~ s/\A([^\n]*\n)//) {
    my $line = $1;
    my $comment = $line =~ s/\A((?:[^"'\\]*?[\s;&|()])??)(#.*)\z/$1/s ? $2 : "";
    $line =~ s{(?<!<)<<(-?)[ \t]*(?:'([^'\n]+)'|"([^"\n]+)"|\\?([\w.-]+))}{
      my ($operator, $tabs, $end) = ($&, $1 ? "\t*" : "", $2 // $3 // $4);
      if ($rest =~ s/\A((?:[^\n]*\n)*?)$tabs\Q$end\E(?:\n|(?=\))|\z)//
        || $rest =~ s/\A((?:[^\n]*\n)*?)[ \t]*\Q$end\E[ \t]*(?:\n|(?=\))|\z)//) {
        push @heredocs, { text => $1 };
        "\x01$#heredocs\x01";
      }
      else { $operator }
    }ge;
    $shown .= $line . $comment;
  }
  $shown .= $rest;
  $shown =~ s/\\\n/ /g;
  return ($shown, \@heredocs);
}

sub command_parts {
  my ($used, $heredocs, $publish) = @_;
  1 while $used =~ s{(?<head>(?:$publish)[^;&|<>\n]*?\s$MESSAGE_OPTION(?:=|\s*))(?:'[^'\$`\x01]*'|"(?:[^"\\\$`\x01]|\\.|\$(?=\w))*"|(?<quote>"?)\$\(\s*cat\s*\x01(?<mark>\d+)\x01\s*\)\k<quote>)}{
    $heredocs->[$+{mark}]{message} = 1 if defined $+{mark};
    "$+{head}_";
  }se;
  $used =~ s/(&&|\|)[ \t]*\n/$1 /g;
  my @pieces = split /(;|&&|\|\||\n)/, $used;
  my ($separator, $quote, $opened, $published, @parts) = ("", "");
  while (@pieces) {
    my ($text, $next) = splice @pieces, 0, 2;
    push @parts, {
      text => $text,
      quoted => $quote ne "",
      certain => !$opened && !$published && $separator !~ /&&|\|\|/,
    } if $text !~ $INSPECTS;
    while ($text =~ /(\\*)(["'])/g) {
      next if $quote ne "'" && length($1) % 2;
      $quote = $quote eq $2 ? "" : $quote || $2;
    }
    $opened ||= $text =~ $OPENS;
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
    if (@fed == 1 && !$part->{quoted} && ($plain =~ /^\s*cat\s*>(>?)\s*$PATH\s*()$/
      || $plain =~ /^\s*(?:cat\s*\|\s*)?tee(\s+-a)?\s+$PATH\s*((?:>\s*\/dev\/null\s*)?)$/)) {
      my ($append, $target, $silenced) = ($1, $2, $3);
      $part->{target} = $fed[0]{target} = $target;
      $fed[0]{overwrites} = !$append && $part->{certain};
      $fed[0]{checked} = $target =~ m{^&|^/(?:dev|proc)/|(?:^|/)\.git/|MSG$}
        || $grouped && $plain =~ /\btee\b/ && !$silenced;
    }
    elsif ($plain =~ /^\s*(?:cat\s*\|\s*)?(?:$publish)\s(?:[^|]*\s)?$FILE_OPTION(?:=|\s*)-(?:\s[^|]*)?$/) {
      $_->{message} = 1 for @fed;
    }
    elsif ($plain =~ m{(?:^|[\s(|/"'])(?:$INTERPRETER)(?:["'\s]|$)}) { $_->{script} = 1 for @fed }
    elsif ($grouped) { $_->{script} = $_->{text} =~ /$publish/ for @fed }
  }
}

sub resolve_patterns {
  my ($text, $name) = @_;
  $text =~ s{[^\s;&|()<>`="']*[*?\[\{\$][^\s;&|()<>`="']*}{
    my $word = $&;
    my $glob = $word =~ s/\\|^-\w*F//gr;
    $glob =~ s/\$(?:\{[^{}]*\}|\w+)/\x02/g;
    1 while $glob =~ s/\{[^{}]*(?:,|\.\.)[^{}]*\}/*/;
    $glob =~ s/\[[^\]]+\]/?/g;
    $glob =~ s/^.*\///;
    my $bare = $glob =~ /^\x02*$/;
    $glob =~ tr/*\x02/*/s;
    $glob = join "", map { $_ eq "*" ? ".*" : $_ eq "?" ? "." : quotemeta } split //, $glob;
    !$bare && $name =~ /^$glob$/ ? $name : $word;
  }ge;
  return $text;
}

sub judge_reuse {
  my ($parts, $heredocs, $publish) = @_;
  for my $heredoc (grep { !defined $_->{target} } @$heredocs) {
    $heredoc->{checked} = 1;
    $heredoc->{script} ||= $heredoc->{text} =~ /subprocess|system|popen|exec|spawn/i;
  }
  for my $heredoc (grep { defined $_->{target} } @$heredocs) {
    my ($name) = $heredoc->{target} =~ m{([^/]*)$};
    my @bodies = grep { $_ != $heredoc && !$_->{message} } @$heredocs;
    my $commands = join "\n", (map { $_->{text} } grep { ($_->{target} // "") ne $heredoc->{target} } @$parts),
      map { $_->{text} } grep { $_->{script} } @bodies;
    $heredoc->{checked} ||= index(join("\n", resolve_patterns($commands, $name), map { $_->{text} } @bodies), $name) >= 0;
    $heredoc->{script} = $heredoc->{checked} && $heredoc->{text} =~ /$publish/;
  }
}

sub message_texts {
  my ($command, $shown, $heredocs, $publish) = @_;
  my @scripts = map { $_->{text} } grep { $_->{script} } @$heredocs;
  return if join("\n", $shown, @scripts) !~ /$publish/;
  my @words = shellwords($shown) or return $command;
  my $moves = @scripts || $shown =~ /(?:^|[\s;&|(])(?:cd|pushd|popd|checkout|restore|stash|reset)\b/;
  my @texts;
  push @words, "", map { split " ", s/["'(),;]/ /gr } @scripts;
  for my $n (0 .. $#words) {
    my $next = $words[$n + 1] // "";
    if ($words[$n] =~ /^(?:$MESSAGE_OPTION|-t)=?(.*)/s) {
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
print join "\n", message_texts($command, $shown, $heredocs, $publish);
