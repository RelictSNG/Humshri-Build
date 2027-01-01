# Humshri autonomous agent scheduler checkpoint — 2027-01-01

## Problem
The production agent workflow was enabled, but its triggers were only `workflow_dispatch` and a push to `tools/ci/public-agent-pipeline-request.json`. New eligible tasks in the private `Humshri-GPT` repository do not automatically generate a push in the public control-plane repository, so the pipeline would remain idle until manually dispatched or the request file was touched.

## Change
Add a scheduled poll every 15 minutes (UTC) to `.github/workflows/public-agent-pipeline.yml`, and allow the agent job's existing gate to accept the `schedule` event.

## Safety
- Keep `github.repository == 'RelictSNG/Humshri-Build'` and `github.ref == 'refs/heads/main'`.
- Preserve all three repository variable gates and `execute: true`.
- Preserve exact private source/baseline pin checks.
- Preserve read-only queue selection, Project Ready, task-bound lease, no duplicate PR, and physical-device acceptance gates.
- Preserve global concurrency `humshri-agent-global` with `cancel-in-progress: false`.
- Empty queue must skip Project Ready, lease, Cloudflare Planner, Developer, build, Reviewer, Attestor and publication. No inference on empty queue.
- Scheduled runs use standard GitHub-hosted runners in the public repository; no paid runner.
- No application source or task registry changes.

## Validation
The previously enabled production workflow run `53179859806` passed all pre-queue checks and exited successfully with no eligible task. The schedule trigger must be statically audited and its first scheduled execution observed before claiming scheduled autonomy is confirmed.


## Test-contract finding
The offline fixture was triggered by the workflow change and failed in its static contract test because `tools/ci/test_public_agent_pipeline.py` explicitly asserted that the live pipeline must not contain a schedule. This is an obsolete guard, not a runtime safety failure. Update that test to require the new 15-minute schedule and allow the `schedule` event only in the already-gated agent job. Re-run the offline fixture and security audit before treating scheduled autonomy as validated.
