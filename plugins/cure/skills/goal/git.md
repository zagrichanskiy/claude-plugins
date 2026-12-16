# Git operations of a job

The session that runs the goal (the orchestrator in Light and Full, the worker in Solo) runs every
git write and pull request. No agent of a job writes to git. `<plugin-root>` is this file's path
without its trailing `/skills/goal/git.md`.

## Rules

- Every command is `git -C <repo> ...`. Stage with explicit paths, never `git add -A` or `git add .`.
- Run each `git push`, `gh pr edit` and `gh api` as its own Bash call, starting with the command.
- Never `git reset --hard` or `--merge`, `git switch --discard-changes`, `-f` or `-C`, `git checkout -f` or `-B`, or
  `git worktree`; the launch set denies them. Never force-push. A pushed
  branch of a job gets new commits only.
- Record the tip of every branch you create.
- Keep output short: no diff; a `rebase --exec` log goes under `.notes/` and the ledger gets the pass
  or the failing commit.
- Run the PR skill a work item names with the `Skill` tool. In Light and Full skip its tracker steps:
  `tracker` runs them. In Solo run the skill whole.
- Gated, not in the launch set: `git switch --detach` in a finished job's worktree. When the
  classifier denies a command, take the `needs-input:` exit with `auto-mode denied:` as `rules.md`
  "All tiers" states.

## Operations

| Operation | Command |
|---|---|
| `branch` | `git -C <repo> switch --create <branch> --no-track <base>`, or `git -C <repo> switch <branch>` when it exists locally, or `git -C <repo> switch --create <branch> --track origin/<branch>` when it exists only on origin. When `switch` refuses a branch checked out in a worktree that is under `cure-job config get worktree.root` and is a finished job's worktree (`cure-job list --json`), `git -C <that worktree> switch --detach` and switch again. For any other worktree, act on nothing and treat the refusal as `rules.md` "All tiers" states |
| `track` | `git -C <repo> branch --track <base> origin/<base>` |
| `commit` | `git -C <repo> add <paths>` and, for each deleted path, `git -C <repo> rm --cached -- <path>` (skip a path `git status` shows already staged), then `git -C <repo> commit -F <message file>` |
| `amend` | `git -C <repo> add <paths>` and the deleted-path staging of `commit`, then `git -C <repo> commit --amend -F <message file>`, or `--no-edit` without a message file |
| `rebase` | `git -C <repo> rebase --onto <onto> <upstream>`, with `--exec '<command>' --reschedule-failed-exec` when the rules give one; when `--exec` fails, stop at the commit; after the author's fix, `git -C <repo> add <paths>`, `git -C <repo> commit --amend --no-edit` and `git -C <repo> rebase --continue`; on a conflict, list the files with `git -C <repo> diff --name-only --diff-filter=U`, without `--abort`; after the author's edit, `git -C <repo> add <paths>` and `git -C <repo> rebase --continue` |
| `push` | `git -C <repo> push -u origin <branch>` |
| `restore` | `git -C <repo> restore --source=HEAD --staged --worktree -- <paths>` (uncommitted work only; a committed path is never restored) |
| `update-branch` | Ordered. (1) `push` (a fast-forward; it starts no Refetch). (2) Poll `gh pr view <n> --json headRefOid` until it equals the pushed tip, bounded wait (a lagging head would give a spurious 422); on expiry the failure exit naming the pending update. Then `gh api -X PUT repos/{owner}/{repo}/pulls/<n>/update-branch -f expected_head_sha=$(git -C <repo> rev-parse origin/<branch>)`, after checking it equals `git -C <repo> rev-parse <branch>` (202 Accepted, asynchronous; 422 on a mismatch, a conflict or nothing to merge: the finish report names the files, no merge, no retry). (3) Poll `gh pr view <n> --json headRefOid` until it differs from the pushed tip, bounded wait; on expiry `git -C <repo> fetch origin <branch>`: a remote tip that is a merge whose first parent is the pushed tip is taken as in (4), otherwise the failure exit naming the pending update. (4) `git -C <repo> fetch origin <branch> <base>`, then `git -C <repo> reset --keep origin/<branch>` (a fast-forward). (5) Run the rebase checks' lint and test command on the new tip; when they fail, the author fixes it in a new commit (the `commit` operation). (6) After checking `git -C <repo> rev-parse HEAD^1` equals the pushed tip, record `<base tip>` as `git -C <repo> rev-parse HEAD^2` (the base tip GitHub merged; a merge-base against a stale `origin/<base>` could return an older commit). `<base tip>` serves a later `update-branch` and the PR-diff stat only; the base commit of `rules.md` item 1 is never changed. |
| `pr` | the PR skill the goal names, or `gh pr create` with the reviewed body file. In Light and Full, skip every tracker step of the PR skill and take the ticket summary from `tracker`; in Solo, run it whole; record the PR URLs and name each skipped step |
| `pr-edit` | `gh api -X PATCH repos/{owner}/{repo}/pulls/<n> -F body=@<file>`, or `-f base=<branch>` to retarget |
