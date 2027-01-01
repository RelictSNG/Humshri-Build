# Humshri autonomous agent scheduler checkpoint — 2027-01-01

## Problem and repair
The production agent workflow previously triggered only on manual dispatch or a push to the public request file. Changes to private task eligibility do not cause a push in the public control-plane repository, so autonomous queue polling was missing.

Added a scheduled queue poll every 15 minutes at UTC minutes 07, 22, 37, and 52 in `.github/workflows/public-agent-pipeline.yml`. The agent job now accepts the `schedule` event while preserving all existing gates:
- repository must be `RelictSNG/Humshri-Build`;
- ref must be `main`;
- `execute: true`;
- `HUMSHRI_ZERO_COST_CONFIRMED`, `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED`, and `HUMSHRI_AGENT_PIPELINE_ENABLED` must all be `true`;
- exact private source/baseline pins and validation attestation;
- canonical queue selection, Project Ready, task-bound lease, and all downstream stage gates;
- global concurrency `humshri-agent-global`, `cancel-in-progress: false`.

## Test correction
The first offline fixture run after adding the schedule failed because `tools/ci/test_public_agent_pipeline.py` contained an obsolete assertion forbidding any `schedule` trigger. Updated the contract test to require the 15-minute cron and permit `schedule` only in the already-gated agent event condition.

The corrected fixture run [#53181408683](https://github.com/RelictSNG/Humshri-Build/actions/runs/53181408683) passed:
- fixture request/static isolation contract;
- exact private source checkout and identity;
- synthetic adapter validation;
- Android smoke exclusion;
- isolated networkless automation lifecycle suite;
- no application binaries created;
- metadata-only attestation.

Related checks passed:
- zizmor [#53181408576](https://github.com/RelictSNG/Humshri-Build/actions/runs/53181408576);
- Repository Guardian [#53181408604](https://github.com/RelictSNG/Humshri-Build/actions/runs/53181408604);
- OpenSSF Scorecard [#53181408605](https://github.com/RelictSNG/Humshri-Build/actions/runs/53181408605);
- lease finalizer observer [#53181408572](https://github.com/RelictSNG/Humshri-Build/actions/runs/53181408572);
- Gradle dependency submission [#53181407184](https://github.com/RelictSNG/Humshri-Build/actions/runs/53181407184).

## Safety and current state
- No Humshri application source, task registry, lease, or PR was modified.
- No Cloudflare inference was invoked by any validation or pipeline run.
- Empty queue still exits before Project Ready, lease, Planner, Developer, build/tests, Reviewer, Attestor, and publication.
- Production run [#53179859806](https://github.com/RelictSNG/Humshri-Build/actions/runs/53179859806) passed pre-queue checks and found no eligible task.
- Queue remains blocked by HUM-047's existing PR_OPEN lease / draft PR #362. HUM-045, HUM-046, and HUM-048 remain triage without task manifests; HUM-045 also has open PR #117 awaiting physical acceptance.
- The schedule was added and statically validated, but the first scheduled invocation was not yet visible by 18:37 UTC. Check the next scheduled tick at 18:52 UTC before claiming scheduler runtime verification.
- Preserve the $0-only rule. GitHub standard runners in the public repository are free; Cloudflare preflight verified credentials/model schemas with zero inference. Billing mode and remaining daily neuron allocation were not independently checked.
