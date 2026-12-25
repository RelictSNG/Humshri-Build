# Pre-build checkpoint — Humshri 0.002.0021 PiP diagnostics

Date: 2026-12-25
Public validation branch: `validation/geckoview-0.002.0021-pip-diagnostics`
Private source repository: `RelictSNG/Humshri-GPT`
Private source branch: `0.002.0021`
Exact private source commit: `e046416919238a30df4c292aee49f92da9bca086`
Version: `0.002.0021`, versionCode `24`

## Why this route
The private repository's Actions build job repeatedly failed before runner assignment (runner_id=0; no steps or artifacts). Use the existing public, isolated validation workflow in `Humshri-Build` to build the exact private commit in a runner workspace. This workflow sanitizes analytics and private signing material, does not commit/push source, and uses the public test application ID.

## Scope
- Update only the validation workflow's pinned private source commit and artifact label.
- Keep existing allowlist/sanitizer, stable public test signing key, tests, APK metadata checks, and 1-day artifact retention.
- No changes to private PiP behavior beyond the diagnostic-only changes already made in the private source.
- No source sync into public main and no release publication.

## Expected output
- Artifact: `Humshri-0.002.0021-pip-diagnostics`
- File: `Humshri.apk`
- Application ID: `com.humshri.geckospike.publicbuild` (installs alongside private app)
- Version: `0.002.0021` / code 24
- Include SHA256 checksum, source revision, and unit-test XML.

## Validation
Must pass sanitizer, unit tests, assembleDebug, manifest identity/version checks, APK signature verification, checksum, and artifact upload. Emulator/CI is not physical PiP validation; user must test on POCO X4 GT.
