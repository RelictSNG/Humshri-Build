# Build run #84 checkpoint — approved 0.002.0045

Date: 2026-12-26
Workflow run: https://github.com/RelictSNG/Humshri-Build/actions/runs/51954371966
Run ID: 51954371966
Run number: 84
Event: workflow_dispatch
Workflow head: 244db8b43bd587f870dabd56b87b4d83f3b13308
Requested private source SHA: aea61f5d61b2e5fa31124a5bad7102141b0ff166
Private repo: RelictSNG/Humshri-GPT

## Confirmed passed
- Exact source SHA input validation passed.
- Private checkout completed; explicit git rev-parse equality check passed.
- Allowlisted source sync passed.
- GeckoView content script validation passed.
- No persisted Git credentials assertion passed.
- JDK 17, Android SDK, patched GeckoView 163 AAR setup and signing key availability passed.
- Gradle unit tests and debug APK assembly passed: BUILD SUCCESSFUL, 44 actionable tasks.
- APK metadata/package verification step completed successfully.

## Failed gate
- Android API 35 emulator smoke step failed: timeout waiting for emulator to boot.
- Job log repeatedly reports `adb: device 'emulator-5554' not found` during `getprop sys.boot_completed`, then connection refused while trying to kill emulator.
- Smoke action configured 600-second boot timeout, 2 cores, AVD name test, emulator port 5554, disable-linux-hw-accel auto.
- The failure is in emulator availability/boot, before any reported app install/launch result. Do not label this an application crash or a successful smoke test.
- Because upload step is gated on successful smoke, no workflow artifact was uploaded; API reports zero artifacts.

## Interpretation
The public runner now successfully retrieves the exact approved private source and compiles/tests/packages it. The current blocker is emulator startup on the hosted runner, not source checkout or Gradle compilation. App runtime remains unverified.

## Next investigation
- Inspect the pinned emulator action and runner virtualization capabilities/logs to establish why no emulator device is registered with adb.
- Compare supported emulator configuration and use an explicit software-rendered/no-KVM mode if supported by the action, not speculative repeated reruns.
- Ensure APK, checksum, source revision and unit-test report are uploaded even when emulator startup fails, while preserving smoke failure as a release-blocking status.
- Do not rerun repeatedly until a changed, evidence-based emulator configuration is prepared.
- Do not ask the user to install an APK yet: no artifact exists from run #84.

## Safety
- No app source changes, version changes, or physical-device claims.
- No APK artifact was published; no user installation requested.