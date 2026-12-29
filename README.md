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

**Current test build:** `0.002.0045` (version code 48).

**Current test build:** `0.002.0045` (version code 48).

- Latest CI-built candidate: **0.002.0046** (version code **49**).
- Public build run: [#83](https://github.com/RelictSNG/Humshri-Build/actions/runs/51866711959).
- APK SHA-256: `4145887ee0f0c2f37f05ec4f1b54cb39306293e0815c461c748ba4fed3e536e3`.
- APK size: 221,716,846 bytes.
- The exact source revision passed **70/70 JUnit tests** across eight test suites. GeckoView actor/omni patch integrity, package/version, and signing-certificate checks passed.
- Emulator smoke for this existing artifact is still pending. Candidate 0.002.0046 also requires POCO X4 GT acceptance.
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

The public automation checks out an exact, pinned private commit SHA using a read-only source token. It must not infer the source revision from a moving branch during a run. Production request files for the agent pipeline, control-plane validation and queue dry-run must refer to the same private source SHA. The offline automation fixture is intentionally separate and uses a synthetic source SHA. A queue dry-run is accepted only when it references a successful validation run and metadata artifact for that exact production SHA.

**Current synchronization target (2026-12-29):** private production source is pinned to `main` at `aa478d9ad38d612690762ee64c347e9b02d4ea73`; the approved application baseline remains `ci/humshri-0045-baseline` at `30ac49c57c9575a587b18b5d167bfddacacdcece`. The isolated infrastructure queue requires the `[INFRA-PLANNER]` title marker plus `documentation` and `github_actions` labels; application labels and the application queue remain excluded. Exact candidate validation #265 / run `52386165041` passed 627/627 tests; exact-main validation #266 / run `52386859854` also passed 627/627 tests. After the infrastructure transport allowlist fix, final private-main validation #271 / run `52389883786` passed 628/628 tests, `PROJECT_STATE_VALID=1`, with network disabled and no secrets mounted in the test container. The read-only queue dry-run is now pinned to the exact-main validation attestation. The isolated infrastructure Planner workflow is installed with its one-shot request disabled by default. The Planner-only preflight remains disabled at rest. Full pipeline run #14 reached a READY Planner decision and acquired a durable lease, but Developer failed before candidate packaging; no application code was changed, no Android build or device test ran, and Reviewer/Attestor/Publisher were not reached. Run #15 correctly withheld a second attempt while the first lease remained active. Final exact-main control-plane validation #296 / run `52419658720` passed 637/637 tests on private main `aa478d9ad38d612690762ee64c347e9b02d4ea73`, `PROJECT_STATE_VALID=1`, network disabled and no secrets mounted.

The owner explicitly confirmed that all three repository variables required by the full agent pipeline are enabled. The Planner-only no-write preflight is a separate diagnostic and remains disabled at rest. Exact-current-main offline fixture acceptance is recorded in `PROJECT_MEMORY/OFFLINE_FIXTURE_ACCEPTANCE_EVIDENCE_2026-12-28.md` (run #60, 606/606 tests, all isolation checks passed). Technical acceptance does not silently change the repository variable; the maintainer-controlled fixture gate remains separate. No secret, billing setting or activation variable is changed by a source-pin update.

The $0 policy excludes paid runners, paid API overages, paid fallbacks and self-hosted runner infrastructure. Public GitHub-hosted runners are used for eligible workflows; private GitHub Actions is not the active agent execution plane. Workflow success proves only the checks actually run: emulator startup is not physical-device acceptance, and offline fixtures do not prove live model inference or real Draft PR publication.


**Agent infrastructure checkpoint (2026-12-28):** private PR #238 added a separate infrastructure task contract (`agent-infra-task` + `ai-ready-infra`) with an exact source-SHA pin, independent retry fingerprint, and strict allowlists for agent runtime/protocol, their tests, `tools/ci/`, and project memory. Android, Gradle, build, release and workflow paths are rejected. Exact-source networkless control-plane validation run [#255](https://github.com/RelictSNG/Humshri-Build/actions/runs/52378367931) passed **614/614 tests**, `PROJECT_STATE_VALID=1`, workflow-contract checks and credential cleanup. This is a foundation only: no model inference, lease, Developer, Reviewer, Publisher or full pipeline activation occurred. The Planner-only request remains disabled.


## Live agent execution checkpoint (2026-12-29)

- Full pipeline run [#19](https://github.com/RelictSNG/Humshri-Build/actions/runs/52419852093) selected HUM-047, Planner returned READY, lease was acquired, Developer produced and packaged a candidate, but the isolated offline Android unit-test stage failed. Reviewer, Attestor and Publisher did not run. No Draft PR, APK or device test resulted.
- The raw candidate Gradle log was intentionally withheld and was not retained as an artifact. Public PR [#370](https://github.com/RelictSNG/Humshri-Build/pull/370) subsequently merged privacy-safe allowlisted Gradle failure classification (commit `3634b6db9255f63b0287e56b65ea777adf1bb702`). Guardian validation passed 13 deterministic Python tests, including the three new diagnostic tests. Because PR #370 merged after run #19, its category was not available for that failure.
- Issue #47 was updated at `2026-12-29T01:16:28Z`, changing the task fingerprint after run #19. The old PLANNING lease remained active until `01:34:18Z`; queue dry-run #156 correctly found no eligible task while it was active. After expiry, queue dry-run [#157](https://github.com/RelictSNG/Humshri-Build/actions/runs/52426167096) found one registry-approved ready task. Both dry runs were read-only and performed no lease or model action.
- Full pipeline run [#20](https://github.com/RelictSNG/Humshri-Build/actions/runs/52426277123) then reached Planner but failed with the safe diagnostic `model_plan_json_invalid_post_read_repair_non_json`. The post-read repair returned neither a `submit_plan` tool call nor parseable JSON. No lease was acquired; Developer, candidate tests, Reviewer, Attestor and Publisher did not run. No private candidate or raw model output was uploaded.
- Current pinned private process source remains `aa478d9ad38d612690762ee64c347e9b02d4ea73`; approved app baseline remains `30ac49c57c9575a587b18b5d167bfddacacdcece`. Run #20 used exact successful validation #296 / run `52419658720`.
- Next action: investigate the Planner's structured-output reliability before another inference. Granite 4.0 H Micro supports function calling, but the client deliberately does not send `tool_choice`; it falls back to parsing response text when no tool call is returned. The current failure proves that the post-read repair produced no tool call and non-JSON text, but does not reveal the raw response or why the model declined the tool call. Do not repeat the unchanged prompt blindly. Evaluate a supported structured-output path or a model/prompt change, verify Cloudflare Free-tier compatibility and $0 limits, then add regression tests before the next live run.
- Confirmed GeckoView task context independently against baseline `30ac49c`: `BrowserController.configureSession()` has `onCrash()` but no `onKill()`; `HumshriBrowserActivity.onCreate()` creates `GeckoRuntime`; the Activity manifest does not handle `uiMode`. Current Mozilla docs state `onKill()` leaves the session closed/unusable and the GeckoView quick start says the runtime can be initialized only once per process. These are grounded investigation leads, not yet an app fix or physical-device proof.
