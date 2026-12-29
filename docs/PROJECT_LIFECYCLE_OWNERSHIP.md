# Humshri Project Lifecycle Ownership Contract

**Status:** policy baseline for the read-only rollout  
**Project:** `RelictSNG/Humshri Development` (Project #1)  
**Canonical task records:** Issues and task manifests in `RelictSNG/Humshri-GPT`  
**Trusted orchestration and Project adapter:** `RelictSNG/Humshri-Build`

## Core invariants

1. The canonical Issue, task manifest, lease and workflow evidence are authoritative. A Project card is a human-facing projection, not a task database.
2. `Lifecycle` is a workflow label, not an execution permission.
3. `Ready` means that a human wants the task considered for the queue. It is necessary but never sufficient to start an agent.
4. Project reconciliation is read-only in the current rollout. It reports drift; it does not repair it by changing fields.
5. Every future automated transition requires a separate, explicit stage gate and read-after-write verification. Enabling one stage does not enable another.
6. Human edits to planning state are preserved. No automation may overwrite `Backlog`, `Ready` or `Release` during the initial integration.
7. A merged PR, successful CI run, or closed Issue alone never proves acceptance when the task requires physical-device testing.

## Lifecycle ownership and evidence

| Lifecycle | Meaning | Owner in current rollout | Evidence required before any future automated transition |
|---|---|---|---|
| `Backlog` | Known task, not currently queued | Human | Canonical open Issue and task record exist. |
| `Ready` | Human requests queue consideration | Human | Human intent only. Dispatcher must independently validate repository, Issue, manifest digest/fingerprint, source and baseline pins, allowlists, dependencies, staleness, physical-device policy, zero-cost policy and every execution gate. |
| `In Progress` | A validated agent stage owns an active task lease | Trusted dispatcher only, behind a separate disabled-by-default write gate | Exact canonical task identity; validated manifest and source/baseline pins; approved write scope; satisfied dependencies; active non-expired lease; stage authorization. |
| `Review` | A candidate PR is awaiting independent review | Trusted coordinator projection; reviewer evidence is authoritative | Candidate PR linked to the canonical task; required CI evidence; independent review requested or pending. A PR merely existing is not acceptance. |
| `Testing` | Review is accepted and required verification is running or pending | Trusted coordinator projection | Review acceptance and candidate integration state; automated test evidence; explicit physical-device test requirement and result where applicable. |
| `Done` | Acceptance criteria and all required verification are complete | Human/attestor acceptance; never inferred from merge alone | Required tests passed; physical-device acceptance recorded when required; no unresolved blocking evidence; canonical task acceptance recorded. |
| `Release` | Explicitly accepted release milestone | Human only | Explicit release decision and verified release artifact/version. |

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
- sanitized registry and manifest proof counters.

It reports, without mutating:

- missing or invalid Lifecycle values;
- malformed, stale/unavailable and duplicate canonical pointers;
- open Issues marked `Done`/`Release`;
- closed Issues not marked `Done`/`Release`;
- Ready cards that do not pass the registry/manifest eligibility gate.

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

The current production state remains `execute=false`. Project field changes, including setting `Ready`, must never flip execution gates or create a lease.

## Rollout boundary

Current state: canonical task projection is live; full-card lifecycle reconciliation has passed a live read-only run; no Lifecycle values were written; no agent execution was authorized.

Not yet enabled: scheduled polling, Project status writes, lease acquisition from Project cards, Planner inference, Developer/Reviewer/Attestor/Publisher execution, PR publication, Android builds and releases.

Any future mutation rollout must start with offline contract tests, then a read-only live dry-run, then an isolated reversible mutation pilot with exact identity checks and verified cleanup. It must remain $0 and keep credentials on the trusted Build host only.
