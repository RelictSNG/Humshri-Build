# Self-service Planner push trigger no-op test — 2026-12-28

The secure path-scoped push trigger is merged in PR #189. This branch changes only `tools/ci/planner-only-preflight-request.json` and deliberately leaves `enabled: false`. Merging it should invoke the workflow through the new path filter, then stop at the intent gate before private checkout, queue selection, or model inference.

Pinned source SHA: `acb023469bb90a7e4a1f375e30c07a4fcc57a5b8`.
Request ID: `planner-only-2026-12-28-self-trigger-noop`.
This is a trigger-mechanics test only, not a Planner inference run.
