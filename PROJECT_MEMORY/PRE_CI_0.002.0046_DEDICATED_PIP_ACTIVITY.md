# Pre-CI checkpoint — Humshri 0.002.0046 dedicated PiP Activity handoff

Date: 2026-12-26
Private repository: `RelictSNG/Humshri-GPT`
Validation ref: `ci/validate-pip-surface-handoff-0046`
Private source SHA at checkpoint: `f445551082f00bfae8bff0bc1b3216145e57d14c`
Version: `0.002.0046`, versionCode `49`
GeckoView: `163.0.20261218090400`

## Device evidence from 0.002.0045

POCO X4 GT report:
- YouTube preroll ads still present.
- Some sequential videos had no black screen, but visible short flashes; others still had shorter black intervals.
- PiP motion appeared lower-FPS than normal playback.
- Exiting PiP or returning to browser showed a fullscreen-to-normal geometry flash of about one second.
- Background/lock-screen resume remained inconsistent; media notification looked normal in the limited check.
- Candidate 0.002.0045 is not accepted as a UX fix.

## 0.002.0046 implementation

- Replaces the BrowserActivity Compose/TextureView PiP host with a dedicated `HumshriPipActivity` using GeckoView's default SurfaceView backend.
- Prestarts the dedicated Activity while BrowserActivity is foregrounded for the user-leave PiP path.
- Reuses the same Activity/GeckoView for token-backed clone replacement; releases the previous clone and exits/releases a different previous source session.
- Keeps the source GeckoSession active while the browser is backgrounded.
- Returns from PiP by requesting `GeckoSession.exitFullScreen()`, waiting for Gecko's fullscreen-false callback, and using a bounded watchdog.
- Makes holder cleanup atomic and main-thread confined; rejects clone adoption during return/cleanup.
- Adds explicit initial frame readiness: after the clone is attached, the source content script receives `probeVideoFrame`; only a matching active video with `requestVideoFrameCallback`, readyState >= 2, positive dimensions, connected=true, ended=false, paused=false is accepted. The clone session must also deliver `ContentDelegate.onFirstComposite`. GeckoSession `request()` completion is not treated as proof of a presented video frame.
- Initial source-frame probe timeout: 5 seconds; clone-composite timeout: 2 seconds. Recovery uses its existing bounded timeout.
- Adds pure unit tests for adoption/identity/exit decisions and strict active-frame conditions.
- MediaSession timeline/service and ad blocking were not changed. YouTube ads are not expected to disappear in 0.002.0046.

## Files changed

- `geckoview-spike/app/src/main/java/com/humshri/geckospike/BrowserController.kt`
- `geckoview-spike/app/src/main/java/com/humshri/geckospike/HumshriPipActivity.kt`
- `geckoview-spike/app/src/main/java/com/humshri/geckospike/HumshriPipSessionHolder.kt`
- `geckoview-spike/app/src/main/java/com/humshri/geckospike/PipSessionAdoptionPolicy.kt`
- `geckoview-spike/app/src/main/java/com/humshri/geckospike/YouTubeVideoEventPolicy.kt`
- Corresponding unit tests and project memory checkpoints.
- `geckoview-spike/app/build.gradle.kts`

## Validation gates

Not yet run for this candidate:
- Gitleaks over complete private Git history.
- zizmor workflow audit.
- JavaScript syntax and focused tests.
- Gradle Kotlin compilation, all JUnit tests, assembleDebug.
- APK archive integrity, package/version, signing identity, checksum.
- Git credential persistence check.

No APK has been uploaded or published. PR #117 remains open/unmerged. Do not request a POCO X4 GT test until all automated gates pass and the APK metadata/signature/checksum are verified.
