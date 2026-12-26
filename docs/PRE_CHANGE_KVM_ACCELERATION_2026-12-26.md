# PRE-CHANGE CHECKPOINT — Restore hardware-accelerated Android Emulator smoke

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Branch: fix/android-emulator-kvm-acceleration-20261226
Base: current main at branch creation (2026-12-26)
Application source baseline: Humshri-GPT 0.002.0045 / aea61f5d61b2e5fa31124a5bad7102141b0ff166
No Android application source/version changes are in scope.

## Confirmed failure evidence
- Public workflow run #89 / ID 51958250939 built and packaged the exact 0.002.0045 APK; unit tests and APK verification passed.
- Emulator smoke failed before Android boot completed; `sys.boot_completed` stayed unset through the 600-second timeout.
- The runner log showed `-accel off` and no KVM access.
- Current `.github/workflows/public-build.yml` sets `ANDROID_I_WANT_MY_TCG: yes` for the emulator step, which explicitly opts into TCG software emulation when the emulator is launched with acceleration disabled.
- The current workflow does **not** explicitly set `disable-linux-hw-accel: true`; the earlier checkpoint draft was wrong on that detail. The action input defaults to automatic detection.
- The workflow has no preceding KVM permission setup step, which is the documented prerequisite missing from this configuration.
- GitHub's official Actions changelog and ReactiveCircus android-emulator-runner documentation both prescribe adding KVM permissions before launching the emulator on standard Linux runners. The emulator action documents that `disable-linux-hw-accel` controls Linux hardware acceleration.
- Sources:
  - https://github.blog/changelog/2024-04-02-github-actions-hardware-accelerated-android-virtualization-now-available/
  - https://github.com/marketplace/actions/android-emulator-runner
  - https://developer.android.com/studio/run/emulator-commandline

## Hypothesis to test
The previous smoke timeout is caused by our workflow forcing software emulation, not by an unavoidable limitation of the free public runner. This remains a hypothesis until a new run confirms KVM availability, emulator boot, APK install, and app launch.

## Planned changes
1. Add a dedicated step immediately before Android Emulator Runner to enable KVM group/device permissions using GitHub's documented udev rule and trigger commands.
2. Remove the `ANDROID_I_WANT_MY_TCG` step environment opt-in.
3. Remove `disable-linux-hw-accel: true` so the action can use its default automatic acceleration detection. Do not force acceleration until KVM is proven available.
4. Extend workflow contract tests to require the KVM setup step before emulator launch, reject TCG opt-in, and reject explicit hardware-acceleration disablement.
5. Keep the existing API 35 image, APK smoke script, artifact preservation, and failure-as-quality-gate behavior unchanged.

## Acceptance criteria
- PR validation passes the workflow contract tests, YAML validation, and security checks.
- A public workflow_dispatch against exact source SHA aea61f5d61b2e5fa31124a5bad7102141b0ff166 logs successful `/dev/kvm` access and `emulator -accel-check` (or equivalent proof).
- Emulator reaches boot completion within the configured timeout.
- Existing smoke script installs the exact packaged `dist/Humshri.apk`, launches the expected application/activity, and writes a passing `ANDROID_EMULATOR_SMOKE.json`.
- Artifact contains APK, checksum, exact source revision, unit-test report, and emulator smoke report.
- If KVM is unavailable or smoke fails, the workflow remains failed and the artifact clearly records smoke as unverified/failed; no green release gate is inferred.
- No app version changes, no PiP patch, no 0.002.0047 promotion, no private Actions billing changes, and no paid services.

## Rollback
Revert only this CI branch/PR if the KVM probe or emulator action proves incompatible. Preserve the existing build/test/artifact steps.

## Current known constraints
- Private source anchor remains 0.002.0045.
- Run #89 APK built and unit tests passed, but emulator install/launch was not verified.
- Physical POCO X4 GT media/PiP behavior is outside this CI smoke test.
- Do not repeat the prior TCG configuration unchanged.
