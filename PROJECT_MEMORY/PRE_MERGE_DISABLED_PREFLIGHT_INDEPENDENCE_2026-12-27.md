# Pre-merge checkpoint — separate disabled preflight from fixture acceptance

Date: 2026-12-27

## Problem confirmed
The manual Planner-only preflight workflow had a job-level condition requiring `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true`. That prevented even a deliberately disabled request (`enabled=false`) from running its no-op path. The no-op path is designed to stop before private checkout, queue selection, or model inference, so tying it to fixture acceptance unnecessarily coupled a read-only guard test to permission for model inference.

## Change prepared
- Remove fixture acceptance from the manual preflight job-level condition.
- Keep the existing requirements that the run targets the trusted public repository/main branch, zero-cost confirmation is true, and the live agent pipeline is not enabled.
- Pass fixture acceptance into the request-validation step.
- Preserve the disabled-request branch before fixture acceptance validation; it emits `run_planner=false` and exits before any private checkout or queue/model step.
- For `enabled=true`, require fixture acceptance before emitting `run_planner=true`; failure occurs before private workspace setup, private checkout, queue selection, or Planner inference.
- Add contract assertions for this separation.
- The full agent pipeline remains protected by all three activation gates. No activation variable or secret is changed.

## Safety boundary
- No workflow was dispatched.
- No Planner/model inference was run.
- No private checkout, queue selection, lease, Developer, Reviewer, candidate, attestation, Draft PR, or publication was run.
- No Android source/build/APK/PiP/media/UI work.
- No billing or paid service change.
- `HUMSHRI_AGENT_PIPELINE_ENABLED` remains false.
- The Planner request remains disabled.

## Validation pending
PR CI, workflow YAML parsing, actionlint, contract tests, Dependency Review, zizmor, and post-merge security checks must pass before merge. This checkpoint does not claim those checks have run.
