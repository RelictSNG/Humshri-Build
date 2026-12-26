# POST-CHANGE CHECKPOINT — public-only single-runner agent orchestration

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Branch: agent/public-only-orchestration-20261226
PR: #51 — https://github.com/RelictSNG/Humshri-Build/pull/51
Exact branch head: b81712f03cd581fcfaea94ec07e0b85f7cf66568
Base: main @ 9ec8a5aa1ac81c9b2be9d7a8b7e42be236ca8eb3
Private process source pinned by request: RelictSNG/Humshri-GPT @ 0792500689b1f795c51849ad07fd7b8f08062797
Private source validation: run #38 / 51984946868, public workflow commit 9ec8a5aa1ac81c9b2be9d7a8b7e42be236ca8eb3
Application baseline: ci/humshri-0045-baseline @ 4712bbd80acf6c15416ff328376a3b089053d78e
Application version: 0.002.0045 / versionCode 48

## Delivered in PR #51

- Added `.github/workflows/public-agent-pipeline.yml`: public-main-only, schedule/workflow_dispatch, one global concurrency group, one task per run, and two activation gates (`HUMSHRI_ZERO_COST_CONFIRMED=true`, `HUMSHRI_AGENT_PIPELINE_ENABLED=true`).
- Added `tools/ci/public-agent-pipeline-request.json`: exact private process SHA, exact 0045 baseline SHA, and successful metadata-only validation run/artifact identity.
- Workflow verifies run ID, workflow path/event/conclusion/branch/SHA/repository, downloads only the metadata-only control-plane attestation, and verifies exact source/baseline hashes plus 500+ successful offline tests before private source credentials are exposed.
- Checks out exact private source and baseline with `HUMSHRI_SOURCE_READ_TOKEN`; preserves actual public `GITHUB_REPOSITORY` and `GITHUB_REF`; uses `HUMSHRI_TARGET_REPOSITORY` for the private API target.
- Executes the full sequential pipeline in one ephemeral public runner workspace: queue → planner → lease → Developer → candidate bundle → lease renew → Android SDK/JDK → lease renew → candidate preparation/dependency resolution → networkless candidate tests → lease renew → Gemini Reviewer → Attestor → private Draft PR Publisher.
- No candidate patch, plan, private issue metadata, test evidence, review evidence, private summary or raw Gradle log is uploaded as a public artifact. The only artifact downloaded is the pre-existing metadata-only validation attestation.
- All private outputs/summaries/logs are under a mode-0700 directory in `RUNNER_TEMP`; public Actions outputs contain only pinned request metadata and boolean stage gates.
- Provider credentials are step-scoped: Cloudflare only Planner/Developer; Gemini only Reviewer; private write token only lease acquisition/renewals, Attestor and Publisher; candidate test container receives no credentials.
- Candidate code is prepared on the host without execution, then run in a pinned Gradle container with `--network none`, read-only source/cache mounts, dropped capabilities, no-new-privileges, resource limits and no Docker socket.
- Lease timing is bounded: initial 15-minute lease covers Developer/bundle; renew before SDK setup to 45 minutes; renew again after SDK setup; candidate preparation/test limits are 20+20 minutes; renew before review.
- No issue selector input, no automatic label bootstrap, no auto-merge, no APK promotion.

## Validation

All required PR checks passed for code revision `5b55fe166cc5457981a9b0febafcb1bd404483f4` and documentation-only follow-up PR head `df5151984cfedf2428e84397e98bb0d965892827`:
- Android/workflow contract validation: success; 14 Python contract tests passed.
- Ruby YAML parse: all public workflows passed.
- actionlint 1.7.12: public queue, scheduled private control-plane validation, and new agent pipeline passed.
- zizmor 1.31.1: workflow security audit passed.
- Dependency Review: success.
- Automatic Gradle dependency submission: success.
- Exact-source read-only queue dry run #9 passed separately (run ID `51987545674`), as detailed above.

## Important corrections made during review

1. Initial zizmor run flagged two unsafe shell template interpolations. Moved the values into step environment variables; subsequent zizmor runs passed.
2. actionlint caught references to a later step's output. Reordered conditions to use only earlier step outputs; subsequent actionlint passed.
3. ShellCheck caught SC2155 export/command-substitution patterns. Split assignment/export and replaced fragile Python command substitutions with local sed extraction.
4. A lease timing review found that renewing only after SDK setup could let the initial 15-minute lease expire. Added two bounded renewals, one before environment setup and one immediately before candidate preparation/tests.
5. Added boolean-only step outputs so secrets are not injected into Planner/Developer/lease/review stages when the upstream task/approval gate is false.

## Not activated / not proven

- PR #51 was marked ready and squash-merged into public `main`: merge commit `e9fe7eb67583cb30991ab63aa20480c0e409d6ac`.
- The new agent workflow is present on main, but it has not been dispatched; no live agent, Cloudflare inference, Gemini inference, lease mutation, candidate generation, Attestor, Draft PR creation or APK build was run.
- The scheduled read-only control-plane validation now refreshes metadata attestations daily; its first scheduled execution after merge has not yet been observed.
- No task is registry-approved as ready; public queue dry-run #9 confirmed the canonical queue is empty.
- This work did not set `HUMSHRI_ZERO_COST_CONFIRMED` or `HUMSHRI_AGENT_PIPELINE_ENABLED`; activation remains an explicit owner action.
- `HUMSHRI_PRIVATE_WRITE_TOKEN` and `GEMINI_API_KEY` were not configured by this work and are not assumed present in Humshri-Build. The existing read-only source token is configured and verified.
- Cloudflare account-level free/billing status and Gemini project quota must be verified by the owner before enabling.
- This is static/workflow/synthetic validation plus a live read-only queue check, not a live end-to-end agent run.
- No Android app source, version, APK or physical-device behavior changed.

## Next safe actions

1. Observe the first scheduled read-only validation run after merge and confirm a fresh metadata artifact is produced.
2. Keep the two activation variables unset until public-repository secrets, $0 account/quota conditions and the private write token are verified.
3. Approve a canonical registry task (status/priority/target_build/opt-in) only after explicit user decision.
4. A live disposable Draft PR remains a separate acceptance gate; do not activate automatically.

## Rollback

Close/revert PR #51 if any trust-boundary issue is found. The existing public validation, queue dry-run, Android build and smoke workflows are unchanged. No private source/app state has been modified by this public orchestration work.


## Checkpoint commit provenance

- Workflow and test code validated at `5b55fe166cc5457981a9b0febafcb1bd404483f4`.
- PR #51 squash-merged at `e9fe7eb67583cb30991ab63aa20480c0e409d6ac`.
- Checkpoint was first added in documentation-only commit `3018599fb658d00053c6017b4872ebe9b0e0e38e`, then updated with the final queue/merge evidence on main.


## Renewable attestation and exact-source queue dry run

- The static validation-run pin was replaced with dynamic resolution of the latest successful `private-control-plane-validation.yml` run on public main, accepting only `push` or `schedule`, completed/successful, exact workflow path, public repository and main branch.
- The resolver requires a run created within 48 hours and an unexpired metadata artifact. The validation workflow now refreshes the attestation daily at 02:31 UTC using the exact `control-plane-validation-request.json` source/baseline pins.
- If no fresh successful artifact exists, or its report does not match the exact private source and baseline, the agent workflow stops before private source/model/write credentials are exposed.
- The scheduled validation workflow is read-only: it uses the existing private source read token, performs offline secret-free tests and publishes only the metadata-only attestation.
- Public read-only queue dry-run updated on main to the same exact process source `0792500689b1f795c51849ad07fd7b8f08062797`, baseline `4712bbd80acf6c15416ff328376a3b089053d78e`, and validation run #38.
- Public queue dry-run run #9 / ID `51987545674` succeeded:
  - Exact validation attestation accepted.
  - Exact private process SHA checked out; checkout credentials not persisted.
  - Central public-runner identity guard passed.
  - Canonical task registry and private issue queue read succeeded.
  - `Registry-approved ready task found: false`.
  - No lease, agent state, model, candidate, review, attestation or publication action ran.
  - URL: https://github.com/RelictSNG/Humshri-Build/actions/runs/51987545674

## Final validated code revision

- Workflow and test code revision: `5b55fe166cc5457981a9b0febafcb1bd404483f4`.
- PR checks for that exact code revision: Android/workflow contract validation success (14 tests, YAML parsing, actionlint including the scheduled validation workflow); zizmor success; Dependency Review success; Gradle dependency submission success.
- This checkpoint is documentation-only and does not change the tested workflow logic.
- The public pipeline itself remains undispatched. Zero-cost and agent-enable variables remain unset/false; Gemini/private-write credentials are not assumed present; task registry has no ready task.


## Clean private process consolidation — final state

- Private clean PR #125 merged to Humshri-GPT main as `78dfb6fa77bdc6b4fb071ea2ba9198ef62e470f2`.
- Its exact one-commit source tree is retained at `maintenance/clean-process-reorg-20261226` @ `e7a82786dc6b0f8b980605f33af169957ce45837`.
- Historical private PR #122 was closed as superseded; its branch/checkpoint history was retained.
- Public control-plane validation request, queue dry-run request and agent-pipeline source request now pin the clean source branch/SHA.
- Public validation run #39 / ID `51988502590`: 527/527 tests passed against exact clean source and unchanged 0.002.0045 baseline, with no secrets and network disabled.
- Public queue dry-run #11 / ID `51988694322`: exact validation attestation accepted, private source checkout and credential hygiene passed, central runner identity passed, canonical queue returned no ready task; no model, lease, write, candidate, review, attestation or publication action ran.
- No live agent pipeline was dispatched. The first daily scheduled validation refresh after merge remains pending observation.
- No Android app source, version, APK or physical-device behavior changed.


## Canonical private main pin — final correction

The clean PR #125 merge is now the canonical source, so the public validation, queue and agent workflows no longer depend on a maintenance branch name.

- Public agent request source_ref: `main`.
- Exact source SHA: `78dfb6fa77bdc6b4fb071ea2ba9198ef62e470f2` (private Humshri-GPT main merge commit).
- Exact app baseline remains `4712bbd80acf6c15416ff328376a3b089053d78e`.
- Public validation run #40 / ID `51989221779`: 527/527 tests passed, exact private main source and baseline verified, no secrets and network disabled.
- Public queue dry-run #12 / ID `51989330335`: exact attestation accepted, private main checkout verified, no credentials persisted, public runner identity passed, canonical queue returned no ready task; no model, lease, write, candidate, review, attestation or publication action ran.
- The retained clean review branch `maintenance/clean-process-reorg-20261226` @ `e7a82786dc6b0f8b980605f33af169957ce45837` is historical only; public workflows now pin the merged private main commit.
