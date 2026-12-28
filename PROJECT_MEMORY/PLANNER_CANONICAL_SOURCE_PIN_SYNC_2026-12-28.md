# Canonical private source pin synchronization — 2026-12-28

## Trigger
PR validation for public sync PR #182 failed two assertions in `tools/ci/test_public_agent_pipeline.py`: the newly advanced `control-plane-validation-request.json` pointed to private main SHA `4c4105e02cc0ff635532d7c50d4c38365211c915`, while the live pipeline and other preflight requests still pointed to `cbe1942fe7eccce34c4b584de6750ee07472f4c9`.

This was a public pin-consistency failure, not a failure in the Planner fix or private test suite.

## Change
Synchronize the canonical private main SHA `4c4105e02cc0ff635532d7c50d4c38365211c915` across:
- `tools/ci/public-agent-pipeline-request.json`
- `tools/ci/planner-only-preflight-request.json`
- `tools/ci/public-queue-dry-run-request.json`
- `.github/workflows/manual-agent-no-write-preflight.yml`

The control-plane validation request was already updated in PR #182. Planner request remains disabled; this pin sync does not authorize inference.

## Validation evidence
- PR #182's pull_request validation run #52193375631: failed only in two canonical-source-SHA consistency assertions after the pin was advanced in one file. Earlier content-script tests passed. Android build steps were skipped.
- Private control-plane validation run #52193389928: exact private SHA checkout and application baseline checkout succeeded; workflow YAML contract validation succeeded; full Python suite was running at checkpoint time.
- Fix for all public pin inconsistencies is prepared; PR validation pending.

## Safety
No Planner inference, lease, Developer/Reviewer, private writes, Android build, or device test. Repository Guardian is not inspected.

## Refs
- Private main: `4c4105e02cc0ff635532d7c50d4c38365211c915`
- Public main before this sync: `da6bf8aafe52049493db29c752ecbbb7663da3b7`


## Final Planner recovery source synchronization — 2026-12-28

- Private source main advanced to `dad9ab7575d21c71d4ce9c8ed4ee8ac90617b304` after documentation-only private PR #215. Public PR #252 synchronized all five canonical source pins and README to that exact SHA.
- Exact post-checkpoint validation #204 / public run `52221007842`: success; 594/594 tests, project-state validator, task-registry validator, private workflow YAML/reusable contracts, and application-baseline workflow checks passed. Artifact `Humshri-Control-Plane-Validation-204`, ID `18020905195`. Network disabled; no secrets mounted.
- Public PR #253 refreshed the read-only queue attestation to validation #204 (workflow commit `0367c79fb4bd24d74fefe81d5f2f4425a26c2e4c`) and updated README.
- Queue dry-run #17 (run `52221007801`) was safely blocked by stale validation #203 metadata; no private queue operation ran. After the attestation reference was corrected, queue dry-run #18 / run `52221198142` passed exact attestation, private source checkout, SHA verification, credential hygiene, and read-only queue execution. Result: `ready=false`; no eligible task was selected.
- Repository Guardian run `52221007877` passed after pin and README synchronization. Guardian run `52221198131` also passed after queue attestation refresh. Deployed Worker invalid-signature check passed in both.
- Zizmor `52221007845` and `52221198129` passed; OpenSSF Scorecard `52221007794` and `52221198175` passed.
- Manual no-write preflight run `52221007823` skipped execution because Planner-only request remains `enabled=false`. Full agent pipeline remains disabled; no secret, activation variable, billing, or quota setting was changed.
- No lease, model inference, Developer/Reviewer, candidate, attestation publication, Draft PR, Android build, APK, emulator, or physical-device test ran.
- The next scheduled Guardian audit has not yet appeared in the queried recent Actions run list. Workflow cron is `17 */6 * * *` (every six hours at minute 17 UTC); observe the next scheduled event rather than substituting a manual run.
- Public main at this checkpoint: `3494b67f7660aaeff0b767eb23fcdc05c0d92076`. Private source pin: `dad9ab7575d21c71d4ce9c8ed4ee8ac90617b304`. Android baseline unchanged: `30ac49c57c9575a587b18b5d167bfddacacdcece`.
