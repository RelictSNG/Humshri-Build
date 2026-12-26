# POST-CHANGE CHECKPOINT — TCG step environment scope correction

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Base before PR: ccd6b6bd0c6a25d35d4e2f9ff8fc8713811101ca
PR: #40
Merged commit: a7aba9ff99e770e1cce03a989a6883d1ddc4ef11
Source application baseline remains: 0.002.0045 / aea61f5d61b2e5fa31124a5bad7102141b0ff166

## Confirmed diagnosis
- Post-merge workflow #87 (run ID 51957060248) failed before creating jobs; jobs endpoint returned total_count=0.
- PR #39 had placed ANDROID_I_WANT_MY_TCG under the android-emulator-runner action's `with:` inputs.
- Pinned action v2.38.0 does not declare an `env` input; the intended opt-in was therefore not provided to the process.

## Change merged
- Moved ANDROID_I_WANT_MY_TCG: "yes" to the step-level `env:` mapping in .github/workflows/public-build.yml.
- Added regression assertions in tools/test_android_emulator_smoke.py to ensure the variable is at step scope and not nested under action inputs.
- Preserved the one-line smoke wrapper and artifact/report behavior.
- CI-only change; no Android application source/version changes.

## Verification
- PR #40 Humshri pull request validation: success. Android build substeps were skipped because the PR changed only CI/helper files; workflow YAML and helper-script validation ran.
- Dependency Review: success.
- zizmor: success.
- Automatic Dependency Submission (Gradle) had a separate dynamic run failure on the PR SHA; this was not the PR validation/security check and did not invalidate the above passing checks.
- PR merged using expected head SHA becc3eb7deb44b7cbfc54394dd9ecb0c0f03751b.

## Still unverified
- No post-merge public-build.yml workflow_dispatch has been run yet.
- TCG emulator boot, APK install, and app launch are NOT verified.
- No new APK artifact has been generated from this corrected workflow.
- No physical POCO X4 GT test has occurred.

## Next validation
- Run public-build.yml manually on main with source_sha aea61f5d61b2e5fa31124a5bad7102141b0ff166.
- Inspect job steps to verify step-level environment is accepted, emulator boots, wrapper installs/launches exact APK, and artifact/report upload occurs.
- Treat smoke failure as a failed quality gate even if APK artifact is preserved.
- Do not change Android source or advance app version until this infrastructure test is complete.

## Constraints
- Use public Humshri-Build Actions as the CI executor; do not spend time restoring private Actions billing/runners.
- Keep source baseline at 0.002.0045.
- No paid services, paid runners, new subscriptions, or billing changes.
- Emulator only validates build/install/launch; media/PiP behavior still requires physical POCO X4 GT.
