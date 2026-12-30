# Humshri

**Humshri is an experimental web browser for Android, built with Mozilla GeckoView.**

The project is actively evolving. This repository provides the public source snapshot and downloadable test builds for people who want to explore the project, try it on an Android device, or follow its development.

> **Please note:** Humshri is still experimental. It is not a stable release and is not intended to replace your everyday browser yet. You may encounter bugs, incomplete features, unexpected behavior, or changes between builds. Do not rely on it for critical tasks or sensitive browsing.

## What to expect

- A browser experience powered by Mozilla GeckoView.
- Tab-based browsing.
- Search and website navigation.
- Bookmarks and browsing history stored on the device.
- Download support.
- An evolving interface and configurable browser settings.

Features and compatibility may change as development continues. A successful build does not necessarily mean every feature has been fully tested on physical devices.

## Try the Android test build

A public APK is an experimental candidate, not a stable release.

For the existing **0.002.0046** candidate:

1. Open [Humshri Android emulator smoke](../../actions/workflows/android-emulator-smoke.yml).
2. Select **Run workflow** and enter public build run ID `51866711959`.
3. Wait for the smoke run to finish successfully.
4. Download `Humshri.apk` from the original build run only after the smoke report confirms the same APK checksum.

For future candidates, the Android API 35 emulator smoke check runs inside the public build workflow. The APK artifact is uploaded only after the smoke step succeeds. The separate manual smoke workflow remains available for re-testing older artifacts without rebuilding them.

The smoke test installs the exact signed APK, launches Humshri, checks the home-screen accessibility markers, confirms the process remains alive, and rejects fatal app logs. It does **not** certify YouTube playback, PiP frame cadence, background/lock-screen playback, OEM lifecycle behavior, or performance on a physical phone.

The test build currently targets Android 8.0 (Oreo) and newer. Android may ask you to allow installation from the browser or file manager used to download the APK.

**Build artifacts are temporary** and may expire after a limited period.

## Build status and source

**Application source baseline:** `0.002.0045` (version code 48).

- Latest CI-built candidate: **0.002.0046** (version code **49**).
- Public build run: [#83](https://github.com/RelictSNG/Humshri-Build/actions/runs/51866711959).
- APK SHA-256: `4145887ee0f0c2f37f05ec4f1b54cb39306293e0815c461c748ba4fed3e536e3`.
- APK size: 221,716,846 bytes.
- The exact source revision passed **70/70 JUnit tests** across eight test suites. GeckoView actor/omni patch integrity, package/version, and signing-certificate checks passed.
- Emulator smoke attempt #1 failed during emulator startup because software TCG was not enabled; APK installation and launch did not occur. Candidate 0.002.0046 still requires a successful emulator smoke and POCO X4 GT acceptance.
- Physical-device status: **0.002.0045 was rejected for PiP quality**. Do not interpret CI success as proof that PiP or background playback is fixed.
- YouTube preroll ads are not blocked by this candidate; ad-blocking is a separate unfinished feature.

The public source snapshot is curated from the private development repository. The build artifact includes its exact source revision, unit-test reports, GeckoView patch metadata and APK checksum so test results can be tied to the binary that was produced.

A successful build and emulator smoke test reduce the chance of shipping a broken startup, but they do not guarantee correct behavior on every Android device. Real-device testing remains required for media, PiP, and OEM-specific behavior.

## Technology

- **Platform:** Android
- **Browser engine:** Mozilla GeckoView
- **Language and UI:** Kotlin and Jetpack Compose
- **Build system:** Gradle
- **Automation:** GitHub Actions

## Security

If you discover a security vulnerability, please follow the instructions in [SECURITY.md](SECURITY.md). Avoid posting exploitable vulnerability details in public issues.

## Third-party software

Humshri uses open-source libraries and components. Their notices and applicable licenses are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Those third-party licenses do not automatically apply to Humshri's own source code.

## License

The Humshri application source is publicly visible for inspection, but it is **not currently offered under an open-source license**. Unless a separate written permission is provided, you may not copy, modify, redistribute, or use the Humshri application source as your own project. Third-party components remain subject to their respective licenses.

---

Humshri is an independent experimental project and is not affiliated with or endorsed by Mozilla.


## Source of truth and $0 automation

Humshri uses two repositories with separate responsibilities:

- **Private source and project authority:** [RelictSNG/Humshri-GPT](https://github.com/RelictSNG/Humshri-GPT). Kotlin/Android source of truth, private task registry, engineering decisions and durable recovery records.
- **Public execution and build plane:** this repository, [RelictSNG/Humshri-Build](https://github.com/RelictSNG/Humshri-Build). Public GitHub-hosted runners execute the approved build, validation and automation workflows.

The public automation checks out an exact, pinned private commit SHA using a read-only source token. It must not infer the source revision from a moving branch during a run. The production agent-pipeline and control-plane validation requests must refer to the same exact private source SHA. The queue dry-run request must reference a successful validation artifact for its own exact source SHA; while a new source validation is pending, it retains the last successful source/artifact pair. The offline automation fixture is intentionally separate and uses a synthetic source SHA.

**Current synchronization target (2026-12-30):** canonical private production source is `RelictSNG/Humshri-GPT@main` at `b9a700e3eb5be87e7a2c4b76c30c09fb01d0e217`, including Lease v2 identity, CAS-backed grant consumption, Attestor and Publisher transitions, immutable PR head-SHA reconciliation, index-first lease acquisition, scheduled failed-workflow reconciliation, PR-state handoff, safe stage diagnostics and the corrected Actions Summary writer. Approved application baseline remains `ci/humshri-0045-baseline` at `4791a28af9ef476d3ef1875c982ab3b8f52727ed`. Trusted exact-source validation run [#423](https://github.com/RelictSNG/Humshri-Build/actions/runs/52750659433) passed 789 tests for private source `3855b9112bc4bfa9b29bb75b31cc7af1a7315940`; `PROJECT_STATE_VALID=1 schema=2`, baseline `4791a28af9ef476d3ef1875c982ab3b8f52727ed`, network disabled and no secrets mounted. This is the exact PR head later merged as private main `2c24199...`; exact-main revalidation is pending. The first scheduled finalizer run #52737709806 failed after source checkout; source inspection found an invalid Summary newline argument, now fixed and regression-tested. A later scheduled run must confirm the fix and report only safe stage counts. Production remains disabled (`execute: false`); no agent job, model inference, lease acquisition or Project mutation is enabled. The one-shot validation request, production request, disabled Planner request and manual no-write preflight pin are being synchronized to the same canonical SHA. The read-only queue dry-run request remains on its prior successful source/artifact pair until a matching current-source attestation is available.

The activation controls are independent and must be checked at run time; historical confirmation of a repository variable is not proof that every current gate is open. At this checkpoint, the production request is `execute: false`, the Planner-only request is `enabled: false`, and the recorded zero-cost confirmation gate remains false. Therefore no current run is authorized to perform model inference, acquire a lease, mutate Projects, or execute the agent pipeline. Exact-current-main offline fixture acceptance is recorded in `PROJECT_MEMORY/OFFLINE_FIXTURE_ACCEPTANCE_EVIDENCE_2026-12-28.md` (run #60, 606/606 tests, all isolation checks passed), but technical fixture acceptance does not itself authorize live inference or change the maintainer-controlled activation variables. No secret, billing setting or activation variable is changed by a source-pin update.

The $0 policy excludes paid runners, paid API overages, paid fallbacks and self-hosted runner infrastructure. Public GitHub-hosted runners are used for eligible workflows; private GitHub Actions is not the active agent execution plane. Workflow success proves only the checks actually run: emulator startup is not physical-device acceptance, and offline fixtures do not prove live model inference or real Draft PR publication.


**Agent infrastructure checkpoint (2026-12-28):** private PR #238 added a separate infrastructure task contract (`agent-infra-task` + `ai-ready-infra`) with an exact source-SHA pin, independent retry fingerprint, and strict allowlists for agent runtime/protocol, their tests, `tools/ci/`, and project memory. Android, Gradle, build, release and workflow paths are rejected. Exact-source networkless control-plane validation run [#255](https://github.com/RelictSNG/Humshri-Build/actions/runs/52378367931) passed **614/614 tests**, `PROJECT_STATE_VALID=1`, workflow-contract checks and credential cleanup. This is a foundation only: no model inference, lease, Developer, Reviewer, Publisher or full pipeline activation occurred. The Planner-only request remains disabled.


## Automation status (2026-12-30, Lease v2 finalizer diagnostics fixed; exact PR-head validation passed; canonical-main revalidation pending; queue #62 remains historical)

- Private source pin: `RelictSNG/Humshri-GPT@b9a700e3eb5be87e7a2c4b76c30c09fb01d0e217`; approved application baseline: `4791a28af9ef476d3ef1875c982ab3b8f52727ed`.
- Trusted exact-source validation #423 passed 789/789 tests for the exact merged PR source; canonical-main revalidation is pending.
- Read-only queue dry-run #62 (run [#52536899390](https://github.com/RelictSNG/Humshri-Build/actions/runs/52536899390)) completed successfully, verified the exact validation attestation and private source, and found one registry-approved ready task. It performed no lease acquisition, agent-state write, model inference, candidate/review/attestation/publication, or Project mutation.
- Guardian, Zizmor and Scorecard must pass on Build main after source-pin synchronization.
- Project projection run `52593047583` verified the canonical card and initialized its previously missing Lifecycle to `Backlog`; the one-shot request was restored to `enabled: false` and the restore-triggered run skipped writes.
- Production execution remains disabled (`execute: false`); Planner-only and infrastructure Planner requests remain disabled (`enabled: false`). No current agent or model run is authorized.
- No Android build was run. Latest public APK candidate remains 0.002.0046; its emulator smoke failed before install/launch and POCO X4 GT acceptance remains pending. This queue/control-plane work does not change its device-test status.

## Live agent execution checkpoint (2026-12-29)

- Full pipeline run [#19](https://github.com/RelictSNG/Humshri-Build/actions/runs/52419852093) selected HUM-047, Planner returned READY, lease was acquired, Developer produced and packaged a candidate, but the isolated offline Android unit-test stage failed. Reviewer, Attestor and Publisher did not run. No Draft PR, APK or device test resulted.
- The raw candidate Gradle log was intentionally withheld and was not retained as an artifact. Public PR [#370](https://github.com/RelictSNG/Humshri-Build/pull/370) subsequently merged privacy-safe allowlisted Gradle failure classification (commit `3634b6db9255f63b0287e56b65ea777adf1bb702`). Guardian validation passed 13 deterministic Python tests, including the three new diagnostic tests. Because PR #370 merged after run #19, its category was not available for that failure.
- Issue #47 was updated at `2026-12-29T01:16:28Z`, changing the task fingerprint after run #19. The old PLANNING lease remained active until `01:34:18Z`; queue dry-run #156 correctly found no eligible task while it was active. After expiry, queue dry-run [#157](https://github.com/RelictSNG/Humshri-Build/actions/runs/52426167096) found one registry-approved ready task. Both dry runs were read-only and performed no lease or model action.
- Full pipeline run [#20](https://github.com/RelictSNG/Humshri-Build/actions/runs/52426277123) then reached Planner but failed with the safe diagnostic `model_plan_json_invalid_post_read_repair_non_json`. The post-read repair returned neither a `submit_plan` tool call nor parseable JSON. No lease was acquired; Developer, candidate tests, Reviewer, Attestor and Publisher did not run. No private candidate or raw model output was uploaded.
- Current pinned private process source is `2364e43e6e4d3d1eebd0d8d40cf790c6cd18f93c`; approved app baseline remains `30ac49c57c9575a587b18b5d167bfddacacdcece`. Full pipeline #22 / run `52430300816` selected HUM-047, Planner returned READY and acquired a lease, but Developer failed with `tool_args_string_scalar_finish_tool_calls`. No candidate, Gradle tests, Reviewer, Attestor, Publisher, Draft PR or APK resulted.
- The next controlled run tests Granite at temperature 0.0. If the malformed scalar recurs, stop temperature/prompt tuning and evaluate a model/adapter architecture change. Cloudflare documents Gemma 4 26B A4B as a Workers Free function-calling model with 256K context and explicit `tool_choice=required`; it is a candidate for a separate controlled test, not an approved switch. Keep the 10,000-neuron/day Free cap and no-paid-fallback rule.
- Confirmed GeckoView task context independently against baseline `30ac49c`: `BrowserController.configureSession()` has `onCrash()` but no `onKill()`; `HumshriBrowserActivity.onCreate()` creates `GeckoRuntime`; the Activity manifest does not handle `uiMode`. Current Mozilla docs state `onKill()` leaves the session closed/unusable and the GeckoView quick start says the runtime can be initialized only once per process. These are grounded investigation leads, not yet an app fix or physical-device proof.
