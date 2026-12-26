# Automation pipeline checkpoint — 2026-12-26

## Scope lock
Automation/control-plane only. Android application source, Android builds, APK generation/publication, product branches, and device tests remain frozen until the autonomous automation pipeline is accepted.

## Repositories and exact revisions
- Public execution repository: `RelictSNG/Humshri-Build`
- Private source repository: `RelictSNG/Humshri-GPT` (remains private)
- Public main baseline before this branch: `64705aa8a052f1dcc94fd3c19d851286319e8844`
- Working branch: `automation/synthetic-lifecycle-20261226`
- Latest branch commit at checkpoint update: `b87745e7e6047304e384121c9269ceecffda8135`
- Private control-plane source tested: `4f2206bb9616b5bade9c53e37d7ddae0c2155d14`
- Synthetic test base used by the private E2E fixture: ref `ci/humshri-0045-baseline`, SHA `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa` (fixture-only sentinel; NOT the real app baseline SHA).

## Implemented on the working branch
1. Added `.github/workflows/automation-fixture.yml`:
   - Runs on pushes to `main` and the automation branch when fixture files change; also supports manual dispatch.
   - Checks out the private source at an exact SHA using only `HUMSHRI_SOURCE_READ_TOKEN`, with persisted credentials disabled.
   - Runs a pinned Python container with network disabled, read-only filesystem, no secrets, dropped capabilities, and resource limits.
   - Executes the offline agent lifecycle and contract suites.
   - Publishes only a metadata JSON attestation; private logs remain in runner temp and are not uploaded.
   - Fails closed if private checkout is missing or application binaries are present.
   - Has no Gradle/Android SDK/JDK setup, model credentials, private write token, or real GitHub write action.
2. Added `tools/ci/automation-fixture-request.json` pinning the private source SHA and exact deterministic test suite.
3. Added a public live-pipeline activation gate:
   `vars.HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED == 'true'`
   This is in addition to the existing zero-cost and pipeline-enabled gates.
4. Extended `tools/ci/test_public_agent_pipeline.py` with assertions for the new activation gate and fixture isolation.

## Verified end-to-end fixture result
- Initial selected-suite runs: #7 (`52000790018`, 128 private + 12 public tests), #10 (`52001078096`, 250 private + 12 public tests), #20 (`52002507329`, 258 private + 12 public tests).
- **Full private-CI-equivalent run #26 / `52002979907` succeeded** against source `3f459741a1099896a148301ceb2306de618a5188`: 527/527 private tests.
- **Latest full private-CI-equivalent run #27 / `52003364012` succeeded** against private source `4de0e14917560fe595c0ce15e210264df02cdd19`, based on private main `4f2206bb9616b5bade9c53e37d7ddae0c2155d14`.
- Run #27: `compileall` passed, `tools/validate_project_state.py` passed, **528/528 private Python tests passed**, 12/12 public workflow contract tests passed.
- Exact private PR path classifier returned `ANDROID_SMOKE_REQUIRED=false` inside a networkless, read-only container. No Android smoke job, Android build, or APK was invoked.
- Fixture report: `AUTOMATION_FIXTURE_RESULT=success`, `AUTOMATION_FIXTURE_TESTS=528`, no failed tests.
- Network disabled; no secrets mounted in test container; no live model calls; no real GitHub writes; simulated Draft PR only.
- Artifact: `Humshri-Automation-Fixture-27`, ID `17933461410`, 577 bytes, SHA-256 `d5fe596da8a6dd3a2f02c72b251f33175a1f188db448fd9067de7f9526a394a0`.
- Public workflow commit tested: `1d78ea792ba2d2380f3e186474e6f6dd866c1c22`.
- The private PR's own Actions jobs report `runner_id=0` and no steps (private runner allocation unavailable); the full equivalent suite and exact path classifier were instead run successfully on the public runner.

- Private automation PR #130 merged successfully to private main as commit `ccbf3a496a7d50f01bfde28c643464f42ad15cec`.
- Post-merge fixture run #28 / `52003557004` re-tested that exact private main commit: **528/528 tests passed**, 12 public contract tests passed, and `ANDROID_SMOKE_REQUIRED=false`.
- Post-merge artifact ID `17933264449`, 576 bytes, SHA-256 `d9f2ff5d858e14015ce84d500e8520493d09266387d5e19fa6b2a047e5801674`.

- The source read token was successfully used for private checkout. No private write or model credentials were used.

## Failure history / corrections
- Early fixture attempts failed closed before private checkout due to a self-matching static forbidden-token check; the check was corrected.
- A later attempt exposed an incorrectly escaped newline in the SHA output, causing checkout to receive a malformed ref. The output was corrected and the exact-SHA checkout passed.
- The final binary guard was strengthened to fail if the private checkout directory is absent; the subsequent run #7 passed.
- No Android build was invoked during any fixture attempt.

## Existing pipeline behavior confirmed by source review
- Public live pipeline stages are ordered: canonical queue → Planner → durable lease → Developer → candidate bundle → lease renewals → candidate tests → independent Reviewer → Attestor → private Draft PR Publisher.
- The private lease is a GitHub Contents compare-and-swap record, bound to issue fingerprint, run ID and run attempt.
- Lease manager supports bounded renewal, ordered state transitions, FAILED state, stale-owner fencing, and higher-attempt recovery. Tests cover expired lease, unchanged fingerprint blocking, higher manual attempt recovery, and idempotent publication.
- The current live workflow does not automatically retry unchanged failed tasks; manual rerun with a higher attempt or an issue/baseline change is required.
- The private E2E test uses deterministic fake Developer/Reviewer/GitHub/lease adapters. It exercises proposal → candidate manifest → evidence validation → lease transitions → simulated Draft PR → idempotent retry, plus negative paths.
- The E2E test is an offline integration test of the runtime components, not proof of real provider calls or a real PR write.

## Reviewer privacy correction implemented

The Gemini Free Tier Reviewer client and tests were removed before any live request because Google marks Free Tier content as used to improve its products. Reviewer now uses Cloudflare Workers AI `@cf/zai-org/glm-4.7-flash`, separate from the IBM Granite Planner/Developer model, with JSON mode, `store=false`, 1,024-token cap, and Cloudflare-documented Zero Data Retention. The private implementation branch `automation/cloudflare-reviewer-20261226` passed the 258-test fixture above. Cloudflare account plan/quota and live API permissions remain unverified; no live inference is permitted until the owner confirms Workers Free and the 10,000-Neuron daily allocation.

The old private issue/schedule orchestrator is archived outside `.github/workflows`; the public runner is the sole active orchestrator. Android smoke is now scoped to explicit candidate-build/patcher files, so reviewer/planner/lease/attestor changes do not invoke Android smoke.


## Activation remains intentionally blocked
Do not enable live agents yet.
- `HUMSHRI_ZERO_COST_CONFIRMED`: not verified/set.
- `HUMSHRI_AGENT_PIPELINE_ENABLED`: not verified/set.
- `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED`: intentionally not set until the remaining pipeline review and user acceptance.
- `HUMSHRI_SOURCE_READ_TOKEN`: verified by successful private checkout in runs #7 and #10.
- `HUMSHRI_PRIVATE_WRITE_TOKEN`: not verified/configured.
- `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN`: not verified/configured.
- `GEMINI_API_KEY`: not verified/configured.
- Cloudflare and Gemini $0 quota/billing status must be verified by the account owner. Never request that keys be pasted into chat.
- No live agent stage, private lease mutation, candidate generation, real reviewer call, real attestation write, or real Draft PR publication has run.

## Current status
- [x] Automation-only scope checkpoint recorded.
- [x] Existing public and private agent architecture audited.
- [x] Deterministic offline lifecycle fixture wired into Actions.
- [x] Public activation gate added on the working branch.
- [x] 128 private lifecycle tests passed in networkless container.
- [x] 12 public workflow contract tests passed.
- [x] Metadata-only artifact produced and verified.
- [x] Android build/APK absence confirmed.
- [ ] Final security/static analysis checks for the PR.
- [ ] Merge the accepted automation fixture and activation gate to public main.
- [ ] Verify the fixture runs from public main.
- [ ] Complete remaining orchestration review and durable status docs.
- [ ] Verify free quotas and configure least-privilege model/write credentials.
- [ ] Only after user acceptance, enable live agents and test one synthetic/docs-only task through real private Draft PR publication.

## Next
Continue on this branch. Refresh public main and PR state before further mutations. Do not trigger `private-source-validation.yml`, any APK workflow, Android SDK/Gradle tests, or any app build. Keep all live-agent activation vars unset until $0 quotas and credential scopes are verified.


## Single public execution plane completed

- Private PR #131 merged as `ef7a9f243b0770b9ed3ef0ac186735273f9d2c61`. All 10 legacy private `humshri-agent-*` workflows are now archived outside `.github/workflows`; only public `Humshri-Build` owns active agent orchestration and full-suite validation.
- Fixture run #31 / `52004239414` tested private branch source `c5c58902c5b3771f4e2998ac817b82cb240ba390`: **529/529 private tests + 12 public contract tests passed**, Android smoke classifier false, no network/secrets/live calls/writes/build/APK. Artifact `17932784422`, SHA-256 `586f2151707cdcd39378ef2a4bfef3b8d49cb5e7484588b1f075ee6de3ae3e95`.
- Fixture request now pins private `main` at `ef7a9f243b0770b9ed3ef0ac186735273f9d2c61`; no private feature branch is allowed by the canonical fixture workflow.


- Post-archive private main validation run #32 / `52004363650` tested private main `a83db875a1d398cbe36a3f4f7da5a837b8101d4f` after PR #131: 529/529 private tests + 12 public contract tests passed; Android smoke false; no network, secrets, live calls, writes, Android build or APK. Artifact ID `17934266057`, SHA-256 `fcc01ed4ae0121dab7be4043ae293807adb4858dd7d964c230bff3785a49aa54`.
- Public PR #53 merged as `ca3750ed8ab0a2af5ae88ff3a888feb65d6ce43c`; main fixture run #29 `52003734200` passed against private main `ccbf3a496a7d50f01bfde28c643464f42ad15cec`.
