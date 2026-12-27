# Public validation source-pin repair — 2026-12-27

## Evidence
PR #110 validation failed in the public contract test `test_live_pipeline_and_validation_share_source_sha_and_fixture_is_independent`.
The failure compared:
- `tools/ci/control-plane-validation-request.json.expected_sha`: `0cc1b678342cf05ccf4d49d710747fdddbce2821`
- `tools/ci/public-agent-pipeline-request.json.source_sha`: `7cecbd4e4415b230a6839e4475adb055bbb6be73`

Both files were read from public repository `main`. This mismatch predates PR #110's one-line diagnostic-classifier change; the PR validation merely exposed it.

## Planned correction
Update only `tools/ci/public-agent-pipeline-request.json.source_sha` to the exact already-pinned private main SHA `0cc1b678342cf05ccf4d49d710747fdddbce2821`. Keep source_ref and application baseline pins unchanged.

## Safety and scope
- Public control-plane metadata only; no private source edits.
- `HUMSHRI_AGENT_PIPELINE_ENABLED=false` remains unchanged.
- Planner-only manual preflight remains the only execution scope.
- No Developer/Reviewer, lease, write token, publication, Android source changes, or APK build.
- No paid services or new secrets.
- Merge only after all PR checks pass and the diff/base are re-reviewed.

## Status
- PR: #110, branch `fix/planner-coordinator-safe-diagnostic-extraction`
- Prior head: `48723610df39a43a439fb0b866d25de6d8f07f24`
- Confirmed failure: public validation run `52055406067`
- Pending: source-pin repair, rerun CI, merge after green checks, then user-triggered Planner-only dispatch to reveal the safe diagnostic category.
