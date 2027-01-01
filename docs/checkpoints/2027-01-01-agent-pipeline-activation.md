# Agent pipeline activation checkpoint — 2027-01-01

## Findings
- The three repository Actions variables were confirmed by the repository owner as `true`: `HUMSHRI_ZERO_COST_CONFIRMED`, `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED`, and `HUMSHRI_AGENT_PIPELINE_ENABLED`.
- The private agent workflow was inert because `tools/ci/public-agent-pipeline-request.json` had `execute: false`.
- Exact pinned source: `2bf80c4dc3817233c87cc83bd1dec63afc34a657`; approved application baseline: `99119ac4d13f13afc7cb0933f6337ff72c625dc2`.
- Read-only queue dry run #200 (run `53156964381`) completed successfully but found no eligible task.
- Canonical registry has only HUM-047 as ready. HUM-045, HUM-046, HUM-048 remain triage without task manifests.
- HUM-047 is held by open draft PR #362 in lease phase `PR_OPEN`. Do not clear/steal this lease or merge the incomplete PR; physical-device acceptance remains pending.
- The production workflow selects a task before Project gate, lease, Cloudflare Planner, Developer, Android build, or publication. An empty queue exits before those stages.

## Changes
1. Enabled `tools/ci/public-agent-pipeline-request.json` with `execute: true` after owner-confirmed approval of the three repository variables.
2. Synchronized the disabled isolated infrastructure Planner request source pin to the exact current private source SHA. Kept `enabled: false` and `zero_cost_confirmed: false`.

## Validation
- Production agent workflow run `53179859806`: success.
- Credential-presence check: success; required secrets are present.
- Exact source/baseline validation attestation: success.
- Exact private source and application baseline checkouts: success.
- Canonical task queue selection: completed; no task selected. Project Ready, lease acquisition, Cloudflare Planner, Developer, candidate build/tests, Reviewer, attestation, and Draft PR publication all skipped. No model inference or app source writes occurred.
- Follow-up isolated Planner request run `53179983856` exposed a control-plane coupling bug: its validator unconditionally requires the main pipeline request to have `execute: false`, even when the isolated Planner request itself is disabled. The Planner did not run. Fix this condition so mutual exclusion is enforced only when the isolated Planner is enabled, then rerun the disabled-request validation.

## Safety boundary
- No Humshri application source changes.
- No canonical task registry or lease changes.
- No PR merge/close and no physical-test claims.
- Production pipeline is enabled, but it cannot perform work until a registry-approved task becomes eligible. HUM-047 remains blocked by its existing PR_OPEN lease; the other tasks need triage/manifests.
- Do not bypass eligibility, lease, Project Ready, source validation, cost, or physical-device gates.
