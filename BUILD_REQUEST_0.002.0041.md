# Build request — Humshri 0.002.0041 explicit PiP fullscreen exit

Date: 2026-12-25
Private source repository: `RelictSNG/Humshri-GPT`
Source branch: `geckoview-spike`
Source merge commit: `3edd05d41d8db08de07066f9d272c8decb646e0f`
Version: `0.002.0041`
Version code: `44`

## User feedback
On POCO X4 GT, 0.002.0039 still displayed a black interval of a few seconds during YouTube PiP video replacement. Closing PiP with X and returning to Humshri left YouTube fullscreen. This build specifically addresses the persistent fullscreen state; it does not claim to fix the black interval.

## Change
- Replace the unreliable 0.002.0040 viewport-resize transition detector with an explicit native-to-content command over the existing privileged WebExtension native messaging port.
- The top-level YouTube content script connects using `runtime.connectNative("humshri.pip")`.
- BrowserController sends `exitFullscreen` only after Android PiP closes, source GeckoSession is restored, and Gecko acknowledges `SessionPictureInPicture.exit()`.
- Queue the command if the control port is not yet connected; clear the port when the content script disconnects.
- Invoke `document.exitFullscreen()` in the isolated content-script world, outside the MAIN-world YouTube suppression wrapper.
- Preserve in-PiP suppression, clone handoff, first-frame experiment and confirmed `clone.loadUri("about:blank")` navigation.

## Compile correction after first attempt
- Initial run #74 reached Kotlin compilation and failed because two PiP cleanup call sites omitted the new `requestFullscreenExit` argument.
- Both failure and non-Gecko cleanup paths now pass the existing `notifyGecko` policy. Source merge: PR #110, merge commit `4a361a3f2398effb28bcab5fa5524566b46e38fa`.

## Validation requirements
- Run unit tests and assemble APK.
- Verify patched GeckoView 163 actor hash in APK.
- Verify package, versionName/versionCode, persistent public test signature, checksum and source revision.
- Physical POCO X4 GT test required: PiP X close must return to non-fullscreen browser; PiP must remain active until closed.
- The multi-second black interval remains a separate unresolved issue requiring further diagnostics.
