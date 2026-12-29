# Existing Agent Pipeline Authorization — Evidence Audit

**Date:** 2026-12-29  
**Scope:** public Build workflow and request-side authorization primitives  
**Outcome:** existing lease and stage sequencing can be reused, but the current public request gate is not an authenticated human grant.

## Verified in the public Build repository

### 1. Workflow entry and global serialization

File: `.github/workflows/public-agent-pipeline.yml`

- Triggers: `workflow_dispatch` and a push to main changing `tools/ci/public-agent-pipeline-request.json`.
- The workflow is restricted to `RelictSNG/Humshri-Build` on `refs/heads/main`.
- A workflow-wide concurrency group `humshri-agent-global` is configured with `cancel-in-progress: false`.
- The agent job requires the validated request output plus repository variables `HUMSHRI_ZERO_COST_CONFIRMED=true`, `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true`, and `HUMSHRI_AGENT_PIPELINE_ENABLED=true`.
- The request currently checked into main has `execute=false`.

These controls are useful fail-closed gates, but the concurrency group serializes this workflow only; it is not proof of a durable cross-run task lease.

### 2. Public request validator

File: `tools/ci/agent_request.py`

The validator checks an exact five-key request schema, explicit boolean `execute`, fixed source ref `main`, fixed application baseline ref and SHA, and valid commit SHA formats. It returns the request's `execute` value.

It does not authenticate a human approval, bind an Issue/task/manifest/write scope, expire a grant, or prove one-shot consumption. The source and baseline pins are valuable integrity constraints but are not an execution authorization by themselves.

### 3. Existing private lease call

The public workflow calls the private-source module:

- `tools.agent_runtime.run_issue_lease` after a successful Planner result;
- `tools.agent_runtime.run_issue_lease_renew` before independent review.

The workflow checks the sanitized `lease_acquired=true` / `lease_renewed=true` outputs before allowing downstream stages. It withholds Developer execution when the lease is not acquired.

The private implementation of these modules was not independently inspected in this audit. Therefore atomic uniqueness, expiry semantics, stale-lease recovery, idempotency, task binding, and one-shot consumption remain **unverified**. Do not infer these properties from the module names or workflow step labels.

### 4. Existing review is not human approval

The workflow invokes `tools.agent_runtime.run_reviewer_agent` using an independent Cloudflare Workers AI model after tests and lease renewal. The workflow gates attestation/publication on `review_approved=true`.

This is an independent automated review stage, not an authenticated human approval. No GitHub Environment or required-reviewer protection was found in the public workflow. Do not reuse the Reviewer result as the human authorization grant.

## Integration decision

Reuse the existing private lease and renewal interfaces only after inspecting their private implementation and proving:

1. atomic task-scoped acquisition under concurrent runs;
2. lease owner binding to repository, task/Issue, manifest digest, source SHA and baseline SHA;
3. bounded expiry, renewal and safe stale-lease recovery;
4. idempotent retry behavior and exactly-once grant consumption;
5. refusal on stale, closed, superseded or mismatched task proof;
6. safe release/terminal-state handling after every failure path.

Before any agent run, add an authenticated human approval boundary on the trusted Build host. Prefer a protected GitHub Environment with required reviewers, provided the account's existing settings support it. The workflow must only construct a short-lived grant after that gate has been passed. The protected environment result must be bound to the exact task and stage; a request-file boolean or user-editable workflow input is not equivalent.

Then adapt the already existing durable lease operation to consume that exact grant atomically. Do not add a second parallel lease system unless inspection proves the current one cannot meet the requirements.

## Current safety state

- Public request file: `execute=false`.
- No new execution trigger or grant issuer was added by this audit.
- No Project field writes, lease acquisition, agent invocation, inference or Android build.
- The standalone evaluator in `tools/execution_authorization.py` remains an offline contract and never sets `execution_authorized=true`.
- Production execution remains disabled.
