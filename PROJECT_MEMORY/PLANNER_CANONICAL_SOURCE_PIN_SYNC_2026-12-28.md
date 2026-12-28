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
