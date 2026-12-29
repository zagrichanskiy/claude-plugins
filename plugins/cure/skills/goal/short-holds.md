# Short holds

`<plugin-root>` below is this file's path without its trailing `/skills/goal/short-holds.md`.

A short hold is a `device:*` or `build:*` resource. A job claims it for one step and releases it at
the end of the step. `claim` and `release` accept no other name: one exits 2 and is not retried.

| Item | Rule |
|---|---|
| Single claimant | One claimant per job: the session that dispatches agents (Light and Full: the orchestrator; Solo: the worker). A dispatched agent never runs `claim` or `release`. |
| When to claim | Before each bench step and each step that runs a command that takes `bitbake.lock` (`bitbake`, `devtool`, `kas`), before dispatching an agent for it. |
| What to claim | Every short hold of the step in one call, all or none: `<plugin-root>/bin/cure-job claim <id> --wait <short-hold.wait-seconds> device:bench build:<absolute path>`. |
| `build:` name | The worker fills it at claim time: the absolute bitbake TOPDIR (the directory that holds `bitbake.lock`) of the build the step runs. The handoff never names a `build:` resource. A relative path is refused. |
| One hold at a time | A run that holds a short hold releases it before it claims anything else. |
| Hold | Keep the holds across the consecutive commands of the step, between two bitbake commands too. |
| When to release | At the end of the step, on success or failure, after the agent returns: `<plugin-root>/bin/cure-job release <id> <resource>`, once per resource. |
| Foreground | Run the claim in the foreground with a Bash timeout of 600000 ms. If the tool times out anyway, run `release` for every resource named in that claim before anything else, then claim again. |
| Wait per call | `--wait` is `<plugin-root>/bin/cure-job config get short-hold.wait-seconds` (default 540, ceiling 540), read once per run. |
| Held by another job | `claim --wait` polls until it holds every resource. On timeout it exits 1 with `error: <resource> is held by <holder id>` on stderr. Call it again. |
| Claim refused | Exit 1 at once, without waiting; act as the table below states. `--wait` outside 0..540 exits 2 (`invalid seconds` or `is outside 0..540`) and is not retried. |
| Wait budget | At most `short-hold.wait-total-minutes` minutes over all calls of a run (`config get`, default 120); a resume after `needs-input:` is a new run. When it is spent, ask as "Asking" states: "short-hold timeout: <resource> held by <holder id>". The answer "wait again" starts a new budget. |
| Foreign edits | Before each build claim, run `git -C <repo> status --porcelain` for each repository that another open job names in `<plugin-root>/bin/cure-job list --json`. Record each dirty one with that job's id (Solo: in the final message). Name a build failure on another job's edits before fix rounds are spent on it, and in the retrospective. Where verify allows, build the job's own recipes instead of the image. A job in a workspace slot skips this check. |
| Scope | A claim counts only while its run is the latest run and `result.md` does not exist. A finish, a `needs-input` exit, a resume or a relaunch drops it. |

`claim` stderr messages (each starts with `error: `):

| Message | Meaning | Action |
|---|---|---|
| `<resource> is held by <holder id>` | Another job holds it | Wait again (see "Held by another job") |
| `job <id> is abandoned; claim needs a launched run` | Refusal | `failed:` |
| `job <id> has no launched run; claim needs a launched run` | Refusal | `failed:` |
| `job <id> has a result for run <n>; claim needs a running run` | Refusal | `failed:` |
| `job <id> is invalid: <problem>` or `claim refused: job <id> is invalid and may hold any resource; ...` | Invalid job: a failure, not a hold | `failed:` |
| `unknown job <id>: ... holds no handoff.md` | Wrong id | `failed:` |
| `job <id> holds <held>; release <held> first` | The run holds a short hold and named another resource | Release, then claim every resource of the step in one call |

`release` exits 0 whenever the job does not hold the resource after the call, so a retry is harmless.
It exits 1 for an unknown or invalid job.
