# Separate Execution Authorization Contract

**Scope:** historical offline contract/design reference, not the live execution authority. See [current operations index](OPERATIONS_INDEX.md). The original prototype was written while execution was disabled; production later demonstrated the guarded pipeline.

## Why this is separate from Project Lifecycle

A Project `Ready` value is human queue intent, not permission to execute. The evaluator accepts no Lifecycle field and rejects task proofs with unexpected keys. A valid result is only permission to attempt a separate lease-acquisition step; it explicitly returns `execution_authorized=false`.

## Task proof binding

The normalized task proof must be constructed by the trusted Build host from the canonical private registry and manifest validation. It binds:

- canonical source repository and open Issue number;
- task ID and exact manifest SHA-256;
- exact source commit and baseline commit;
- source read paths and candidate write paths;
- dependency, stale/superseded and physical-device policy evidence.

The evaluator checks exact schema, types, SHA formats, canonical repository, path safety and all task-state invariants. It does not retrieve or validate private source data itself.

## Grant requirements

The grant is bound to the exact task ID, Issue, manifest digest, source SHA and baseline SHA. It must be unexpired, unconsumed and limited to one allowlisted stage. Independent gates are required for:

- explicit human approval;
- global execution enablement and the per-stage enablement;
- explicit `execute` authorization;
- one-shot authorization;
- confirmed zero-cost operation;
- availability of the task lease;
- read/write path allowlists that contain the exact task scopes.

The candidate task scopes must be subsets of the grant scopes. Wildcards, traversal, absolute paths, backslashes, control characters and duplicate paths are rejected.

## Trust boundary — mandatory before integration

This Python evaluator is a pure policy checker, **not a grant issuer or cryptographic authenticator**. Boolean fields in an arbitrary caller-supplied JSON document are not proof of human approval. Therefore:

1. Never accept a grant directly from a Project card, Issue body, artifact, workflow input or untrusted branch.
2. A future trusted issuer must run only from protected Build-host code on the protected default branch.
3. Human approval must be enforced by a protected GitHub Environment/reviewer gate or an equivalently authenticated approval mechanism, not a boolean supplied by the requester.
4. The issuer must construct the grant in trusted job memory after verifying the approved task identity, one-shot request, zero-cost policy, stage gate and protected environment result.
5. The lease service must atomically acquire a unique task lease and consume the grant before any agent process starts. A read-only `lease_available` observation is not a lock and cannot prevent races.
6. Only after successful atomic lease acquisition and grant consumption may a separate execution-stage check return `execution_authorized=true`. That operation is intentionally not implemented here.
7. The grant must expire quickly, be scoped to one task and one stage, and never be reused after a failed or completed attempt.

Until those prerequisites exist and are independently tested, this module must remain unconnected to agent workflows. A passing evaluator test does not authorize an agent.

## Original prototype implementation boundary

Implemented: strict task/grant schemas, exact identity binding, expiry/consumption checks, independent gate checks, safe path-scope subset checks, sanitized reason codes and offline adversarial tests.

Not implemented: trusted grant issuance, protected-environment approval, cryptographic or platform-authenticated approval evidence, atomic lease storage, grant consumption, agent invocation, Project field mutation or execution-stage authorization.

The original prototype kept production execution gates disabled. This contract does not itself authorize paid inference or any Android build.
