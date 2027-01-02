# Humshri Project Lifecycle Ownership Contract

**Status:** lifecycle policy with verified narrow published-draft reconciliation (2027-01-02); see [current operations index](OPERATIONS_INDEX.md).
**Project:** `RelictSNG/Humshri Development` (Project #1)  
**Canonical task records:** Issues and task manifests in `RelictSNG/Humshri-GPT`  
**Trusted orchestration and Project adapter:** `RelictSNG/Humshri-Build`

## Core invariants

1. The canonical Issue, task manifest, lease and workflow evidence are authoritative. A Project card is a human-facing projection, not a task database.
2. `Lifecycle` is a workflow label, not an execution permission.
3. `Ready` means that a human wants the task considered for the queue. It is necessary but never sufficient to start an agent.
4. Canonical projection may initialize a missing `Lifecycle` field to `Backlog` on a newly created or previously unclassified pointer card; it must never overwrite an existing value.
5. `Ready` is queue intent, not human approval. Once marked Ready, the autonomous dispatcher may attempt the task after independently validating all machine policy gates; no second click or Environment approval is required.
6. Every execution-stage transition requires authoritative lease/PR/test evidence and read-after-write verification. Enabling one stage does not enable another.
7. Human edits to planning state are preserved. Automation never overwrites an existing `Ready`, `Backlog` or `Release` value.
8. A merged PR, successful CI run, or closed Issue alone never proves acceptance when the task requires physical-device testing.

## Lifecycle ownership and evidence

| Lifecycle | Meaning | Owner in current rollout | Evidence required before any future automated transition |
|---|---|---|---|
| `Backlog` | Known task, not currently queued | Project projector may initialize only a missing value; human may later reclassify | Canonical open Issue and task record exist. |
| `Ready` | Task may be considered automatically by the queue | Human sets queue intent; no per-run approver | Dispatcher independently validates repository, Issue, manifest digest/fingerprint, source and baseline pins, allowlists, dependencies, staleness, physical-device policy, zero-cost policy and every execution gate. |
| `In Progress` | A validated agent stage owns an active task lease | Trusted dispatcher only, behind a separate disabled-by-default write gate | Exact canonical task identity; validated manifest and source/baseline pins; approved write scope; satisfied dependencies; active non-expired lease; stage authorization. |
| `Review` | A candidate PR is awaiting independent review | Trusted coordinator projection; reviewer evidence is authoritative | Candidate PR linked to the canonical task; required CI evidence; independent review requested or pending. A PR merely existing is not acceptance. |
| `Testing` | Review is accepted and required verification is running or pending | Trusted coordinator projection | Review acceptance and candidate integration state; automated test evidence; explicit physical-device test requirement and result where applicable. |
| `Done` | Acceptance criteria and all required verification are complete | Trusted Attestor projection; no human reviewer or per-run approval gate | Required tests passed; physical-device acceptance recorded when required; no unresolved blocking evidence; canonical task acceptance recorded. |
| `Release` | Explicitly accepted release milestone | Human only | Explicit release decision and verified release artifact/version. |

## Mapping from authoritative Lease v2 phases

The Project lifecycle is a projection of the durable private Lease v2 record and independently verified PR/test/device evidence. It is not a copy of the lease phase.

| Lease v2 phase | Project lifecycle projection | Required additional checks |
|---|---|---|
| `PLANNING` | `In Progress` | Lease is active and unexpired; exact Issue, task fingerprint, run/attempt, source SHA, baseline SHA and write-scope identity match the current canonical task. |
| `PATCH_PROPOSED` | `In Progress` | Same active-lease identity checks; patch digest is present and bound to the task. |
| `TESTED` | `In Progress` | Same active-lease identity checks; test-evidence digest is present. Tests do not mean the candidate is published or accepted. |
| `REVIEWED` | `In Progress` | Same active-lease identity checks; independent review evidence is present. This phase alone does not prove that a PR was published. |
| `PR_OPEN` | `Review` or `Testing` | Re-fetch open PR; verify same-repository identity, canonical Issue marker, deterministic branch, fingerprint, exact PR head and evidence. If independent review, tests, attestation and publication run are verified, the guarded published-draft reconciler may move a Ready card to Testing. |
| `MERGED` | `Testing` | Re-fetch and verify exact merged PR identity and merge commit. Keep the task in Testing until all post-merge acceptance checks, including physical-device evidence when required, are recorded. |
| `FAILED` | No automatic forward transition | Preserve the current human lifecycle value; report a sanitized recovery/blocked reason. Do not infer Backlog, Ready, Done or Release from failure. |

Important consequences:

- `REVIEWED` is an agent/lease phase, not the Project `Review` state. A verified published PR may enter Testing only after the dedicated reconciler confirms all publication/review/test/identity evidence; PR existence alone never proves acceptance.
- `MERGED` never maps directly to `Done`. It maps to `Testing` until the canonical acceptance record proves all required criteria.
- For tasks requiring a physical device, `Testing → Done` requires a task-bound device acceptance record. A successful emulator run, CI job or merged PR cannot substitute for it.
- Expired, superseded, fingerprint-mismatched or unavailable lease/PR evidence blocks projection. It must not be interpreted as a successful stage.
- These mappings are policy, not authorization. The dedicated published-draft reconciler supports only Ready → Testing with exact evidence, CAS/readback and an explicit separate one-shot write gate; no non-Ready human status is overwritten. Other transitions remain unimplemented or separately gated.

## Reviewer and acceptance are machine stages

The `Review` lifecycle is not a human reviewer or approval gate. It represents the candidate waiting for the trusted independent Reviewer stage. The Reviewer must evaluate the exact task-bound candidate and evidence; a missing, failed or mismatched review blocks progression.

Likewise, `Done` is established by the trusted Attestor/acceptance evidence after all required verification. No human reviewer click, required-reviewer Environment, or per-run manual approval is part of the agent pipeline. `Release` remains a separate explicit human release decision and must not be inferred from `Done`.

## Allowed transition model

- Human planning: `Backlog ↔ Ready`. These states remain human-owned.
- Execution start: `Ready → In Progress` only after the dispatcher independently proves all execution gates and acquires the task lease. The Project value itself grants no authority.
- Candidate review: `In Progress → Review` only when a scoped candidate PR and required validation evidence exist.
- Verification: `Review → Testing` only after independent review is accepted and the candidate reaches the defined integration point.
- Acceptance: `Testing → Done` only after every required verification, including physical-device testing where specified, is recorded.
- Release: `Done → Release` only by explicit human decision.
- Failure, stale lease, missing evidence or blocked dependencies must not advance the lifecycle. The coordinator records a blocked/recovery condition in authoritative agent state; the human may return the card to `Ready` or `Backlog`.

This model is intentionally conservative. A human may correct a card manually; the read-only reconciler reports the resulting state and never fights the edit.

## Reconciliation rules

The trusted Build reconciler may read:

- Project identity, visibility, field schema and option IDs;
- pointer-only DraftIssue cards and their Lifecycle values;
- canonical Issue identity and open/closed/unavailable state;
- sanitized registry and manifest proof counters, including the exact private source checkout SHA, application baseline SHA, registry blob SHA, task-manifest digest, verified source-blob pins, dependency eligibility and opaque candidate-write-path fingerprints;
- canonical Issue title and `updated_at` fingerprints, checked against a fresh read of the exact Issue endpoint. The private snapshot builder also reuses the production task-approval preflight to validate Issue title, freshness and exact acceptance-criteria equality against the canonical manifest. Raw Issue content is never emitted to Project or public logs.
- the private `agent-state` reconciliation ledger, read through a pinned private-source attestation module. Public orchestration receives only SHA-256 fingerprints of canonical Issue and Project item IDs, the Issue freshness digest, Lifecycle, outcome and idempotency key; raw GraphQL IDs and sync timestamps remain private.

It reports, without mutating:

- missing or invalid Lifecycle values;
- malformed, stale/unavailable and duplicate canonical pointers;
- open Issues marked `Done`/`Release`;
- closed Issues not marked `Done`/`Release`;
- Ready cards that do not pass the registry/manifest eligibility gate.
- missing, stale, remapped, duplicated or orphaned private ledger entries, and any mismatch in the Project schema fingerprint, Issue identity, Project item identity, freshness digest or Lifecycle.

Issue closure is a drift signal, not an instruction to rewrite Lifecycle. An unavailable Issue is not assumed closed or deleted. Duplicate pointers are excluded from task selection and must be resolved explicitly.

## Execution authorization is separate

A task is selectable only when all of the following are independently true:

- canonical repository and open Issue identity are allowlisted;
- task-registry entry and domain are valid;
- manifest schema, digest and fingerprint match;
- exact private source SHA and application baseline match;
- source read set and candidate write scope are allowlisted;
- dependencies are satisfied and the task is not stale, closed or superseded;
- required validation and physical-device evidence policy are known;
- global execution, zero-cost, one-shot and per-stage gates are enabled.
- every canonical Project card has exactly one current matching private ledger entry, and every eligible Ready task matches that entry by Issue identity, Project item identity, freshness and Lifecycle. Missing, stale, remapped or orphaned state closes the scheduler gate.

Project field changes, including setting `Ready`, must never flip execution gates or create a lease. Read the actual production request and runtime gates.

## Historical rollout boundary (before live production proof)

At that checkpoint: canonical pointer projection is live. The projector now initializes only missing Lifecycle values to Backlog and verifies the write; existing human-selected values are preserved. The private reconciliation ledger has been initialized and its CAS upsert/readback and idempotent replay have been verified. The trusted read-only scheduler now requires one-to-one agreement between every canonical Project card and the private ledger. Live run #53065850910 verified one Ready card, one matching ledger entry, the exact Project schema fingerprint, matching Issue/Project item identity hashes and freshness, zero blocked/orphan entries, and one scheduled candidate. The public agent pipeline now repeats this ledger gate before schema-v2 lease acquisition; its execution request then remained `execute=false`, so no lease or agent stage was started. Full lifecycle transition reconciliation remains read-only.

At that checkpoint, automated transitions and live inference/publication were not yet enabled. On 2027-01-02 live Issue-to-Draft-PR execution and the narrow Ready → Testing reconciliation succeeded. This does not authorize Done/Release or physical acceptance.

Any future mutation rollout must start with offline contract tests, then a read-only live dry-run, then an isolated reversible mutation pilot with exact identity checks and verified cleanup. It must remain $0 and keep credentials on the trusted Build host only.
