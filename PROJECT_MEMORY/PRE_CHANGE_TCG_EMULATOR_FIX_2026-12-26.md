# Pre-change checkpoint — fix emulator TCG opt-in and action script parsing

Date: 2026-12-26
Base: main @ 8d354c74f78101c484ffdd5bd3039ddcdcc00cae
Reference build: run #84 / 51954371966
Approved app source: aea61f5d61b2e5fa31124a5bad7102141b0ff166 (0.002.0045)

## Confirmed root cause
- Pinned ReactiveCircus/android-emulator-runner v2.38.0 source was inspected.
- Its Linux auto mode detects /dev/kvm; when unavailable it sets disableLinuxHardwareAcceleration=true and appends `-accel off`.
- Run #84 log explicitly reports: `Software CPU emulation (-accel off) is not supported. A hardware CPU accelerator is required (or set ANDROID_I_WANT_MY_TCG=yes to force TCG software emulation).`
- Emulator process exits immediately; subsequent adb device-not-found messages and 600-second timeout are secondary symptoms.
- A separate earlier public TCG experiment succeeded in booting API 35 after setting ANDROID_I_WANT_MY_TCG=yes (boot took about 11m53s).

## Additional confirmed workflow defect
- ReactiveCircus action v2.38.0 `script-parser.ts` splits script input on newline into separate shell commands.
- public-build.yml still passes a multi-line Python invocation with backslash continuations, although a wrapper script should be used to keep the action script a single command.
- Existing `tools/run_android_emulator_smoke.sh` targets the separate artifact-download workflow's `candidate/` layout and is not compatible with public-build.yml `dist/` layout; do not reuse it unchanged.

## Planned change
- Add a dedicated one-line wrapper for public-build smoke using dist/Humshri.apk and root SOURCE_REVISION.txt, writing dist/ANDROID_EMULATOR_SMOKE.json.
- Replace inline multiline action script with a single `bash tools/run_public_build_emulator_smoke.sh` command.
- Set `ANDROID_I_WANT_MY_TCG=yes` in the emulator action step environment so the emulator's documented software CPU emulation mode is explicitly enabled on runners without KVM.
- Add contract tests asserting the env opt-in and single-line wrapper usage, and checking wrapper paths match artifact layout.

## Acceptance
- Python tests pass; YAML parses; actionlint/security checks pass.
- Exact source build later proves emulator boots, installs and launches APK.
- Artifact remains available on failure with explicit smoke status; smoke failure remains job failure.

## Scope
- No app source/version changes, no new services/secrets/costs, no private Actions dependency.
- TCG is a slow technical filter only; it does not certify real-device media/PiP behavior.