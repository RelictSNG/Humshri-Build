# Public validation checkpoint — Planner listing-prefix fix — 2026-12-28

Private PR #198 merged to `RelictSNG/Humshri-GPT/main`:
- merge commit: `4c4105e02cc0ff635532d7c50d4c38365211c915`
- confirmed defect: broker returns canonical `list_paths.prefix` with trailing slash; Planner compared against a slash-stripped root and rejected a valid listing.
- code fix and regression fixture are included in the private merge.
- private PR had no automatic validation workflow; this public request pin schedules the existing networkless private control-plane validation when merged.

Public request:
- `tools/ci/control-plane-validation-request.json`
- source ref `main`, exact SHA `4c4105e02cc0ff635532d7c50d4c38365211c915`
- suite: `full-python-agent-and-project-state-tests`
- no Planner inference, lease, Developer/Reviewer, private writes, Android build, or device test.

Status at checkpoint creation: public sync PR/validation pending. Do not treat the fix as test-verified until the workflow completes successfully.
