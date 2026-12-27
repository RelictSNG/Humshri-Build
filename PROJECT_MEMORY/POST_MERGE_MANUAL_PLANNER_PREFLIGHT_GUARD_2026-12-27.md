# Post-merge checkpoint — Planner preflight explicit opt-in guard

Date: 2026-12-27

## Change merged
- PR #133: https://github.com/RelictSNG/Humshri-Build/pull/133
- Merge commit: `b850002d0afbe898061f5d2e4dc791ab7b6b2bbb`
- Branch head reviewed: `7f415b74b0aa89372eccfcb918aa625244b19ae5`
- Workflow changed: `.github/workflows/manual-agent-no-write-preflight.yml`
- Pre-change checkpoint: `PROJECT_MEMORY/PRE_CHANGE_MANUAL_PLANNER_PREFLIGHT_GUARD_2026-12-27.md`

## Defect addressed
Before the change, the request-file push path could bypass `enabled=false`, and the manual-dispatch path unconditionally enabled Planner. The one-shot request currently has `enabled=false`.

## New behavior
- Workflow is manual-dispatch only; changing the request file no longer starts a run.
- Every dispatch validates request schema, mode, enabled flag, and exact source SHA.
- Disabled request terminates before private checkout, queue selection, or model inference.
- Private workspace, Python setup, private source/baseline checkout and checkout verification run only after validated opt-in.
- Existing job gates remain unchanged, including `HUMSHRI_AGENT_PIPELINE_ENABLED != 'true'`.
- If explicitly enabled and manually dispatched, the workflow remains Planner-only and ends immediately after Planner; no lease, Developer, Reviewer, candidate, attestation, Draft PR or publication.

## CI evidence
- Humshri PR validation run #? / ID `52115521440`: success.
  - Workflow YAML and CI helper validation: success.
  - Android JDK/SDK/Gradle/build/test steps: skipped.
- zizmor run ID `52115521485`: success.
- Dependency Review run ID `52115521556`: success.
- No Android build or APK was created.

## Safety
- No manual preflight dispatch yet.
- No model inference, lease, private write token, Developer/Reviewer, candidate preparation, attestation, Draft PR or publication.
- No activation variables or secrets changed.
- `HUMSHRI_AGENT_PIPELINE_ENABLED` remains false.
- The one-shot request remains disabled.
- No Android source/build/PiP/media/UI work.
- No paid service or billing change.

## Pending validation
- Run the merged manual preflight once with the request still disabled. Expected behavior: job-level gate may skip the workflow if an activation prerequisite is absent; otherwise the request guard must stop before private checkout, queue selection and model call.
- Do not enable the request or invoke Planner inference without separate explicit authorization.
