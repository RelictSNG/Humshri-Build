# Public source synchronization and validation refresh — 2026-12-27

## Trigger and confirmed evidence
- PR #110 merged to public `main` as `f8f5d6739e778a9eaa82dd9858d382bfaeb665d7`.
- Post-merge Repository Guardian run `52056153649` reported `PUBLIC_README_PRIVATE_PIN_DRIFT`: README recorded private SHA `fbd28f5fbf82fd6ee65927212b581d077e47d8f0`, while the approved pipeline source pin and observed private `main` were `0cc1b678342cf05ccf4d49d710747fdddbce2821`.
- Inspection found a second stale copy of the old source SHA hard-coded in `.github/workflows/manual-agent-no-write-preflight.yml`; it would reject the current request manifest even though the manifest was corrected by PR #110.
- Queue dry-run run `52056153611` validated its request and trusted validation-run identity, then failed while downloading existing validation artifact `Humshri-Control-Plane-Validation-57` with `digest-mismatch`. The attestation step and private read-only queue checkout did not run.
- Existing validation artifact is still listed and unexpired. A fresh exact-SHA validation run is required; do not reuse the failed download.

## Changes merged in PR #111
- PR #111 merged as `b8d4880089bbd89abac8ef8f9157c1e1ed5eb696`; README source pin and manual Planner preflight SHA now match `0cc1b678342cf05ccf4d49d710747fdddbce2821`.
- Validation request was bumped and automatically triggered public validation run #65 (`52056802451`).
- Validation #65 completed successfully: exact private source `0cc1b678342cf05ccf4d49d710747fdddbce2821`; exact application baseline `30ac49c57c9575a587b18b5d167bfddacacdcece`; 537 tests, 0 failures; workflow YAML/actionlint, task registry and PROJECT_STATE validator passed; network disabled; no secrets mounted.
- New metadata artifact: `Humshri-Control-Plane-Validation-65`, artifact ID `17954043638`, 798 bytes, not expired. Report confirms workflow commit `b8d4880089bbd89abac8ef8f9157c1e1ed5eb696` and log SHA-256 `8ad0d93ce78d330b88ea59f737deffbd89e1d170c867ea5e0f13c31a50d3e624`.
- Repository Guardian run #98 (`52056802443`) passed with no source-pin drift; its only finding is the already documented `PROJECT_STATE_SNAPSHOT_EXPIRED` warning.

## Planned changes on this branch
- Synchronize README's private source pin to `0cc1b678342cf05ccf4d49d710747fdddbce2821`; keep baseline SHA `30ac49c57c9575a587b18b5d167bfddacacdcece`.
- Correct the manual Planner-only preflight's expected source SHA to match `tools/ci/public-agent-pipeline-request.json`.
- Bump the existing control-plane validation request ID/reason (without changing exact source or baseline pins) so merge to `main` triggers a fresh network-disabled, secret-free validation run and new metadata attestation.
- No changes to pipeline activation, secrets, write permissions, Android source, builds, PiP/media/UI, or paid services.

## PROJECT_STATE warning
The private `PROJECT_MEMORY/PROJECT_STATE.json` is a point-in-time snapshot from `2026-12-26T02:30:24.168Z` and contains numerous historical refs, PRs, run IDs and branch inventories. Updating only `observedAt` would misrepresent stale data as current. It is intentionally not rewritten in this narrowly scoped public-sync PR. A proper refresh requires a complete current inventory and validator run; Guardian's expiry warning remains until that work is completed.

## Validation and pending work
- Public PR #111 checks all passed; its Android test/build steps were correctly skipped because no Android files changed.
- Next: update `public-queue-dry-run-request.json` with run #65, workflow SHA `b8d4880089bbd89abac8ef8f9157c1e1ed5eb696`, and artifact `Humshri-Control-Plane-Validation-65`; verify the new read-only queue dry run.
- Then manually run the Planner-only no-write preflight. Developer, Reviewer, lease, candidate, attestation, publication and Android build remain out of scope.
