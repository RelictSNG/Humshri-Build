# Pre-change checkpoint — preserve verified APK when emulator smoke fails

Date: 2026-12-26
Base: main (public build runner)
Target workflow: .github/workflows/public-build.yml
Reference run: #84 / 51954371966
Approved private source: aea61f5d61b2e5fa31124a5bad7102141b0ff166 (0.002.0045)

## Evidence
- Run #84 successfully checked out exact source SHA, passed JS checks, ran Gradle unit tests and assembled APK.
- APK metadata, package ID, version, GeckoView patch, signature and JUnit report verification passed.
- Android API 35 emulator action failed during boot before app install/launch; adb reported emulator-5554 absent.
- The artifact upload step used the default success() condition, so it was skipped after smoke failure. GitHub reports zero artifacts.

## Planned change
- Give APK verification/package step a stable id.
- Create an explicit JSON smoke report placeholder before starting emulator, with status NOT_RUN and reason that emulator step has not completed.
- Change artifact upload condition to always() && build_needed && package step success, so verified APK, checksum, JUnit and source metadata are preserved when emulator boot fails.
- Keep smoke step failure as job failure/release blocker. Artifact availability must not turn a failed smoke test into a successful job.

## Acceptance
- Public workflow contract tests pass.
- Upload runs after smoke failure only when verified package step succeeded.
- Missing APK/package verification must not upload partial or misleading artifact.
- Smoke failure remains visible and blocks release qualification.
- No app source/version change and no APK is considered device-ready solely from upload.

## Out of scope
- Do not yet change emulator boot configuration; diagnose action/runner boot separately.
- No new secrets, paid runners, billing changes, or private Actions dependency.