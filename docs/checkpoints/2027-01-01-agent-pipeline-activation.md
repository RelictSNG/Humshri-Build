# Agent pipeline activation checkpoint — 2027-01-01

## Confirmed configuration
- Owner confirmed all three repository Actions variables are `true`: `HUMSHRI_ZERO_COST_CONFIRMED`, `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED`, and `HUMSHRI_AGENT_PIPELINE_ENABLED`.
- Production request is now `execute: true`.
- Private source pin: `2bf80c4dc3817233c87cc83bd1dec63afc34a657`.
- Approved application baseline: `99119ac4d13f13afc7cb0933f6337ff72c625dc2`.
- All five required agent credentials passed the workflow's presence-only check; values were never printed.

## Root cause and fixes
1. Main production pipeline had remained disabled in `tools/ci/public-agent-pipeline-request.json` despite all three repository variables being enabled. Set `execute: true`.
2. Isolated infrastructure Planner request carried an outdated private source SHA. Synchronized it to the exact pinned source SHA while keeping `enabled: false` and `zero_cost_confirmed: false`.
3. Its validator unconditionally required the main agent pipeline to be disabled, even when the isolated Planner request itself was disabled. Scoped this mutual-exclusion check to `request["enabled"]`, preserving the safety rule whenever the isolated Planner is actually enabled.

## Workflow evidence
- Production pipeline run [#53179859806](https://github.com/RelictSNG/Humshri-Build/actions/runs/53179859806): **success**.
  - Gate passed.
  - Required credentials present.
  - Fresh private-source validation attestation passed.
  - Exact private source and application baseline checkouts verified.
  - Queue selection completed with no eligible task.
  - Project Ready, lease, Cloudflare Planner, Developer, candidate packaging/build/tests, Reviewer, attestation, and Draft PR publication all skipped.
  - No model inference, lease mutation, Android build, or application-source write occurred.
- The first isolated Planner request run [#53179983856](https://github.com/RelictSNG/Humshri-Build/actions/runs/53179983856) exposed the unconditional mutual-exclusion bug; it failed before private checkout or Planner execution.
- After the fix, disabled isolated Planner validation run [#53180103432](https://github.com/RelictSNG/Humshri-Build/actions/runs/53180103432): **success**; request validated, Planner correctly skipped.
- Workflow security audit [#53180103515](https://github.com/RelictSNG/Humshri-Build/actions/runs/53180103515): **success**.
- Repository Guardian [#53180103427](https://github.com/RelictSNG/Humshri-Build/actions/runs/53180103427): **success**.
- Offline automation lifecycle fixture [#53179859883](https://github.com/RelictSNG/Humshri-Build/actions/runs/53179859883): **success**.

## Remaining task-queue blocker (not a pipeline defect)
- Canonical registry has only HUM-047 as `ready`. HUM-045, HUM-046, HUM-048 remain `triage` and have no task manifests.
- HUM-047 is held by the existing open draft PR #362 / lease phase `PR_OPEN`. PR #362 remains open, draft, and unmerged. Its physical-device acceptance is pending.
- Do not clear/steal the lease, promote a different task without task-definition/approval, or merge PR #362 to make the queue appear ready.
- The pipeline is now enabled and operational, but correctly idle until a registry-approved task becomes eligible.

## Safety boundary
- No Humshri application source changes.
- No canonical task registry or lease changes.
- No PR merge/close and no physical-test claims.
- The isolated infrastructure Planner remains disabled and its zero-cost request flag remains false.
- Preserve task eligibility, lease, Project Ready, source validation, cost, and physical-device gates.


## Additional $0 safety check
- The active runtime is pinned to `@cf/ibm-granite/granite-4.0-h-micro` for Planner/Reviewer and `@cf/zai-org/glm-4.7-flash` for Developer. The runtime has an allowlist and no paid fallback.
- Cloudflare documents a 10,000-neuron daily free allocation; usage beyond it is billed on Workers Paid. Therefore the repository boolean is an owner attestation, not independent proof of account billing mode.
- A read-only Cloudflare credential/model-schema preflight exists. It calls only token verification and model-schema GET endpoints; it explicitly performs zero inference and consumes zero neurons. Run this before enabling any inference work.


## Cloudflare preflight result
- Read-only credential/model-schema preflight run [#53180717765](https://github.com/RelictSNG/Humshri-Build/actions/runs/53180717765): success. Token verification and schema lookups for both allowlisted models passed; the script made zero inference requests and consumed zero neurons.
- The preflight does not query Billing Read endpoints or verify the account's subscription/billing mode or remaining daily neuron balance. The repository variable `HUMSHRI_ZERO_COST_CONFIRMED=true` remains the owner's explicit attestation. Cloudflare documents 10,000 free Workers AI neurons per day; on a Workers Paid account, usage above that allocation is billable. Do not infer the account's billing mode from the successful preflight.
- GitHub Actions runs were on standard hosted runners in the public `Humshri-Build` repository. GitHub documents these standard public-repository runners as free. No Cloudflare inference was invoked in the production pipeline run.
