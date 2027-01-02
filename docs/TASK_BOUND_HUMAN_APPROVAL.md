# Task-Bound Human Approval Descriptor

**Scope:** historical offline approval proposal and adversarial tests, not the live production approval sequence. See [current operations index](OPERATIONS_INDEX.md). Current production uses verified canonical task authorization and independent runtime gates; this document cannot enable them.

## Descriptor contract

`tools/task_approval_descriptor.py` builds a strict, minimal descriptor from a trusted private task proof. It binds one public workflow run and attempt to:

- canonical private repository, task ID, Issue number and exact timezone-aware `updated_at` freshness marker;
- registry blob SHA and exact task-manifest SHA-256;
- source and application-baseline commits;
- priority and target build;
- source-read and candidate-write scope counts plus SHA-256 digests (raw paths are not emitted);
- physical-device acceptance requirement.

The descriptor contains no Issue body, source excerpts, prompts, credentials or raw path lists. The Issue freshness marker is an exact ISO-8601 timestamp with timezone; it is not normalized or rounded, so any edit during the approval wait invalidates the descriptor. Canonical JSON hashing makes the artifact bytes verifiable against the digest emitted by the trusted preflight job. Verification also binds the artifact to the exact workflow run, attempt, workflow commit and baseline pin.

## Mandatory workflow ordering

1. **Preflight (no inference):** trusted Build code checks out the pinned private source read-only, selects exactly one eligible task, revalidates the canonical registry and manifest, and emits this descriptor. It must not invoke Planner/Developer/Reviewer or mount Cloudflare credentials.
2. **Approval:** a separate job references a public Build-repository Environment configured with required reviewers. The reviewer must inspect the sanitized task identity and scope summary before approving that specific run.
3. **Post-approval revalidation:** trusted default-branch code downloads the immutable same-run artifact, verifies its digest and run binding, then re-fetches the private Issue, registry and manifest. Any identity, freshness, dependency, source or baseline drift aborts.
4. **Grant and lease:** only after successful revalidation may trusted code construct a short-lived one-shot grant and acquire/consume the durable task lease. Existing lease semantics alone do not authenticate approval or consume a grant.
5. **Execution:** a separate stage may start only after the trusted grant-consumption operation returns authorization. This operation is not implemented.

## Security boundary and known limitations

- Descriptor verification proves integrity and workflow-run binding, **not human approval**.
- A job-level Environment gate is useful only if the Environment actually has required reviewers configured. The connector cannot currently verify those settings. A YAML `environment:` reference by itself is not a protected approval boundary.
- Public Actions artifacts/logs are visible to readers of the public repository. Therefore the descriptor is deliberately limited to task identifiers, commit/digest pins, counts and scope digests. No private task text or raw path lists may be added.
- The reviewer UI does not automatically render a custom approval form. The preflight job summary must clearly display the same sanitized descriptor and digest; the approver must inspect it before approving.
- A post-approval task revalidation is mandatory because the private Issue/registry can change while the run waits for approval. The Issue `updated_at` value is part of the descriptor and must match exactly after approval; otherwise the run aborts.
- The verifier always returns `execution_authorized=false` and `human_approval_proven=false`. It cannot mint a grant or authorize a model call.

No production workflow, environment setting, lease, Project field, model call, Android build or paid service is changed by this contract.
