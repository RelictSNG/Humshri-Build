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
- Initial successful Actions run: **#7**, ID `52000790018` (128 private + 12 public tests). Expanded successful Actions run: **#10**, ID `52001078096`.
- Tested public workflow commit: `65458e5f243337f393928fd4f9dfdc91347f2fce`.
- Exact private source SHA: `4f2206bb9616b5bade9c53e37d7ddae0c2155d14`.
- Expanded private runtime tests: **250 passed** across 24 modules.
- Public workflow contract tests: **12 passed**.
- Fixture report: `AUTOMATION_FIXTURE_RESULT=success`, `AUTOMATION_FIXTURE_TESTS=128`.
- Network disabled; no secrets mounted; no real model calls; no real GitHub writes; simulated Draft PR only; no Android build; no APK.
- All fixture workflow steps passed, including source identity, fake-adapter guard, test execution, binary absence check, and metadata-only artifact upload.
- Expanded fixture artifact: `Humshri-Automation-Fixture-10`, artifact ID `17931949505`, 553 bytes, SHA-256 `3928619036e640ccb662595e932ed7778da808f1bf072e9e8ceb3659871ee95f`.
- The source read token was successfully used by Actions to check out the private repository. No other private write or model credentials were used.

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

## Additional privacy correction in progress

The Gemini Free Tier Reviewer was removed from the private automation branch before any live request. Google marks Gemini API Free Tier content as used to improve its products, so private candidate diffs must not be sent there. The replacement is Cloudflare Workers AI `@cf/zai-org/glm-4.7-flash`, separate from the IBM Granite Planner/Developer model, with JSON mode, `store=false`, 1,024-token cap, and Cloudflare-documented Zero Data Retention. This private branch is currently being validated by the same offline fixture; no live inference is permitted until the owner verifies Workers Free and the 10,000-Neuron daily allocation.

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
