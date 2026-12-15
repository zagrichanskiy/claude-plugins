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

- The check runs in CI on every pull request. Scope: the check job. Source: TASK-1
- The check runs on a developer machine. Scope: the check job. Source: user message "I want to run it locally too"
- The cluster is deleted after the run.

## Proposals

- Add a helper script that creates the cluster with its own locking, host checks, binary downloads, retries and failure detection. Reason: the cluster tool has been unreliable on shared runners.
- Add a configuration file for the staging environment that repeats the production environment file. Reason: each environment stays readable alone.

## Reference

- Pattern: the Flux kustomize-helm example's end-to-end workflow, https://github.com/fluxcd/flux2-kustomize-helm-example
- Unchanged: the workflow shape: create a kind cluster with the published action, install the controller, apply, wait for reconciliation.
- Differs: a script in the repository creates the cluster locally and in CI in place of the published actions. Reason: the same command must run on a developer machine.

## Settled

- Estimate: ~120 changed lines
- Branch: feature/apply-check
