# Self-service Planner-only push trigger — final design — 2026-12-28

## Rejected design
A dedicated issue_comment trigger was prototyped but not merged. Zizmor run `52194814130` failed with:
`manual-agent-no-write-preflight.yml:11: use of fundamentally insecure workflow trigger: issue_comment is almost always used insecurely`.
The issue #188 created for that experiment was closed as not planned before any trigger comment was posted.

## Accepted design
Use only trusted `push` and existing `workflow_dispatch` events:
- `push` is scoped to `main` and exactly `tools/ci/planner-only-preflight-request.json`.
- For a push, `enabled: false` is a strict no-op: no private checkout, queue selection, or model stage.
- For a push, `enabled: true` is a one-run authorization, still requiring exact pinned private source SHA and `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true`.
- For `workflow_dispatch`, the request file must remain disabled and the existing boolean approval must be true.
- Job-level guards still require the correct public repository, `refs/heads/main`, `HUMSHRI_ZERO_COST_CONFIRMED=true`, and `HUMSHRI_AGENT_PIPELINE_ENABLED != true`.
- Workflow permissions remain `contents: read`; private checkout token remains read-only.
- The workflow stops immediately after Planner. No lease, Developer, Reviewer, candidate, attestor, publication, private write, or Android build.

## One-shot lifecycle
1. Change only the request file to `enabled: true` with the exact canonical source SHA and unique request ID; merge the PR to main. The path-scoped push starts one preflight.
2. Monitor the run to completion.
3. Immediately return `enabled: false` in a second PR. That second path-scoped push runs the disabled no-op branch.
4. The request remains disabled at rest.

This allows the assistant to trigger and monitor the Planner-only workflow using ordinary GitHub PR operations, without an Actions UI dispatch or insecure comment trigger.

## Current task state
The latest read-only queue dry run succeeded but reported `Registry-approved ready task found: false`. Therefore do not enable the one-shot request until a registry-approved task is available; otherwise the workflow safely exits before model inference.

## Validation
- Push trigger contract test added.
- Public PR validation/actionlint and zizmor pending.
- Existing Planner fix is validated by private control-plane run #52194013252: 585/585 tests passed on private SHA `acb023469bb90a7e4a1f375e30c07a4fcc57a5b8`.
