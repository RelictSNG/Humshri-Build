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

You can download the latest available APK directly from this repository:

1. Open the [Actions page](../../actions).
2. Select the most recent run of **Humshri public test build** with a **green success** status.
3. Open that run and find the **Artifacts** section at the bottom.
4. Download the Humshri APK artifact and extract the ZIP file.
5. Install `Humshri.apk` on your Android device.

The test build currently targets Android 8.0 (Oreo) and newer. Android may ask you to allow installation from the browser or file manager you used to download the APK.

**Build artifacts are temporary** and may expire after a limited period. If no successful run or artifact is available, check back after the next build.

## Build status and source

**Current test build:** `0.002.0046` (version code 49).

**Current test build:** `0.002.0045` (version code 48).

**Current test build:** `0.002.0044` (version code 47).

**Current test build:** `0.002.0044` (version code 47).

**Current test build:** `0.002.0044` (version code 47).

**Current test build:** `0.002.0043` (version code 46).

**Current test build:** `0.002.0043` (version code 46).

**Current test build:** `0.002.0043` (version code 46).

**Current test build:** `0.002.0042` (version code 45).

**Current test build:** `0.002.0041` (version code 44).

**Current test build:** `0.002.0041` (version code 44).

**Current test build:** `0.002.0040` (version code 43).

**Current test build:** `0.002.0039` (version code 42).

**Current test build:** `0.002.0039` (version code 42).

**Current test build:** `0.002.0038` (version code 41).

**Current test build:** `0.002.0038` (version code 41).

**Current test build:** `0.002.0038` (version code 41).

**Current test build:** `0.002.0037` (version code 40).

**Current test build:** `0.002.0036` (version code 39).

**Current test build:** `0.002.0036` (version code 39).

**Current test build:** `0.002.0036` (version code 39).

**Current test build:** `0.002.0035` (version code 38).

**Current test build:** `0.002.0034` (version code 37).

**Current test build:** `0.002.0034` (version code 37).

**Current test build:** `0.002.0033` (version code 36).

**Current test build:** `0.002.0032` (version code 35).

**Current test build:** `0.002.0032` (version code 35).

**Current test build:** `0.002.0031` (version code 34).

**Current test build:** `0.002.0029` (version code 32).

**Current test build:** `0.002.0028` (version code 31).

**Current test build:** `0.002.0027` (version code 30).

**Current test build:** `0.002.0026` (version code 29).

**Latest successful build:** `0.002.0026` (version code 29).

**Media-service candidate being validated:** `0.002.0027` (version code 30). This candidate restores the 0.002.0024 YouTube redirect behavior and avoids restarting the media foreground service for every playback-position callback. It preserves PiP and background-resume code. Its physical-device behavior is not yet verified.

The source code in this repository is the public project snapshot used for the test build. The GitHub Actions workflow runs the automated unit tests and creates an installable debug APK. You can inspect the code, workflow, and build history directly in this repository.

A successful workflow confirms that the automated checks and APK build completed; it is not a guarantee that the app works correctly on every device. Real-device testing is still important.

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
