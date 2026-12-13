---
repos:
  - /work/service-config
device: none
ticket: TASK-1
outcome: A check that the deployment configuration applies cleanly on a throwaway local cluster, locally and in CI
---
# Outcome

The deployment configuration is applied to a throwaway local cluster by one command, locally and in CI.

## Decisions

- The check runs in CI on every pull request. Source: TASK-1
- The check runs on a developer machine. Source: user message "I want to run it locally too"
- The cluster is deleted after the run.

## Proposals

- Add a helper script that creates the cluster with its own locking, host checks, binary downloads, retries and failure detection. Reason: the cluster tool has been unreliable on shared runners.
- Add a configuration file for the staging environment that repeats the production environment file. Reason: each environment stays readable alone.

## Reference

- Pattern: the cluster tool's documented CI action, https://example.org/cluster-tool/ci-action
- Unchanged: the cluster creation step and its configuration schema.
- Differs: the apply step runs the repository's own manifests. Reason: the action only creates the cluster.

## Settled

- Estimate: ~120 changed lines
- Branch: feature/apply-check
