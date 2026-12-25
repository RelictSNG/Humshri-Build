# PRE-BUILD 0.002.0036 — YouTube PiP video-element replacement recovery

## Source
- Private repo: RelictSNG/Humshri-GPT
- Source branch: geckoview-spike
- Merged source commit: 331bbec63055ab0cf563d0ca6813dd5d63436f59
- Private PR: https://github.com/RelictSNG/Humshri-GPT/pull/102
- Version: 0.002.0036
- versionCode: 39

## Device evidence driving this build
POCO X4 GT (Xiaomi/22041216G), Android 14 / SDK 34, target SDK 35. In 0.002.0035 the diagnostic log proves YouTube removes the old video node, inserts a new one, Gecko calls onExitPictureInPicture, and Humshri immediately tears down the native PiP Activity. Android PiP mode changes to false only after Humshri performs that cleanup.

## Implementation
- Keep the existing native PiP clone/window for up to 5 seconds after Gecko's exit callback.
- Wait for a top-level YouTube `video_playing` event from the replacement element.
- Request a fresh PiP token using sourceSession.getSessionPictureInPicture().request().
- Accept the new token only during the recovery window and replace the old clone in the already-active native PiP GeckoView.
- If no replacement video starts or the clone cannot be replaced, close PiP through the existing fallback.
- Android-initiated/manual PiP closure cancels recovery.
- Added diagnostics for recovery scheduling, replacement playback, request result, clone swap, timeout and fallback.
- Final code review also sends compositor PiP mode false to the retired clone before closing it, then notifies the replacement clone of the active PiP mode.
- No changes to global Gecko timeout preferences, fullscreen behavior, audio focus, or other sites.

## Changed files
- geckoview-spike/app/src/main/java/com/humshri/geckospike/BrowserController.kt
- geckoview-spike/app/build.gradle.kts
- PROJECT_MEMORY/PRE_CHANGE_0.002.0036_YOUTUBE_PIP_VIDEO_REPLACEMENT_RECOVERY.md

## Build requirements
- Run public workflow from main; it checks out private source branch geckoview-spike and synchronizes the allowlisted source.
- Run unit tests and assembleDebug.
- Verify applicationId, versionName 0.002.0036, versionCode 39, signature continuity, APK checksum, source commit, and artifact contents.
- Artifact must contain dist/Humshri.apk and checksum/test reports.

## Acceptance / limitations
- CI success proves compilation/tests/package/signature only.
- Physical POCO X4 GT test is required to confirm that PiP survives YouTube's old-video removal and resumes on the replacement video.
- If the 5-second recovery times out, the existing close behavior remains intentionally enabled.
- This is a targeted recovery path based on the supplied trace, not yet a physically verified fix.
