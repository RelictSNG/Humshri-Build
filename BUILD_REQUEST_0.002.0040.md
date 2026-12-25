# Build request — Humshri 0.002.0040 PiP fullscreen exit

Date: 2026-12-25
Private source repository: `RelictSNG/Humshri-GPT`
Source branch: `geckoview-spike`
Source merge commit: `a6b2a303474e5fdaeeec8f7b05af58592d7887e5`
Version: `0.002.0040`
Version code: `43`

## Change
- Preserve the existing GeckoView 163 first-frame handoff experiment from 0.002.0039.
- Add a YouTube content-script PiP-to-normal viewport transition handler.
- When Android PiP closes and the viewport returns to normal, replay the original `Document.exitFullscreen()` if YouTube remains fullscreen.
- Keep the existing fullscreen-exit suppression while PiP is active.
- Preserve token-backed clone initialization via `clone.loadUri("about:blank")`.

## User feedback
On POCO X4 GT, 0.002.0039 still displayed a black interval of a few seconds during video replacement. Closing PiP with X and returning to Humshri left YouTube fullscreen. This build specifically addresses the persistent fullscreen state.

## Validation requirements
- Run unit tests and assemble APK.
- Verify patched GeckoView 163 actor hash in APK.
- Verify package, versionName/versionCode, stable public test signature, checksum and source revision.
- This change does not claim to fix the black-frame interval; that remains a separate unresolved issue requiring device diagnostics.
- Physical POCO X4 GT test required for fullscreen exit and regression check that PiP stays open while active.
