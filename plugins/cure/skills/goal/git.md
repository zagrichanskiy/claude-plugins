# Git operations of a job

The session that runs the goal (the orchestrator in Light and Full, the worker in Solo) runs every
git write and pull request. No agent of a job writes to git. `<plugin-root>` is this file's path
without its trailing `/skills/goal/git.md`.

## Rules

- Every command is `git -C <repo> ...`. Stage with explicit paths, never `git add -A` or `git add .`.
- Run each `git push`, `gh pr edit` and `gh api` as its own Bash call, starting with the command.
- Never `git reset --hard` or `--merge`, `git switch --discard-changes`, `-f` or `-C`, `git checkout -f` or `-B`, or
  `git worktree`; the launch set denies them. Never force-push: the launch set denies `--force`, `--force-with-lease` and `--force-if-includes`. A pushed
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
| `rebase` | Never on a branch with a logged round (`update-branch`). `git -C <repo> rebase --onto <onto> <upstream>`, with `--exec '<command>' --reschedule-failed-exec` when the rules give one; when `--exec` fails, stop at the commit; after the author's fix, `git -C <repo> add <paths>`, `git -C <repo> commit --amend --no-edit` and `git -C <repo> rebase --continue`; on a conflict, list the files with `git -C <repo> diff --name-only --diff-filter=U`, without `--abort`; after the author's edit, `git -C <repo> add <paths>` and `git -C <repo> rebase --continue` |
| `restore` | one patch per save: `git -C <repo> diff --binary -- <paths> > .notes/<slug>-<repo>-outside-<n>.patch` with `n` the next unused number (never overwrite), then `git -C <repo> restore -- <paths>`, for the tracked paths outside `Components:` that are not in the dirty-tree baseline; name every patch in the ledger and the finish report |
| `push` | `git -C <repo> push -u origin <branch>` |
| `update-branch` | `git -C <repo> fetch origin <base>`, then `git -C <repo> merge --no-edit origin/<base>`. On a conflict the author agent edits the files; the session runs `git -C <repo> add <paths>` and `git -C <repo> commit --no-edit`. Then run the rebase checks' lint and test command; on a failure the author fixes it in a new commit (the `commit` operation). Then `push`. `<base>` is the PR's base, or the default branch after a predecessor merge (the `pr-edit` retarget comes first). Record `<base tip>` as `git -C <repo> rev-parse origin/<base>` at the merge; it serves a later `update-branch` and the PR-diff stat only, and the base commit of the work item 1 record is never changed |
| `pr` | the PR skill the goal names, or `gh pr create` with the reviewed body file. In Light and Full, skip every tracker step of the PR skill and take the ticket summary from `tracker`; in Solo, run it whole; record the PR URLs and name each skipped step |
| `pr-edit` | `gh api -X PATCH repos/{owner}/{repo}/pulls/<n> -F body=@<file>`, or `-f base=<branch>` to retarget |
