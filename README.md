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

**Current synchronization target (2026-12-28):** private production source is pinned to `main` at `078b7a76737e90adbc08a7cde3213d17fc92a42e` (infrastructure queue reader merged and exact-main validation pending); application baseline remains `ci/humshri-0045-baseline` at `30ac49c57c9575a587b18b5d167bfddacacdcece` (0.002.0045 / versionCode 48). Private PR #232 fixed a Planner source-selection defect: the selector compared a large file's full blob size against the remaining 12 KiB context budget before calculating its bounded excerpt cost, excluding core files such as `BrowserController.kt`. It now budgets the excerpt cost first and retains the 128 KiB blob cap, exact blob identity checks and shared 12 KiB context limit. Exact candidate validation #234 / run `52362326729` passed **606/606 tests**; exact-main validation #235 / run `52362571177` also passed **606/606 tests**, `PROJECT_STATE_VALID=1`, exact private source and baseline checkout, workflow contracts, task registry and credential cleanup. Metadata-only artifact `Humshri-Control-Plane-Validation-235`, ID `18076489643`, digest `sha256:4af8f68d37d50441707432eefd57d9f98f9aa85c397264f845d9076d925d7ece`. The queue dry-run request now references validation #235 and is being rechecked read-only. Planner-only request remains `enabled=false`; full agent pipeline remains disabled. No lease, Developer, Reviewer, Android build, APK or physical-device test occurred.

The Planner-only no-write preflight requires `HUMSHRI_ZERO_COST_CONFIRMED=true` and `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true`, while `HUMSHRI_AGENT_PIPELINE_ENABLED` must remain anything other than `true`. The full agent pipeline is a separate activation and must not be enabled as part of a Planner diagnostic. Exact-current-main offline fixture acceptance is recorded in `PROJECT_MEMORY/OFFLINE_FIXTURE_ACCEPTANCE_EVIDENCE_2026-12-28.md` (run #60, 606/606 tests, all isolation checks passed). Technical acceptance does not silently change the repository variable; the maintainer-controlled fixture gate remains separate. No secret, billing setting or activation variable is changed by a source-pin update.

The $0 policy excludes paid runners, paid API overages, paid fallbacks and self-hosted runner infrastructure. Public GitHub-hosted runners are used for eligible workflows; private GitHub Actions is not the active agent execution plane. Workflow success proves only the checks actually run: emulator startup is not physical-device acceptance, and offline fixtures do not prove live model inference or real Draft PR publication.


**Agent infrastructure checkpoint (2026-12-28):** private PR #238 added a separate infrastructure task contract (`agent-infra-task` + `ai-ready-infra`) with an exact source-SHA pin, independent retry fingerprint, and strict allowlists for agent runtime/protocol, their tests, `tools/ci/`, and project memory. Android, Gradle, build, release and workflow paths are rejected. Exact-source networkless control-plane validation run [#255](https://github.com/RelictSNG/Humshri-Build/actions/runs/52378367931) passed **614/614 tests**, `PROJECT_STATE_VALID=1`, workflow-contract checks and credential cleanup. This is a foundation only: no model inference, lease, Developer, Reviewer, Publisher or full pipeline activation occurred. The Planner-only request remains disabled.
