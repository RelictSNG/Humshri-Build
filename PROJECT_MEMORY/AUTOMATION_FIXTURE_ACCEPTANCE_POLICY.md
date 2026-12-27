# Automation fixture acceptance policy

Date: 2026-12-27

## Purpose

`HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED` is a technical acceptance gate for the offline automation fixture. It is not the live-agent activation switch and does not authorize model inference, private writes, Android builds, or publication.

The gate must not be inferred from a green PR alone. Acceptance is based on a specific fixture attestation and its exact source identities.

## Required evidence

A fixture run is technically acceptable only when all of the following are verified:

1. The workflow run completed successfully on the trusted public repository.
2. The attestation artifact exists, is not expired, and its SHA-256 is recorded.
3. The attestation pins the exact reviewed private source SHA and exact public workflow SHA used by the run.
4. The full unittest discovery result is exit code 0 with no failed tests. The reported test count must be described accurately and must not be confused with the explicit fixture module inventory.
5. The fixture inventory check passes for all expected agent-runtime modules.
6. Isolation fields prove:
   - `network_disabled=true`
   - `secrets_mounted=false`
   - `real_model_calls=false`
   - `real_github_writes=false`
   - `simulated_draft_pr=true`
   - `android_build_invoked=false`
   - `apk_created=false`
7. Source identity, synthetic-adapter, Android-smoke scope classification, and binary-output checks all pass.
8. The corresponding exact-head PR validation and dependency/security checks pass. Post-merge Guardian, zizmor, and Scorecard checks must also pass for the merge commit.

## Acceptance procedure

1. The maintainer/agent records the run ID, workflow SHA, private source SHA, artifact ID, artifact SHA-256, test result, fixture inventory result, isolation fields, and security-run IDs in a post-run checkpoint.
2. The technical reviewer verifies every required evidence item above. Missing, stale, mismatched, expired, or ambiguous evidence means **not accepted**.
3. Once evidence is complete, the technical reviewer may record `TECHNICAL_FIXTURE_ACCEPTANCE=PASS` in the checkpoint. This is a technical conclusion, not permission to start agents.
4. Setting the repository variable `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true` is a separate repository-configuration action and requires explicit maintainer authorization. Do not silently set it as a side effect of a successful test.
5. Even after this variable is set, the live pipeline remains disabled unless the separate `HUMSHRI_AGENT_PIPELINE_ENABLED` gate is explicitly authorized and enabled. A Planner inference additionally requires a fresh explicit one-shot request and user authorization.

## Current recorded evidence (2026-12-27)

- Fixture workflow run: `52114810901` (success).
- Attestation artifact: `Humshri-Automation-Fixture-47`, artifact ID `17978780524`.
- Artifact SHA-256: `27e5f2f605faf096f91faeb6abe4373dcbd4cf803c729586825ea44af1aecf71`.
- Public workflow SHA: `e2ecf6f0b03cfee2ced5c8c7d5a353156353f4a2`.
- Private source SHA: `85ea9cf42a58d256ee129f29a949e47a0d85730f`.
- Full unittest discovery: 546 tests, exit code 0, no failures.
- Explicit fixture inventory: 25 agent-runtime modules (not 546 modules).
- Isolation evidence: all seven required fields above passed.
- Post-merge security runs for the fixture merge: Guardian `52114811012`, zizmor `52114810983`, Scorecard `52114810964`; all successful.
- Later control-plane changes were independently validated through PR #133, #134 and #135. PR #135 merge commit `02d0a4944805cc0421425831dc54e46448b51e56` has successful post-merge Guardian `52117183769`, zizmor `52117183772`, and Scorecard `52117183731`.

Recorded technical conclusion: **PASS for the fixture evidence described above.** This does not change any repository variable or authorize any model call.

## Mandatory independent controls

- `HUMSHRI_AGENT_PIPELINE_ENABLED=false` remains mandatory until separately authorized.
- `HUMSHRI_ZERO_COST_CONFIRMED` is a cost-policy gate, not permission to activate agents.
- Fixture acceptance is not Planner authorization.
- Planner authorization is not Developer/Reviewer authorization.
- No acceptance action may enable live agents, grant private write credentials, or publish a PR.
