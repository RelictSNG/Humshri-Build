# Lease v2 task-bound approval preflight

**Status:** historical disabled-by-default read-only preflight reference; see [current operations index](OPERATIONS_INDEX.md).
**Workflow:** `.github/workflows/lease-v2-approval-preflight.yml`  
**Private source pin:** `RelictSNG/Humshri-GPT@fe36f94e59f3759fa723d94fd763e91fef396762`

## What it does

A manual dispatch on the trusted Build `main` branch first checks the repository variable `HUMSHRI_APPROVAL_PREFLIGHT_ENABLED`. Unless the value is exactly `true`, the workflow exits before checking out the private source repository or making any API request.

When explicitly enabled, it:
1. Checks out the exact pinned private source commit with `persist-credentials: false`.
2. Resolves the canonical application baseline and task registry at an exact commit SHA.
3. Selects the first task from the canonical deterministic eligibility order.
4. Revalidates the selected task against the same registry blob and baseline.
5. Reads the exact source Issue and verifies its open state, labels, explicit autonomous-processing opt-in and update timestamp.
6. Verifies every manifest source-file blob against the pinned application baseline.
7. Constructs the schema-v2 task identity and sanitized approval descriptor.
8. Publishes only the task pointer, descriptor digest, source/baseline pins, scope counts and physical-device requirement.

If the queue is empty, the workflow reports `no_task` without fetching an Issue or source files.

## Data boundary

The descriptor digest binds the complete private task identity, including manifest digest, source blob digest set, candidate write-path digest set, non-goals, acceptance gates, task metadata, Issue freshness, baseline and source pins. The public workflow does not emit the manifest, Issue body, source path list, write path list, non-goals or acceptance-gate text.

The task pointer and descriptor digest are intended to correlate a future Environment approval with a task. They are not an authorization token.

## What it does not do

- Does not use GitHub Project state or infer human intent from Lifecycle.
- Does not acquire or renew a lease.
- Does not issue or consume a grant.
- Does not call Cloudflare Workers AI or any other model.
- Does not invoke Developer, Reviewer, Attestor or Publisher.
- Does not write source Issues, the private `agent-state` branch or Project cards.
- Does not run Android builds or claim physical-device acceptance.
- Does not authorize execution.

## Required configuration and controls

- Repository variable `HUMSHRI_APPROVAL_PREFLIGHT_ENABLED` is absent/false by default. Keep it that way until a deliberate read-only pilot is wanted.
- The existing `HUMSHRI_SOURCE_READ_TOKEN` secret must have only the private-source read access needed for the pinned checkout and GitHub API reads. Never place write credentials in this job.
- The workflow is restricted to `RelictSNG/Humshri-Build` on `refs/heads/main`.
- All checkout credentials are configured with `persist-credentials: false`.
- This historical preflight does not read or override the separate production request. Read the actual request and runtime gates for current state.
- A future human-approval workflow must re-fetch and reconstruct the exact descriptor after approval, compare the digest, then construct and atomically consume a one-shot grant through Lease v2. This preflight alone must never trigger that stage.

## Validation

The private source commit above passed the trusted offline Build control-plane validation:
- 744 Python tests passed.
- `PROJECT_STATE_VALID=1 schema=2`.
- Exact private source and application baseline pins verified.
- Network disabled and no secrets mounted in the test container.
- Private checkout credentials not persisted.
