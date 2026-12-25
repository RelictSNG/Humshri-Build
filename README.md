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

A public APK is a test candidate, not a stable release. Before installing one:

1. Open the [Actions page](../../actions).
2. Find a successful **Humshri public test build** run.
3. Find the corresponding **Humshri Android emulator smoke** run and confirm it passed for the same build.
4. Download the APK artifact from the build run and extract `Humshri.apk`.

The emulator smoke test installs the exact signed APK, launches Humshri, and verifies that the home screen appears without an immediate crash. It does **not** certify YouTube playback, PiP frame cadence, background/lock-screen playback, OEM lifecycle behavior, or performance on a physical phone.

The test build currently targets Android 8.0 (Oreo) and newer. Android may ask you to allow installation from the browser or file manager used to download the APK.

**Build artifacts are temporary** and may expire after a limited period.

## Build status and source

- Latest CI-built candidate: **0.002.0046** (version code **49**).
- Public build run: [#83](https://github.com/RelictSNG/Humshri-Build/actions/runs/51866711959).
- The exact source revision passed 70/70 JUnit tests in the private-source validation pipeline; the signed public APK was built and its package, version, GeckoView actor patch, and signing certificate were verified.
- Physical-device status: **0.002.0045 was rejected for PiP quality**. Candidate 0.002.0046 still requires POCO X4 GT acceptance. Do not interpret CI success as proof that PiP or background playback is fixed.
- YouTube preroll ads are not blocked by this candidate; ad-blocking is a separate unfinished feature.

The public source snapshot is curated from the private development repository. The build artifact includes its exact source revision and APK checksum so test results can be tied to the binary that was produced.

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
