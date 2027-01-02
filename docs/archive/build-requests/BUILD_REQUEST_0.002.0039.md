# Build request — Humshri 0.002.0039 PiP first-frame handoff

Date: 2026-12-25
Private source repository: `RelictSNG/Humshri-GPT`
Source branch: `geckoview-spike`
Source merge commit: `ea8661a8c3a942981688c3d955c8ff98fa450cbd`
Version: `0.002.0039`
Version code: `42`

## Change

- GeckoView 163 PiP player actor now waits for both `cloneElementVisually()` completion and the first `requestVideoFrameCallback()` on the PiP target.
- The frame wait is cancelled when PiP closes and fails after a bounded 5-second timeout.
- Humshri stages replacement clones in a transparent GeckoView overlay and retains the original Compose clone as an underlay until the replacement request completes.
- Existing token-backed clone initialization `clone.loadUri("about:blank")` is preserved.
- Recovery failure deadline is 7 seconds; it is a cleanup deadline, not a readiness delay.
- Public build downloads the exact GeckoView 163 AAR/POM/module metadata, applies the deterministic omnijar patch, and resolves the patched AAR through a temporary local Maven repository using unchanged Maven coordinates.

## Evidence and validation

- Exact GeckoView 163 actor patch and optimized-omnijar repack validated in public workflow run #51794265189.
- 5,007 omnijar entries, entry order, and preload boundary verified.
- AAR ZIP CRC passed; all non-omnijar AAR entries remained byte-identical.
- Node syntax validation passed.
- Expected patched actor SHA-256: `679fdf94041eb8b2ea0d71eeb51a4d9f55d63cdc66146c800e39d6e175e45966`.
- Build attempt #51794663895 reached Kotlin compilation and caught two nullable GeckoView cleanup calls; both are corrected in source commit `ea8661a8c3a942981688c3d955c8ff98fa450cbd`. Required next validation: rerun Gradle unit tests/build, verify final APK contains the patched actor SHA, package `Humshri.apk`, checksum and source revision.
- This is a physical PiP candidate, not a claim that the handoff is fixed. POCO X4 GT acceptance must confirm repeated YouTube video-element replacement, visible old frame until new first frame, audio continuity, clean close/return, and no crash.
