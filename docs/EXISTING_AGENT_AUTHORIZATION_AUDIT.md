# Existing Agent Pipeline Authorization — Evidence Audit

**Date:** 2026-12-29 (historical observation; not live authority)
**Current operations:** [index](OPERATIONS_INDEX.md).
**Scope:** public Build workflow, private lease implementation and authorization boundary  
**Outcome:** the existing lease is a useful per-Issue mutual-exclusion primitive, but it is not an authenticated execution grant. Its task fingerprint is narrower than the canonical task identity, and same-fingerprint failure recovery is intentionally restrictive.

## 1. Public workflow and request gate

File: `.github/workflows/public-agent-pipeline.yml`

- Triggers: `workflow_dispatch` and a push to main changing `tools/ci/public-agent-pipeline-request.json`.
- Restricted to `RelictSNG/Humshri-Build` on `refs/heads/main`.
- Workflow-wide concurrency group `humshri-agent-global`, `cancel-in-progress: false`.
- Agent job requires validated request output plus repository variables `HUMSHRI_ZERO_COST_CONFIRMED=true`, `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true`, and `HUMSHRI_AGENT_PIPELINE_ENABLED=true`.
- At the audit date the checked-in request had `execute=false`.
- Workflow checks `lease_acquired=true` before Developer and `lease_renewed=true` before Reviewer.

The concurrency group serializes this workflow, not all possible workflows or external writers. It is not a substitute for the durable lease.

File: `tools/ci/agent_request.py`

The request validator checks an exact five-key schema, explicit boolean `execute`, fixed source ref `main`, fixed application baseline ref/SHA and SHA formats. It does not authenticate a human approval, bind a task/Issue/manifest/write scope, expire a grant or prove one-shot consumption. The request boolean is an execution switch, not a human authorization credential.

## 2. Private lease implementation inspected

Private source files on `main`:
- `tools/agent_runtime/agent_lease.py`
- `tools/agent_runtime/run_issue_lease.py`
- `tools/agent_runtime/run_issue_lease_renew.py`
- `tests/agent_runtime/test_agent_lease.py`
- `tests/agent_runtime/test_run_issue_lease.py`
- `tests/agent_runtime/test_run_issue_lease_renew.py`

### 2.1 Atomicity and ownership

The store is fixed to `RelictSNG/Humshri-GPT`, branch `agent-state`, and one path per Issue: `.humshri/leases/issue-N.json`.

- Reads validate exact API URL, path, encoding, blob SHA and strict JSON.
- Writes use the GitHub Contents API. Existing records are updated with the previously read blob SHA; initial creation omits the SHA and relies on create-only semantics.
- HTTP 409/422 and a lost compare-and-swap return a conflict. The manager fails closed rather than retrying blindly.
- Lease ownership includes GitHub workflow run ID, run attempt and task fingerprint.
- Same run/attempt acquisition is idempotent while its lease remains active. A different run cannot take an active lease for the same fingerprint.
- Renewal and phase transitions re-read the record and compare-and-swap its blob SHA. Stale owners and concurrent updates are rejected.

**Assessment:** the implementation provides optimistic atomic mutual exclusion at the GitHub Contents blob level, assuming GitHub's documented SHA update/create semantics. It is not a general distributed lock and no live concurrent race was run in this audit. Unit tests cover simulated lost-CAS behavior, not an actual multi-run GitHub race.

### 2.2 What the task fingerprint actually binds

`task_fingerprint()` hashes only:
- fixed repository identity;
- Issue number;
- Issue `updated_at`;
- baseline ref;
- baseline commit SHA.

It does **not** persist or hash the canonical task ID, task-registry blob SHA, task-manifest SHA-256, source-file blob digests, candidate write allowlist or acceptance gates.

The acquisition entrypoint compensates at acquisition time: it validates the plan's task context and manifest digest, re-runs `verify_ready_task` against the pinned registry/baseline, compares the canonical manifest, and re-fetches the Issue title/update timestamp. Renewal re-runs canonical ready-task verification and checks manifest equality and Issue freshness.

This means the caller validates more task context than the durable lease record itself binds. A lease record alone cannot prove which exact manifest, registry blob or write scope was authorized. This is a material gap for a future grant contract, even though the current call sites perform fresh validation before acquisition/renewal.

### 2.3 Expiry, recovery and terminal states

- Lease durations are bounded to 60–2700 seconds; the public acquisition uses 900 seconds and renewal extends to 2700 seconds.
- Renewal requires the same run ID, run attempt and fingerprint, and an unexpired nonterminal lease.
- The state machine requires evidence digests for PATCH_PROPOSED, TESTED and REVIEWED; publication records an exact PR number/URL.
- PR_OPEN can transition to MERGED or FAILED only with the recorded PR identity for merge.
- PR_OPEN, MERGED and FAILED clear the expiry.
- An expired lease with an unchanged fingerprint cannot be acquired by a different workflow run. A higher manual attempt of the same run ID can reset it; a different run requires an Issue update or baseline change.
- A FAILED record with the same fingerprint also blocks a different run. There is no delete/release operation in this lease manager.

**Assessment:** this is fail-closed but can strand an unchanged task after a crashed/failed run. Recovery is deliberately not automatic. Do not silently relax this rule; a future recovery protocol needs authenticated operator intent, stale-owner proof and a tested fencing mechanism.

### 2.4 State not proven

This code inspection does not establish:
- branch protection or write-access restrictions on `agent-state` (the private branch-protection API returned 403 `Resource not accessible by integration`);
- a live concurrent workflow race against GitHub;
- exactly-once consumption of a human grant (no grant ID/nonce/consumed marker exists);
- actual protected Environment reviewer configuration (no Environment approval is declared in the inspected workflow YAML, and the Environments endpoint is not exposed to this connector);
- durable lease binding to manifest/source/write-scope digests;
- all failure paths reliably reaching FAILED (that requires end-to-end workflow and fault-injection evidence).

## 3. Entry-point checks and stale task refusal

`run_issue_lease.py`:
- requires trusted default-branch code and fixed target repository identity;
- accepts a READY plan only;
- validates exact task-context keys, manifest SHA-256, Issue identity, task ID, priority, target build, registry blob SHA, pinned baseline and source/write-scope subsets;
- revalidates the canonical registry task and manifest against the pinned baseline immediately before acquiring;
- re-fetches Issue title and `updated_at` before the lease write.

`run_issue_lease_renew.py`:
- requires trusted default-branch code and a READY plan;
- revalidates canonical task identity/registry blob/baseline and manifest equality;
- re-fetches Issue `updated_at`;
- renews only the current run ID/attempt/fingerprint.

`verify_ready_task` requires the task to remain eligible in the canonical registry and the baseline ref to remain at the pinned SHA. This rejects a task that is no longer registry-ready or whose baseline moved. The lease fingerprint itself remains narrower as described above.

## 4. Autonomous execution authorization (no routine human approver)

The independent Reviewer stage is an automated quality-control stage, not a
human approval gate. Ordinary eligible development tasks must progress
without a person clicking an Environment approval.

The authorization boundary is enforced by trusted machine policy and a
task-bound, short-lived, one-shot capability:

1. A read-only preflight selects one canonical task from the private registry.
2. Trusted Build code revalidates the Issue, task manifest, registry blob,
   source-file digests, baseline pin, dependencies, exact read/write allowlists,
   physical-device requirement, risk class and current global kill switches.
3. Only if every deterministic policy check passes does the trusted Build job
   construct a fresh short-lived grant bound to the exact task fingerprint,
   descriptor digest, workflow run/attempt, stage and expiry.
4. The v2 lease manager consumes that grant atomically with the initial lease
   through GitHub Contents compare-and-swap. Replays, changed identities,
   different runs/attempts, legacy records and ambiguous writes fail closed.
5. Every later stage revalidates task/source/baseline state and renews the same
   lease owner. Developer, tests and automated Reviewer operate only inside
   the task allowlists. Publication is limited to the exact reviewed candidate.
6. Merge/release remain separately gated by tested evidence and repository
   policy; physical-device tasks cannot be completed from emulator-only evidence.

Project Lifecycle is workflow visibility, not an authorization primitive: `Ready` expresses queue intent, while the trusted policy gate independently proves whether a task is executable. A card status must never mint or widen an execution grant. Once a canonical task is marked `Ready`, the system should attempt it automatically when machine policy and resource budgets permit; no separate human approval step follows.

This is not an unrestricted autonomous agent. The machine policy gate is the
authorization mechanism: it grants only bounded capabilities for
registry-approved work. It must not be bypassable by a caller-supplied JSON
boolean, user prompt, Project Lifecycle value, or model output. A grant is
created only inside the trusted Build host after independent revalidation,
never by the model.

No second GitHub account, GitHub Team, required-reviewer Environment, or
human click is required for ordinary tasks. The public
humshri-agent-approval Environment audit previously returned HTTP 404; do not
create or reference that Environment. The separate read-only approval-preflight
workflow remains disabled and is not part of the production agent path.

### Mandatory stop conditions

The autonomous policy gate must stop without model invocation or writes when:
- no canonical eligible task exists or task state is stale/ambiguous;
- registry, manifest, source, baseline or dependency digests do not match;
- read/write paths exceed the declared manifest and agent allowlists;
- a task is high-risk, infrastructure/security-sensitive, or requires an
  unavailable physical device;
- zero-cost constraints, global kill switch, concurrency lease, or run budget
  cannot be proven;
- a prior lease is active, legacy, malformed, terminal, or ambiguous;
- tests or automated review fail, or evidence cannot be bound to the exact PR.

Such tasks return to Backlog/Review or a blocked state with a machine-readable
reason; they are not silently skipped or granted broader permissions.
## 5. Verification and safety state

The inspected source includes unit tests for:
- same-run idempotency and different-run exclusion;
- expired lease behavior and higher workflow attempts;
- renewal, phase transitions and evidence digest gates;
- stale owner rejection and compare-and-swap loss;
- fixed store path/branch, SHA updates, malformed responses and redirect refusal;
- acquisition/renewal entrypoint revalidation of canonical task/Issue state.

These are source-level test cases, not a fresh test execution in this audit.

- At the audit date the public request file remained `execute=false`.
- No lease was acquired or modified during this audit.
- No Project writes, agent invocation, model inference, Android build or paid service call.
- Production execution was disabled at that historical checkpoint.

## 6. Next engineering work

1. Verify private `agent-state` branch/ruleset restrictions using an authorized admin surface; the current connector cannot read private branch protection (403).
2. Complete and validate Lease v2 CAS acquisition, replay reconciliation, renewal and stage transitions against the exact private source SHA.
3. Connect the trusted Build preflight, deterministic machine policy gate, fresh grant construction and atomic Lease v2 consumption. No Environment reviewer is involved.
4. Revalidate exact source/baseline/dependencies before every model or write stage, then test the complete pipeline in a zero-cost isolated run before enabling production execution.
