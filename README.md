# Humshri

**Humshri is an experimental web browser for Android, built with Mozilla GeckoView.** The project is actively evolving. This repository provides the public source snapshot and downloadable test builds for people who want to explore the project, try it on an Android device, or follow its development.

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

**Current synchronization target (2027-01-02):** private agent-runtime source is `RelictSNG/Humshri-GPT@838394007b5e23172e4bbcea2c74f1d8cc774a9a`; approved application baseline remains `ci/humshri-0045-baseline` at `bf03a321b0466143ddb28ce7c881a35a45e1372c`. Exact-source [control-plane validation #585](https://github.com/RelictSNG/Humshri-Build/actions/runs/53247553489) passed 1020 tests, with network disabled and no secrets mounted. Production Developer now uses numbered-scalar-v3, one structured tool with immutable host-numbered inclusive spans and scalar replacement text. LF or CRLF delimiters in model replacement text have deterministic semantics, the required final LF is supplied if absent, and explicit blank lines are preserved. A single bounded same-model JSON recovery uses the same scalar contract; the pinned snapshot must retain compatible LF boundaries; no fuzzy matching, overlap, out-of-bounds, unauthorized path or unchanged patch is accepted, and truncation, syntax, duplicate keys and wrong JSON shape have distinct diagnostics. Production Reviewer now independently evaluates one canonical criterion per call using a flat scalar-only response with explicit verdict, disposition and exact evidence IDs; every call sees the exact candidate diff and scope/security constraints. The host binds each response to the one criterion presented, validates all evidence, and requires all independent decisions to approve; at most eight criteria plus one bounded structural repair, never a retry of a valid negative decision. The full upstream plan is checked against its 24 KiB contract, then a bounded 8 KiB semantic projection preserves original criteria, scope, gates and non-goals without duplicated immutable metadata. Acquired leases that do not publish a candidate now fail the workflow and trigger independently verified automatic finalization; validated Reviewer rejections yield bounded private feedback only. The rejected workflow_run bridge was removed after the security audit. A trusted downstream failure job dispatches the existing finalizer, which waits for independently verified terminal completion before any lease mutation; scheduled/manual fallback remains. The failed-run finalizer accepts only the verified completion of the trusted main pipeline and its explicit reviewed workflow blob. The production request is enabled, subject to all zero-cost, fixture, exact-source, Project and lease gates; this is not yet proof of a successful live candidate or an Android fix. The separate synthetic lifecycle fixture is not a live inference test. HUM-047 remains held for draft PR #362 and requires Android smartphone acceptance; the prior [APK artifact](https://github.com/RelictSNG/Humshri-GPT/actions/runs/53157890286/artifacts/18409990511) does not satisfy full process-recreation acceptance.

The activation controls are independent and must be checked at run time; historical confirmation of a repository variable is not proof that every current gate is open. Production execution remains subject to the explicit request, zero-cost confirmation, fixture acceptance and pipeline-enable gates. The $0 policy excludes paid runners, paid API overages, paid fallbacks and self-hosted runner infrastructure. Public GitHub-hosted runners are used for eligible workflows; private GitHub Actions is not the active agent execution plane. Workflow success proves only the checks actually run: emulator startup is not physical-device acceptance, and offline fixtures do not prove live model inference or real Draft PR publication.

**Agent infrastructure checkpoint (2026-12-28):** private PR #238 added a separate infrastructure task contract (`agent-infra-task` + `ai-ready-infra`) with an exact source-SHA pin, independent retry fingerprint, and strict allowlists for agent runtime/protocol, their tests, `tools/ci/`, and project memory. Exact-source networkless control-plane validation run [#255](https://github.com/RelictSNG/Humshri-Build/actions/runs/52378367931) passed 614/614 tests, `PROJECT_STATE_VALID=1`, workflow-contract checks and credential cleanup. This is a foundation only: no model inference, lease, Developer, Reviewer, Publisher or full pipeline activation occurred. The Planner-only request remains disabled.

## Automation status (historical checkpoints)

- Private source pin at the time: `06658e1c2c4cca78a9f6dc68e377c4ca9fce5857`; approved application baseline: `4791a28af9ef476d3ef1875c982ab3b8f52727ed`.
- Exact-source validation #459 passed 811/811 tests. Production run #86 passed candidate offline Android unit tests but failed at Reviewer; no attestation, Draft PR or APK was produced.
- The $0 policy remains in force: no paid fallback or paid service is permitted. No physical POCO X4 GT test was performed for that attempt.

## Live agent execution checkpoint (historical, 2026-12-29)

- Full pipeline run [#19](https://github.com/RelictSNG/Humshri-Build/actions/runs/52419852093) selected HUM-047, Planner returned READY, lease was acquired, Developer produced and packaged a candidate, but the isolated offline Android unit-test stage failed. Reviewer, Attestor and Publisher did not run. No Draft PR, APK or device test resulted.
- The raw candidate Gradle log was intentionally withheld and was not retained as an artifact. Public PR [#370](https://github.com/RelictSNG/Humshri-Build/pull/370) subsequently merged privacy-safe allowlisted Gradle failure classification (commit `3634b6db9255f63b0287e56b65ea777adf1bb702`). Guardian validation passed 13 deterministic Python tests, including the three new diagnostic tests.
- Later HUM-047 attempts exposed Planner schema and Developer transport-timeout issues. The schema mismatch was fixed in private PR #341; the bounded Developer timeout and safe timeout classification were fixed in PR #342. Exact-main public validation run #472 passed 823/823 tests.
- No current candidate, APK, Draft PR or physical-device acceptance is claimed. Preserve the mandatory POCO X4 GT lifecycle/PiP acceptance gate.
