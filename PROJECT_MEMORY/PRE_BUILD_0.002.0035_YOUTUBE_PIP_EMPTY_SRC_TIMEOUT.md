# PRE-BUILD 0.002.0035 — YouTube PiP empty-source recovery timeout

Date: 2026-12-25
Private source repository: RelictSNG/Humshri-GPT
Private source branch: geckoview-spike
Private source commit: e5b2718d8401b8172ed79f36cec0d276f35644ee
Version: 0.002.0035
Version code: 38

## Scope
Build the first candidate that applies Mozilla's supported Gecko PiP auto-close timeout setting to the documented YouTube transient-empty-source case.

## Change
- Set media.videocontrols.picture-in-picture.auto-close.timeoutMs to 10000 through GeckoPreferenceController.setIntPref.
- Keep media.videocontrols.picture-in-picture.auto-close.enabled at its default true, preserving automatic close for permanently removed video.
- Log the runtime preference application result.
- Bump versionName/versionCode to 0.002.0035/38.
- No native PiP Activity/session ownership, audio-focus, fullscreen, viewport, or redirect changes.

## Evidence
- Mozilla Bug 1819883 documents YouTube removing the video source for several seconds during ad end cards / skipping, causing PiP closure.
- Mozilla Bug 1920354 records the 1000ms emptied timeout as too short for YouTube's static ad banner.
- Mozilla Bug 1611643 introduced the supported auto-close timeout preference; upstream commit f89d33238d700f38ef11aeceda4ea34a92e13b60.
- The user physically confirmed 0.002.0034 still closes PiP.

## Validation gates
- Run all unit tests and assembleDebug.
- Verify package, version, versionCode, signature, checksum and source revision.
- Inspect runtime preference result in source/build logs where available.
- Physical POCO X4 GT test is mandatory before calling PiP fixed.
- No physical acceptance is claimed by this checkpoint.
