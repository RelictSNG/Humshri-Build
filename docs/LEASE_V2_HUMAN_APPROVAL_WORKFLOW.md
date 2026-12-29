# Lease v2 task-bound human approval workflow

**Status:** architecture contract only; no workflow is connected or enabled.  
**Production state:** existing public agent request remains `execute=false`; all execution stages stay disabled.

## Objective

Replace the current single-job path that selects a task, calls Planner, then acquires a v1 lease with a fail-closed, task-bound approval sequence. Human approval must happen before any model request, and the approval must refer to the exact canonical task snapshot that will be leased.

This design is for the public `RelictSNG/Humshri-Build` repository because GitHub Free supports required-reviewer Environments for public repositories. Do not place Environment protection in the private `Humshri-GPT` repository.

## Required job boundaries

### 1. `preflight` — read-only, no model

- Runs only from trusted `main` code in the canonical public Build repository.
- Checks the exact validated private source SHA and application baseline SHA.
- Reads the canonical task registry and Issue using the read-only private source token.
- Selects exactly one eligible task; validates manifest, dependencies, Issue freshness, baseline, source digests, write allowlist, non-goals, acceptance gates and physical-device policy.
- Builds the canonical Lease v2 task identity and descriptor digest.
- Emits only minimal job outputs needed to correlate the approval: descriptor digest and a non-content task pointer. Never emit Issue body, manifest, source excerpts, path lists, tokens or plan JSON.
- Does not call Cloudflare Workers AI, acquire a lease, write private state or create artifacts.

### 2. `human_approval` — GitHub Environment gate

- Depends on successful preflight and uses the public Environment `humshri-agent-approval`.
- Environment has no secrets; it exists only to enforce required reviewers.
- Preflight summary must show the exact task pointer, descriptor digest, source/baseline pins, scope counts and whether physical-device acceptance is required, without revealing private source content.
- Rejection, timeout or skipped deployment blocks every downstream job.
- An ordinary successful job is not proof of human approval unless required reviewers are actually configured on the Environment.

### 3. `authorize_and_consume` — trusted post-approval job

- Runs only after `human_approval` succeeds and the global, zero-cost, one-shot and stage gates are independently validated.
- Re-fetches the exact task, Issue, registry blob, manifest, source pins, dependencies and baseline. Rebuilds the descriptor and requires its digest to equal the preflight output.
- Constructs a short-lived Planner-stage grant in trusted job memory. Bind grant ID/nonce, descriptor digest, task fingerprint, workflow run ID/attempt, stage and issue/expiry timestamps.
- Calls the private Lease v2 CAS manager. The grant's consumed timestamp and initial lease must be committed in one Contents SHA compare-and-swap.
- Grant JSON, nonce and private metadata must never be written to job outputs, artifacts, summaries or logs.
- On stale task, digest drift, expired grant, existing/legacy lease, CAS conflict or ambiguous unconfirmed write, fail closed. No Planner request starts.

### 4. Model stages — separate downstream jobs

- Planner starts only when `authorize_and_consume` reports a verified active lease.
- Developer, candidate tests, Reviewer and Attestor remain independently gated by lease ownership, stage authorization, scope and evidence.
- Every stage revalidates task identity and lease owner. Renewals and transitions use the v2 CAS manager.
- Automated Reviewer approval is not human approval.
- Physical-device requirements remain separate acceptance gates; emulator results cannot satisfy them.

## Approval authenticity and Environment verification

The Environment job boundary is only meaningful when the Environment's required-reviewer rule is actually configured. The current connector cannot verify Environment protection settings, and the previous API read returned an access error. Therefore:

1. Create `humshri-agent-approval` in the public Build repository.
2. Configure required reviewers explicitly; do not add secrets to the Environment.
3. Verify the reviewer list and deployment protection in GitHub Settings → Environments before enabling any downstream authorization job.
4. Record the observed configuration and date in a checkpoint.
5. Keep the new workflow hard-disabled until this external verification is complete.

Do not substitute a workflow input, repository variable, JSON `approved=true`, or model Reviewer result for a GitHub Environment approval. A repository variable that says the Environment was verified is an operator-controlled rollout switch, not cryptographic proof of approval.

## Fail-closed rollout gates

The workflow must have separate disabled-by-default switches for:
- workflow pilot/preflight;
- Environment approval pilot;
- grant issuance and v2 lease consumption;
- Planner/model invocation;
- Developer/model invocation;
- candidate build/test;
- Reviewer/model invocation;
- publication.

A lower-stage switch cannot override a disabled higher-level gate. Existing `HUMSHRI_AGENT_PIPELINE_ENABLED` and the checked-in request's `execute=false` remain unchanged until the entire sequence is validated. No stage is enabled merely because its predecessor passed.

## Required tests before any activation

- No eligible task: preflight exits without model request or lease write.
- Exact task selection and descriptor digest are stable and sanitized.
- Issue, registry, manifest, source, baseline or dependency drift between preflight and approval blocks authorization.
- Wrong task pointer, run ID/attempt, stage, descriptor digest, nonce or expiry blocks grant consumption.
- Environment rejection/skipped/timeout blocks authorization.
- Required reviewer configuration absent or unverifiable keeps authorization disabled.
- Duplicate dispatches race through the private CAS store; only one exact grant is consumed.
- Ambiguous write response is reconciled by exact readback; no blind retry.
- Legacy v1 records remain conflicts; no implicit migration.
- No grant, private body, source path list or token appears in public logs, outputs, artifacts or summaries.
- Zero-cost gates are checked before any model call; no paid service fallback exists.
- End-to-end workflow remains in dry-run/no-model mode until all preceding checks pass.

## Current blockers

- Draft private PR #298 supplies the identity/record contract; draft PR #299 supplies the CAS store, grant consumption and lease lifecycle. Neither is merged.
- Required reviewers for the public Environment have not yet been independently verified.
- Private `agent-state` branch protection and the actual write-token scope remain unverified.
- No live multi-run GitHub CAS race has been executed.

Until these blockers are cleared, this document authorizes no agent, model, Project mutation, Android build or publication.
