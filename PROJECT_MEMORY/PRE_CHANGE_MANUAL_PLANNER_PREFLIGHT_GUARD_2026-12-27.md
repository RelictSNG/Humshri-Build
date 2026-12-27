# Pre-change checkpoint — manual Planner preflight opt-in hardening

Date: 2026-12-27

## Trigger and confirmed defect
Review of `.github/workflows/manual-agent-no-write-preflight.yml` found two unsafe trigger semantics:
- A push to the request JSON path entered the workflow and could set `run_planner=true` without checking `enabled`.
- A manual `workflow_dispatch` unconditionally set `run_planner=true`, also bypassing the request's `enabled=false` value.

The current one-shot request remains disabled. No workflow was dispatched and no model inference was made during this investigation.

## Intended change
- Remove the push trigger; the preflight becomes manual-dispatch only.
- Validate the exact request schema, mode, enabled flag, and pinned source SHA on every dispatch.
- When `enabled=false`, stop before private checkout, queue selection, or model call.
- Gate workspace setup, Python setup, private source/baseline checkout, and checkout verification on the validated opt-in.
- Preserve the terminal Planner-only boundary and all downstream no-write restrictions.
- Preserve the job guards: zero-cost confirmation, accepted fixture gate, and agent pipeline must remain disabled.

## Scope and constraints
- Only the public preflight workflow is changed.
- No activation variables or secrets are changed.
- No Planner/Developer/Reviewer inference, lease, private write token, candidate preparation, attestation, Draft PR, or publication.
- No Android source changes, Gradle build, APK, PiP/media/UI work, or device testing.
- No paid service or billing changes.

## Validation
- Static source review performed after editing.
- Pending: PR CI/security checks and review of the final diff.
- Pending: a manual dispatch with the request still disabled, only after merge, to verify safe no-op behavior. This dispatch must not invoke private checkout, queue selection, or model inference.
