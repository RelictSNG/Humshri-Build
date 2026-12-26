# POST-CHANGE — KVM acceleration workflow gate

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
PR: https://github.com/RelictSNG/Humshri-Build/pull/41
Merged by squash: 66606e5b26f591cfcf74039426b84ee00a7f36ee
Source application baseline remains Humshri-GPT 0.002.0045 / aea61f5d61b2e5fa31124a5bad7102141b0ff166.

## Change
- Added a fail-closed KVM presence and read/write permission step before Android Emulator Runner.
- Removed the explicit TCG opt-in.
- Kept the emulator action's automatic acceleration mode.
- Added workflow contract assertions for KVM setup ordering, udev rule/trigger, device read/write checks, and absence of TCG fallback.
- No Android application source or version changes.

## PR validation evidence
All three PR workflows completed successfully for head f137196bab0a4d187843629f75baeb2af9926b13:
- Humshri pull request validation: success. Workflow YAML and CI helper validation ran. Android JDK/SDK/Gradle/unit/build stages were skipped because the change was CI-only.
- Dependency Review: success.
- zizmor workflow security audit: success.

Independent review confirmed the KVM setup commands match GitHub's published setup and ReactiveCircus android-emulator-runner's documented Linux setup:
- https://github.blog/changelog/2024-04-02-github-actions-hardware-accelerated-android-virtualization-now-available/
- https://github.com/ReactiveCircus/android-emulator-runner

## Not yet proven
- The merged KVM setup has not yet run on the hosted runner.
- No evidence yet that /dev/kvm exists and is accessible on this particular runner.
- No evidence yet of Android API 35 boot, APK installation, or app launch after this change.
- No new APK was built by the PR checks.
- Physical POCO X4 GT media/PiP behavior is not covered.

## Next verification boundary
Run public workflow_dispatch on main against the exact private source SHA aea61f5d61b2e5fa31124a5bad7102141b0ff166. Accept the emulator gate only if logs prove KVM read/write access, emulator boot completion, exact APK installation, and app launch. If /dev/kvm is absent, record the runner limitation and investigate a $0 alternative; do not silently fall back to TCG.

## Project priority
This is one CI-infrastructure subtask within the larger development-process reorganization. Do not treat PR #41 as completion of the full reorganization. Keep the 0.002.0045 baseline; do not promote 0.002.0047 or start another PiP patch as a substitute for process work.
