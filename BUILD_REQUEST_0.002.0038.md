# Build request — Humshri 0.002.0038

Date: 2026-12-25
Private source: RelictSNG/Humshri-GPT
Source branch: geckoview-spike
Source merge commit: f7e332533f00db01a00518ac1063b2e0c2d65252
Change: restore the exact 0.002.0036 token-backed PiP clone initialization call `clone.loadUri("about:blank")` that was removed in 0.002.0037 and is the strongest direct candidate for the newly reported persistent gray PiP surface.
Version: 0.002.0038 / versionCode 41

This is a focused regression rollback. No timeout, lifecycle, UI, or unrelated media changes.

Run the existing public validation pipeline. Required outputs: `Humshri.apk`, SHA-256 checksum, source revision, unit-test report. This is a candidate for physical POCO X4 GT verification, not a release or a claim that PiP is fixed. Device acceptance must confirm actual video rendering, YouTube video-element replacement, playback/audio, and clean PiP close/return.
