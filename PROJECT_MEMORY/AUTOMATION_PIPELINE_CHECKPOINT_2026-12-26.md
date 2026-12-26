# Automation pipeline checkpoint — 2026-12-26

## Scope lock
This branch is automation/control-plane only. Android application source, Android builds, APK generation/publication, product branches, and device tests are out of scope and must remain untouched until the autonomous automation pipeline is accepted.

## Baseline
- Public execution repository: `RelictSNG/Humshri-Build`
- Private source repository: `RelictSNG/Humshri-GPT` (must remain private)
- Public main before this work: `64705aa8a052f1dcc94fd3c19d851286319e8844`
- Private control-plane source currently referenced by public pipeline: `78dfb6fa77bdc6b4fb071ea2ba9198ef62e470f2`
- App baseline referenced by current pipeline: `4712bbd80acf6c15416ff328376a3b089053d78e` (`ci/humshri-0045-baseline`)
- Working branch: `automation/synthetic-lifecycle-20261226`

## Confirmed findings
1. `.github/workflows/public-agent-pipeline.yml` has the ordered stages queue → Planner → durable lease → Developer → candidate bundle → lease renewals → candidate tests → independent Reviewer → Attestor → private Draft PR Publisher.
2. The workflow currently installs JDK 17 and Android SDK 37 and runs exact candidate Android unit tests. It has no explicit synthetic-only lifecycle mode that structurally prevents Android SDK/Gradle/APK work.
3. The workflow is gated by repository/ref and two vars, `HUMSHRI_ZERO_COST_CONFIRMED` and `HUMSHRI_AGENT_PIPELINE_ENABLED`; do not enable them during this work.
4. The live provider credentials and private write token were not verified as configured. No live model or private write stage may be started.
5. The private runtime contains bounded Planner/Developer/Reviewer, CAS issue leases, candidate patch validation, exact run_id/run_attempt evidence binding, attestor, and Draft-only publisher modules. These require deeper fixture-level validation.
6. Existing public validation tests explicitly assert Android candidate test stages; they do not prove an Android-free end-to-end automation fixture.
7. Public main includes an APK publication workflow change from PR #52. Do not trigger it or produce a new APK.

## Prior evidence (not evidence of full agent execution)
- Control-plane validation run #40: 527/527 tests passed against the previously pinned source/baseline.
- Queue dry-run #12: exact metadata attestation and queue read passed; queue had zero eligible tasks. No model, lease mutation, candidate, review, attestation, or publication ran.
- These results prove control-plane tests and queue read only.

## Required completion
Implement a separate, fail-closed synthetic automation lifecycle using deterministic fake providers and a docs-only fixture. It must be impossible for that mode to:
- invoke Gradle, `gradlew`, Android SDK setup, APK build/sign/publish;
- modify application source or the application baseline;
- use real Cloudflare/Gemini calls or private write credentials;
- publish a real private PR or merge anything.

The fixture should exercise the orchestration state machine and evidence lineage through queue/intake, Planner, lease semantics, Developer candidate generation, isolated non-Android validation, independent Reviewer stub, Attestor, and a simulated Draft PR publisher. A simulated publisher must not call GitHub write APIs.

## Acceptance checks
- Static fail-closed contract tests prove synthetic mode cannot reach Android or real provider/write adapters.
- Deterministic offline tests exercise success, rejection, malformed evidence, mismatched run_id/run_attempt, stale lease, duplicate task/retry, and interrupted-run recovery.
- Evidence binds exact fixture/task fingerprint, base SHA, patch digest, test digest, review digest, run_id, and run_attempt.
- Only a simulated Draft PR record is emitted; no real PR is created.
- Workflow run summary exposes safe stage/status metadata only.
- Private source remains private; no candidate content or secrets appear in public artifacts/logs.
- No automatic merge.
- No app build or APK artifact is created.

## Current status
- [x] Public baseline refreshed.
- [x] Workflow audit confirms Android SDK/JDK/test path is in the live workflow.
- [x] Working branch created.
- [ ] Runtime helper and failure/recovery audit complete.
- [ ] Synthetic fixture implementation.
- [ ] Offline acceptance suite.
- [ ] Workflow integration and static isolation tests.
- [ ] Draft PR for review.
- [ ] End-to-end synthetic Actions run verified.

## Next
Continue on this branch. Before any further mutation, re-check latest public main and private control-plane source SHA. Keep all app/build workflows untriggered. Do not enable live agents until user has verified $0 provider quotas and credentials and the synthetic pipeline is accepted.
