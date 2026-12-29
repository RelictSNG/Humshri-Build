# Existing Agent Pipeline Authorization — Evidence Audit

**Date:** 2026-12-29  
**Scope:** public Build workflow, private lease implementation and authorization boundary  
**Outcome:** the existing lease is a useful per-Issue mutual-exclusion primitive, but it is not an authenticated execution grant. Its task fingerprint is narrower than the canonical task identity, and same-fingerprint failure recovery is intentionally restrictive.

## 1. Public workflow and request gate

File: `.github/workflows/public-agent-pipeline.yml`

- Triggers: `workflow_dispatch` and a push to main changing `tools/ci/public-agent-pipeline-request.json`.
- Restricted to `RelictSNG/Humshri-Build` on `refs/heads/main`.
- Workflow-wide concurrency group `humshri-agent-global`, `cancel-in-progress: false`.
- Agent job requires validated request output plus repository variables `HUMSHRI_ZERO_COST_CONFIRMED=true`, `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true`, and `HUMSHRI_AGENT_PIPELINE_ENABLED=true`.
- Checked-in request currently has `execute=false`.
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

## 4. Human approval and execution authorization

The independent Reviewer stage is automated model review, not human approval. The public workflow inspected here contains no protected GitHub Environment with required reviewers.

### Free-tier feasibility finding

GitHub's current documentation states that environments are not available in private repositories on GitHub Free; private-repository environments require Pro, Team or Enterprise. Required reviewers are also limited to public repositories on Free/Pro/Team. Sources: [GitHub: Reviewing deployments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments) and [GitHub: Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).

This does **not** make a $0 approval boundary impossible: `RelictSNG/Humshri-Build` is public, and its repository can use environment protection on GitHub Free. The approval gate should therefore live in the public Build control-plane workflow, not the private GPT source repository. However, the current public pipeline combines queue selection, planning and execution in one job. A job-level Environment approval would occur before that job starts and would therefore be a generic run approval, not approval of a known exact task. To bind approval to the task, refactor into:

1. a preflight job that selects and validates one task and produces a minimal, integrity-protected task descriptor (no private source content or secrets in the artifact);
2. a separate job referencing a public-repository Environment with required reviewers, which verifies the descriptor and waits for the authenticated approval;
3. a post-approval trusted grant/lease step that binds the approval to task ID, Issue, registry SHA, manifest/source digests, baseline, write scope, stage, expiry and a one-shot nonce;
4. the execution job, which revalidates the descriptor and consumes the grant before any agent/model call.

Do not pass private issue bodies, source excerpts, prompts, device identifiers or credentials through public artifacts or Project cards. Keep the current execution switch false until the split and grant consumption are tested. Required-reviewer self-review policy and the exact Environment configuration still need an authorized UI/API verification.

The separate Build-side `tools/execution_authorization.py` contract remains offline and correctly returns `execution_authorized=false`; a caller-supplied JSON boolean is not authenticated approval. No grant issuer, protected approval boundary, atomic grant consumption or evaluator-to-agent wiring was found in the inspected path.

**Decision:** reuse the current lease as a mutual-exclusion primitive, but do not treat it as an authorization grant. Before any agent run, the trusted Build host must obtain authenticated human approval (preferably a protected Environment with required reviewers, if available), construct a short-lived grant bound to the exact task/manifest/source/baseline/scope/stage, and consume it atomically before agent start. The lease record should be strengthened to persist/bind those exact identity digests, or the grant must be independently revalidated at every stage with a non-replayable consumption record.

Do not add a parallel lease system before deciding whether the existing record/schema can be safely evolved. Do not weaken stale-lease recovery without an explicit authenticated recovery design.

## 5. Verification and safety state

The inspected source includes unit tests for:
- same-run idempotency and different-run exclusion;
- expired lease behavior and higher workflow attempts;
- renewal, phase transitions and evidence digest gates;
- stale owner rejection and compare-and-swap loss;
- fixed store path/branch, SHA updates, malformed responses and redirect refusal;
- acquisition/renewal entrypoint revalidation of canonical task/Issue state.

These are source-level test cases, not a fresh test execution in this audit.

- Public request file remains `execute=false`.
- No lease was acquired or modified during this audit.
- No Project writes, agent invocation, model inference, Android build or paid service call.
- Production execution remains disabled.

## 6. Next engineering work

1. Obtain an authorized read of actual GitHub branch/ruleset configuration for `agent-state` and protected Environment reviewer settings. Current connector reads are blocked (private branch protection 403; Environments endpoint not exposed), so these settings remain unknown.
2. Add adversarial tests for registry/manifest identity changes while Issue timestamp and baseline remain unchanged, and for safe stale-lease recovery design.
3. Design a grant-to-lease binding with exact task ID, registry SHA, manifest digest, source digest set, write scope, stage, expiry and one-shot nonce; preserve `execution_authorized=false` until a trusted host verifies approval and consumption.
4. Only then consider connecting the authorization evaluator to a gated execution workflow. Keep every execution gate disabled until the trust boundary is proven.
