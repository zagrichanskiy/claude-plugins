# Git operations of `cure:split`

Follow the Rules section of `<plugin-root>/skills/goal/git.md`. The session that runs `cure:split`
runs each operation below itself. `implementer` edits files and applies version bumps. Print no diff.
Size of a part: insertions plus deletions of `git diff --shortstat <previous part>...<part>`; the
previous part of part 1 is `<base-ref>`.

Gated, not in the launch set: `git push -u origin <stacked branch>` when the handoff names a branch,
and the `old-tip clone` commands. A denial takes the `needs-input:` exit with `auto-mode denied:`;
the stop and roll-back rules of `skills/split/SKILL.md` apply.

| Operation | Inputs | What you do | Record |
|---|---|---|---|
| `preflight` | repository, `<branch>`, `<org>` | Under `pr` only: list the sibling pull requests with `gh search prs --owner <org> --head <branch> --json repository,number,title,state`. List the delivery requirements (bump, version paths and which lines, companion PRs, CI group tag) from the repository's PR skill or `CLAUDE.md`. | The lists. |
| `scratch <k>` | repository, old tip, plan row k, version paths | Create `split-tmp/<k>` from the old tip (k = 1) or from `split-tmp/<k-1>`. Check out the part's whole files with `git checkout <old-tip> -- <path>`, `git rm` its deleted files. Leave the branch checked out and uncommitted; `implementer` applies the bump. | The branch name. |
| `commit <k>` | as `scratch <k>`, plus `<base-ref>` | Stage the paths of part k and make one commit. Measure the part. After the last part, check its tree against the old tip, each version path on its own. | Changed lines of part k; at the last part, the tree check. |
| `fix <k>` | repository, k, phase (`open` or `amend`), the edited paths | `open`: `git switch split-tmp/<k>`. `amend`: stage the paths, `git commit --amend --no-edit`. | The new tip. |
| `restack <k>` | repository, old tip, first part to restack, the recorded scratch tips, the plan rows (the paths each part takes whole or cuts), version paths | For each later part in order: `git rebase --onto split-tmp/<k-1> <old tip of k-1> split-tmp/<k>`. On a conflict whose path the plan rows show the replayed part takes whole, run `git checkout <old tip> -- <path>`, `git add <path>` and `git rebase --continue`. On any other conflict run `git rebase --abort` and stop. Re-measure and re-check the tree against the old tip, each version path on its own. | New tips, changed lines, tree check or the conflicting paths. |
| `apply` | repository, old tip, `<branch>`, removal mode (amend, new commit, squash), final names and messages, version paths | Make `<branch>` hold the tree of `split-tmp/1` and commit it by the mode. Create each stacked branch from the previous part, apply the commit of its scratch branch with `git cherry-pick` and commit it with the final message. Check each stacked tree against its scratch tree and the last against the old tip. Delete the scratch branches. | Names, tips, changed lines, tree hashes. |
| `publish` | repository, old tip, `<owner/repo>`, `<base>`, branch order, branches that may use `--force-with-lease`, companion PRs allowed, version paths | Push `<branch>`, then each stacked branch. Open the pull requests in order, through the repository's PR skill (Skill tool) when it names one, else `gh pr create --repo <owner/repo> --base <base> --head <name>`. Skip every tracker step of the PR skill and name each skipped step. Open the allowed companion pull requests. Compare the tree of the last part on `origin` with the old tip. | URLs, skipped steps, tree hashes, failures. |
| `rollback` | repository, `<branch>`, old tip, the paths listed before the run, the branches created with their tips | Run section "Roll back" of `<plugin-root>/skills/split/SKILL.md`. | Checked-out branch, tips, what remains. |
| `old-tip clone` | repository, old tip, or the clone path to remove | `git clone --shared <repo> "$(mktemp -d)"`, then `git -C <clone> checkout --detach <old-tip>`; or remove the named clone. | The path, or the removal result. |

A failed command ends the operation. Record the command, its error and the checked-out branch.
