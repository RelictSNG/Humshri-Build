# Public source sync — Planner-only push lease recovery — 2026-12-28

Private PR #201 merged to private main:
- new source SHA: `bf8ffa0d1aca4321a48ad85602d32afa11ee94e6`
- explicit `HUMSHRI_PLANNER_ONLY_DRY_RUN` opt-in allows the path-scoped Planner-only push workflow to use the same bounded expired-clean-PLANNING lease recovery policy as the original workflow_dispatch path.
- ordinary public queue dry runs do not set this flag and retain strict behavior.

This branch updates all canonical public private-source pins:
- `tools/ci/public-agent-pipeline-request.json`
- `tools/ci/planner-only-preflight-request.json` (remains disabled)
- `tools/ci/public-queue-dry-run-request.json`
- `.github/workflows/manual-agent-no-write-preflight.yml`
- `tools/ci/control-plane-validation-request.json`

The manual preflight queue step now sets `HUMSHRI_PLANNER_ONLY_DRY_RUN=true` only when the already-authorized Planner intent step outputs `run_planner=true`.

The queue dry-run attestation in `public-queue-dry-run-request.json` still points to the previous successful validation run and must be refreshed after the full suite runs against this new private SHA. The workflow will fail closed until then.

No Planner inference, lease write, Developer/Reviewer, private writes, Android build, or device test in this pin-sync PR.
