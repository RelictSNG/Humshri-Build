# Pre-CI checkpoint — Humshri 0.002.0046 dedicated PiP Activity handoff

Date: 2026-12-26
Private repository: `RelictSNG/Humshri-GPT`
Validation ref: `ci/validate-pip-surface-handoff-0046`
Private source SHA at checkpoint: `3662cfb5fb4cb520cc0077f143e4d26078fe4831`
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


## First CI compile correction

Validation run #13 initially checked source `7515935a2ccae71aed74e9ca852b7bd4aaeb0cc9`. Gitleaks, zizmor, JavaScript validation, and checkout-credential checks passed. Kotlin compilation identified a stale call to `HumshriPipSessionHolder.isSourceSession` in crash recovery. The holder's actual identity API is `isShowingSource`; the call was corrected in the active branch. A full rerun was started against the latest source SHA `b642e447239543abf27d68293ca86dc62e4a80d9`. No APK has been published.


## Second CI compile correction

The next rerun checked the updated source and cleared the stale `isSourceSession` reference. Kotlin then identified a visibility mismatch: public `HumshriPipActivity.adoptSession(PendingPipSession)` exposed an internal parameter type. The method is now `internal`, matching its use only within the application module. The latest source SHA queued for validation is `3662cfb5fb4cb520cc0077f143e4d26078fe4831`.


## Private-source CI passed

Validation run #13, job `160351933525`, checked out exact private source SHA `3662cfb5fb4cb520cc0077f143e4d26078fe4831` from `ci/validate-pip-surface-handoff-0046`.

- Gitleaks: no findings.
- zizmor: passed.
- JavaScript validation: passed.
- Kotlin compile: passed.
- Unit tests: 70 passed, 0 failures, 0 errors, 0 skipped.
- Debug APK assembled: 223,037,099 bytes.
- Checkout credentials: not persisted.
- The validation job did not publish an APK.

The stable-signed public build is now configured to use the exact validated source commit `3662cfb5fb4cb520cc0077f143e4d26078fe4831`. Its package/version, signer, checksum and artifact must be verified before a POCO X4 GT installation is requested.


## Stable-signed public build

Public build workflow run #83 (run ID `51866711959`) was triggered after private validation passed. It is pinned to the exact validated private source commit `3662cfb5fb4cb520cc0077f143e4d26078fe4831`, not a moving branch. It will sync the allowlisted source into this public test repository, run JS/credential checks and Gradle tests/build, verify the persistent `publicbuild2` signing key and APK metadata/checksum, then upload `Humshri.apk` plus reports. Artifact and signer verification are pending.


### Public build preparation status (run #83)

- Private source checkout pinned to `3662cfb5fb4cb520cc0077f143e4d26078fe4831` confirmed in public `SOURCE_REVISION.txt`.
- Public snapshot sync passed.
- JavaScript content-script checks passed.
- Git credential persistence check passed.
- GeckoView 163 AAR preparation passed.
- Persistent `publicbuild2` signing-key cache restored and signer availability verified.
- Gradle test/build step is running; APK signature, package/version, checksum and artifact upload are pending.


## Final public artifact verification

Public build run #83 completed successfully (run ID `51866711959`, job `160354046201`). All workflow steps passed. The run checked out exact private source SHA `3662cfb5fb4cb520cc0077f143e4d26078fe4831`.

- `Humshri.apk` size: 221,716,846 bytes.
- Package: `com.humshri.geckospike.publicbuild2`.
- Version: `0.002.0046`, versionCode `49`.
- APK SHA-256: `4145887ee0f0c2f37f05ec4f1b54cb39306293e0815c461c748ba4fed3e536e3`.
- Signer certificate SHA-256: `ad962cfc3c83092eb9446a9cbe96d1d43f40077bf058fb43473eebf43b081a80`, matches the established publicbuild2 signer.
- Artifact ID: `17880641046`; artifact name `Humshri-83-3662cfb5fb4cb520cc0077f143e4d26078fe4831`.
- Artifact ZIP size: 118,019,132 bytes; expiry: `2027-01-01T23:55:02Z`.
- Independently extracted and hashed APK: checksum matches `dist/SHA256SUMS.txt` exactly.
- Test result XMLs in artifact: 70 tests, 0 failures, 0 errors, 0 skipped.
- GeckoView 163 AAR patch integrity: all 5,007 omni entries verified; preload boundary preserved; ZIP CRC passed; all non-omni AAR entries unchanged.

The public artifact is ready for physical POCO X4 GT validation. Ads are not addressed by this PiP candidate; separate uBlock Origin research is saved in the private project.


## Repository/PR state

- Private PR #117 remains open and unmerged; it was not modified or merged as part of this candidate.
- Active candidate source branch is `ci/validate-pip-surface-handoff-0046` in the private repository.
- Physical POCO X4 GT validation is still pending. Do not mark the PiP UX fixed based on CI alone.
