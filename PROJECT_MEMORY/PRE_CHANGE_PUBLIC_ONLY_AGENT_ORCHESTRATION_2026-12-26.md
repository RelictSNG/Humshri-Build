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


## Architecture decision after mapping all private stages

Chosen design: one trusted public workflow job, sequential stages, one ephemeral runner workspace.

Reason:
- Existing private orchestration uses separate reusable jobs and uploads candidate/test evidence with Actions artifacts. In a public repository those artifacts and raw candidate diagnostics may be publicly downloadable.
- A single job can preserve the stage order and scope credentials per step while passing bounded outputs through private files under `RUNNER_TEMP`; no candidate patch, plan, test evidence, review evidence or raw Gradle log needs to enter public Actions outputs/artifacts.
- The public job must not run candidate code on the host. Candidate Gradle tests remain inside the pinned, networkless, secret-free Docker container with read-only candidate/source mounts and no Docker socket.
- Raw private summaries are redirected to `RUNNER_TEMP`; public job summary receives only aggregate status and safe error class.
- Public GITHUB_TOKEN remains read-only. Private write token is a separate secret, supplied only to lease acquisition/renewal, Attestor and Publisher. It is not present in Planner/Developer/Reviewer/candidate-test steps.
- Planner and Developer receive Cloudflare credentials only; Reviewer receives Gemini key only; candidate test receives no model or GitHub token.

Stage mapping confirmed from private source SHA `0792500689b1f795c51849ad07fd7b8f08062797` and subsequent source history:
queue → planner → lease → developer → local candidate bundle → lease renew → isolated Android candidate tests → lease renew → Reviewer → Attestor → Draft PR Publisher.
Candidate Android test workflow currently relies on upload/download-artifact and uses `tee` to print Gradle output; both behaviors must be removed in the public-only workflow.

Critical integration details:
- Private entrypoints require `GITHUB_REF=refs/heads/main`, `GITHUB_REPOSITORY=RelictSNG/Humshri-Build`, `HUMSHRI_TARGET_REPOSITORY=RelictSNG/Humshri-GPT`, and `HUMSHRI_PUBLIC_EXECUTION=true`.
- Never overwrite actual GITHUB_REPOSITORY/GITHUB_REF; use the separate target override.
- All entrypoint `HUMSHRI_OUTPUT_PATH` and `HUMSHRI_SUMMARY_PATH` values point to private RUNNER_TEMP files, never GITHUB_OUTPUT/GITHUB_STEP_SUMMARY.
- Source checkout is pinned to the exact attested private process SHA; app checkout is pinned to 0.002.0045 SHA `4712bbd80acf6c15416ff328376a3b089053d78e`.
- Public repo secrets are required because workflows cannot read repository secrets from the private source repository.
- Do not add a public issue selector input; only canonical queue selection can choose a task.
- No issue label bootstrap: the existing task registry has no ready task; issue triage/labels are not an execution approval. Do not silently add labels or change registry state.


## Pre-test lease timing review

A timing review found that the first public workflow draft moved the 45-minute lease renewal after JDK/Android SDK installation. That is unsafe because the initial lease is only 15 minutes and Developer + bundle + SDK setup could exceed it before renewal.

Correction required before acceptance:
- Renew immediately after the bounded Developer/bundle stages, while the initial 15-minute lease is still valid.
- Perform JDK/SDK setup only after that renewal.
- Renew again immediately after SDK setup and before candidate preparation/dependency resolution/test execution.
- Bound Planner, lease, Developer, bundle and renewal stages to their existing reusable-workflow timeouts.
- Candidate preparation/dependency resolution and offline test execution remain capped at 15 + 20 minutes, within the 45-minute renewed lease.
- The second renewal is defense in depth and protects against slow SDK setup.


## Validation-attestation freshness review

The first draft pinned one successful control-plane run/artifact ID. That artifact has a 30-day retention limit, so an otherwise healthy pipeline would permanently fail closed after expiry.

Correction:
- Add a daily schedule to the public private-control-plane validation workflow, using the exact pinned source/baseline request already in `control-plane-validation-request.json`.
- Make the agent pipeline resolve the latest successful public validation run from trusted main, accept only push/schedule events from the exact validation workflow and public repository, require freshness within 48 hours, and download that run's metadata-only artifact.
- Continue to verify the attestation's exact private process SHA and 0045 baseline SHA before checking out private source or exposing any private/model/write credential.
- Remove the static validation run ID/workflow SHA/artifact name from the agent request; these become dynamically resolved, bounded metadata outputs.
- If the daily validation is missing, stale, failed or mismatched, the agent pipeline must stop before private credentials are exposed.


## Follow-up — migrate public runner source pin to clean private PR #125

The private control-plane diff has been reconstructed as one commit directly on private main:
- Clean PR #125 head: `e7a82786dc6b0f8b980605f33af169957ce45837`.
- Parent: private main `991333aeab3d43516c0e2d3163759e09b6b878ae`.
- One commit ahead; exact net tree matches the reviewed 87-file diff; no Android app/build paths.
- Exact public validation run #39 / ID `51988502590` passed 527 tests against the 0.002.0045 baseline.

The public queue dry-run request and both public workflows still pin the previous maintenance branch name. Before updating those pins, correct the branch allowlists and rerun the read-only queue dry-run against the clean commit. Keep private PR #122 open/Draft until PR #125 passes the exact-source queue check.


## Follow-up — pin the public runner to canonical private main

The clean process PR #125 is now merged to private Humshri-GPT main as `78dfb6fa77bdc6b4fb071ea2ba9198ef62e470f2`. Its tree is identical to the validated clean branch commit `e7a82786dc6b0f8b980605f33af169957ce45837`.

For long-term reliability, migrate all public validation/queue/agent source pins from the retained clean branch ref to canonical private `main` at merge commit `78dfb6fa77bdc6b4fb071ea2ba9198ef62e470f2`. This avoids depending on a maintenance branch remaining undeleted. Require a fresh exact-SHA validation run and read-only queue dry-run before changing the agent pipeline request. No activation or live agent action.
