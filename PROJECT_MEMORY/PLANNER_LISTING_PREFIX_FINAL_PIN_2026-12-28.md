# Planner listing-prefix final source pin — 2026-12-28

Private follow-up PR #199 merged:
- private main SHA: `52410bc8279174fda65e9479c55804e1577ead9f`
- production comparison fix remains in private main;
- all three stale test doubles now return the broker/executor's canonical trailing-slash prefix.
- run #52193389928 previously ran 585 tests and exposed two stale fixtures; this follow-up corrects them.

This public sync branch advances every canonical pin from `4c4105e02cc0ff635532d7c50d4c38365211c915` to `52410bc8279174fda65e9479c55804e1577ead9f` in:
- `tools/ci/public-agent-pipeline-request.json`
- `tools/ci/planner-only-preflight-request.json`
- `tools/ci/public-queue-dry-run-request.json`
- `.github/workflows/manual-agent-no-write-preflight.yml`
- `tools/ci/control-plane-validation-request.json`

Planner-only preflight remains disabled. Public PR validation and full private control-plane validation are pending on the new exact SHA. No inference, lease, Developer/Reviewer, private writes, Android build, or device test.
