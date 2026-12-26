# PRE-CHANGE CHECKPOINT — public-only agent orchestration

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Branch: agent/public-only-orchestration-20261226
Base commit: 5108768ad3d6d635313567bc45fc2908b93a515f
Private process source under review: RelictSNG/Humshri-GPT @ 6ce1f9eeeee1d7a319e347d3243581e23632713b
Application baseline: ci/humshri-0045-baseline @ 4712bbd80acf6c15416ff3283767b5c4bba5e47b
Application version: 0.002.0045 / versionCode 48

## Confirmed starting state

- Private PR #122 is still Draft and explicitly says it must not be merged as the completed reorganization.
- Public Humshri-Build is the only permitted Actions execution plane; private Humshri-GPT remains the private source, issue, task-registry, lease/state and Draft PR store.
- Public read-only queue dry-run succeeded (run #8, ID 51967226699) against private process SHA 7ced5644ce2c7638631df45aa8746b419cf271a6 and baseline 4712bbd80acf6c15416ff328376a3b089053d78e. It selected no ready task and performed no write/model operation.
- Public Humshri-Build currently has validation-only and read-only queue workflows; no public Issue → plan → lease → developer → candidate test → reviewer → attestor → Draft PR orchestration.
- Private reusable stages use Actions artifacts for candidate and evidence transport. That transport is not acceptable in a public repository because candidate patches, private issue identifiers and diagnostics could become publicly downloadable.
- Existing private entrypoints support public runner identity through HUMSHRI_TARGET_REPOSITORY and ephemeral output/summary path overrides. GITHUB_REPOSITORY/GITHUB_REF must retain their real public-runner values.
- Gemini Reviewer integration is statically validated by public run #34 (520/520 tests), but no Gemini key/live request exists. Developer and Planner still use Cloudflare Workers AI.
- No private write token is assumed to exist. Lease CAS, Attestor and Draft PR Publisher require private-repository write access.
- HUMSHRI_ZERO_COST_CONFIRMED remains false/unverified. No task is currently registry-approved as ready.

## Implementation objective

Implement a public-main-only orchestration workflow in this repository. Keep the entire private candidate and evidence lifecycle inside one ephemeral runner workspace; do not upload candidate patches, private issue data, raw Gradle logs or private test/review evidence as public artifacts.

## Required stage and trust boundaries

1. Run only on trusted Humshri-Build main via schedule or workflow_dispatch; no pull_request/pull_request_target trigger.
2. Serialize all pipeline runs globally; process at most one task per run.
3. Validate exact private process SHA and exact 0.002.0045 baseline SHA against a successful metadata-only public validation attestation before exposing any secret.
4. Read queue/registry/issues using HUMSHRI_SOURCE_READ_TOKEN; no manual issue selector may bypass canonical readiness.
5. Keep Cloudflare credentials only in Planner/Developer inference steps; keep Gemini API key only in Reviewer.
6. Keep private write token only in lease acquisition/renewal, Attestor and Draft PR Publisher steps. Never expose it to either model or candidate container.
7. Keep all private artifacts in RUNNER_TEMP/local workspace. Candidate tests must resolve dependencies from trusted baseline without secrets, then execute candidate in Docker with --network none, no secrets and read-only source mounts.
8. Keep raw logs private; public logs and job summary may contain only aggregate stage statuses and safe error classes.
9. Verify exact run ID/attempt, issue timestamp, registry blob SHA, baseline SHA, patch digest, test evidence digest and Reviewer evidence digest through the existing Attestor.
10. Publish Draft PR only. No auto-merge, no release, no APK promotion.
11. Fail closed if any required secret, approval gate, validation attestation, queue item, lease, stage output or evidence is missing/mismatched.
12. Add a synthetic/public-workflow contract test suite covering trigger restrictions, concurrency, one-task limit, identity/evidence handoffs, secret scope, no public artifact transport, redaction, fail-closed paths and no merge.

## Known external prerequisites (not to be fabricated)

- User must verify a true $0 Cloudflare Workers AI path and Google Gemini Free Tier project/quota before setting the zero-cost activation variable.
- User must create/configure GEMINI_API_KEY in the private source repository or otherwise provide it securely to the public runner. Never ask for the key in chat.
- A fine-grained private write token (or equivalent GitHub App credential) must be configured for Humshri-GPT with only the required repository-level contents/issues/pull-request permissions. No token is assumed to exist.
- The canonical task registry must have one explicitly user-approved ready task before live execution. Do not assign proposed priorities or change target_build on the user's behalf.

## Explicit non-goals

- No Android source, Gradle, manifest, version, APK or application baseline changes.
- No PiP/media/FPS patch or device acceptance claim.
- No live model call, lease write, candidate generation, PR creation or release while activation gates remain false.
- Do not merge private PR #122 or this public orchestration PR until the complete public-only implementation and exact-source validations pass.

## Acceptance / rollback

- Public validation must run against exact private process and app baseline SHAs.
- Static workflow contracts, actionlint, YAML parsing and offline synthetic tests must pass.
- A no-write dry-run must prove public runner identity, exact private read access, canonical registry and queue behavior without model/lease/write credentials.
- Live end-to-end Draft PR test is a separate later gate requiring verified $0 settings, a disposable approved task and a private write credential.
- Roll back by closing/reverting this public branch/PR only; preserve existing validation and read-only dry-run workflows.


## Credential-scope correction

GitHub Actions repository secrets are scoped to the repository whose workflow is executing. A workflow running in public `RelictSNG/Humshri-Build` cannot read repository-level secrets stored only in private `RelictSNG/Humshri-GPT`. Therefore the previous setup note directing the Gemini key to the private repository is not valid for the public-only execution architecture.

Before eventual activation, the public runner repository must hold the required secrets (or receive narrowly scoped organization secrets, if available):
- `HUMSHRI_SOURCE_READ_TOKEN` — already configured and verified for private contents/issues read.
- `HUMSHRI_PRIVATE_WRITE_TOKEN` — not yet configured/verified; only lease CAS, Attestor and Publisher steps may receive it.
- `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` — only Planner/Developer steps.
- `GEMINI_API_KEY` — only Reviewer step.

The activation variables `HUMSHRI_ZERO_COST_CONFIRMED` and `HUMSHRI_AGENT_PIPELINE_ENABLED` must also be set in Humshri-Build, because that is where the workflow runs. No secret values may be copied into chat, commits, workflow outputs or public logs.


## Retry-policy defect found and corrected in private process source

During public-runner stage mapping, a second deterministic control-plane defect was found:
- The registry requires one automatic attempt per fingerprint and manual retry.
- Queue selector previously treated any expired active lease as automatically recoverable, even for an unchanged issue/baseline.
- LeaseManager also allowed a different workflow run to replace an expired or FAILED lease with the same fingerprint.
- Private source correction is now at `RelictSNG/Humshri-GPT` branch `maintenance/development-system-reorganization-clean-20261226`, commit `b68db0cdaa84ede07c106e3fb5ad769a5741c694`.
- Public validation run #36 / ID 51984600511 passed 526/526 tests against that exact process SHA and unchanged application baseline SHA `4712bbd80acf6c15416ff328376a3b089053d78e`.
- Expired unchanged fingerprints now require a manual higher workflow attempt; changed issue or baseline fingerprints may requeue after the old lease expires. LeaseManager enforces the same rule as defense in depth.
- This remains offline/secret-free validation only; no live queue, lease mutation, model, candidate or PR action occurred.


## Centralized runner identity hardening

- Private entrypoints now share one fixed public-runner check: when `HUMSHRI_PUBLIC_EXECUTION=true`, actual `GITHUB_REPOSITORY` must be `RelictSNG/Humshri-Build`; setting the private target override alone is insufficient.
- Redundant queue-only identity check was removed so all stages use the same guard.
- Exact private process SHA `0792500689b1f795c51849ad07fd7b8f08062797` validated in public run #38 / ID 51984946868: 527/527 tests passed, exact app baseline `4712bbd80acf6c15416ff328376a3b089053d78e`.
- One earlier validation run #37 failed only because the new contract test still expected the old queue-local check. The implementation was centralized, that obsolete check was removed, and run #38 passed.
