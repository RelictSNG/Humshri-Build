# Self-service Planner-only trigger bridge — 2026-12-28

## Goal
Allow ChatGPT/GitHub connector to trigger the already-existing Planner-only no-write preflight without a manual Actions UI dispatch, while retaining a strict trusted boundary.

## Trigger design
- Dedicated public issue: #188, `Humshri Planner-only no-write trigger`.
- Exact accepted comment: `/planner-only-no-write`.
- Only actor `RelictSNG` is accepted.
- Only issue #188 is accepted; pull-request conversations are rejected.
- Workflow still requires repository `RelictSNG/Humshri-Build`, default branch `main`, `HUMSHRI_ZERO_COST_CONFIRMED=true`, and `HUMSHRI_AGENT_PIPELINE_ENABLED != true`.
- Existing explicit workflow_dispatch boolean remains available.
- Planner request file must remain disabled; the comment itself is one-run authorization.
- Existing `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true` gate remains mandatory.
- Permissions remain `contents: read`; private checkout token remains read-only.
- Existing workflow ends immediately after Planner. No lease, Developer, Reviewer, candidate, attestor, publication, private write, or Android build is added.

## Implementation
- Add `issue_comment: types: [created]` to `.github/workflows/manual-agent-no-write-preflight.yml`.
- Gate the job and authorization expression on exact issue, actor, comment body, and non-PR issue.
- Add a contract test in `tools/ci/test_public_agent_pipeline.py` for this boundary.

## Validation
- PR validation/actionlint and focused Python contract tests pending.
- Do not post the trigger comment until the trigger workflow is merged and all checks pass.

## Refs
- Public base: `d1fe353c42c1c2b0dc2b1724bcdccaaf4b016946`
- Private source pin: `acb023469bb90a7e4a1f375e30c07a4fcc57a5b8`
- Trigger issue: #188
