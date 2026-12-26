# PRE-CHANGE CHECKPOINT — TCG environment scope correction

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Base: main @ ccd6b6bd0c6a25d35d4e2f9ff8fc8713811101ca
Previous PR: #39 (merged)
Failed post-merge run: #87 / 51957060248

## Confirmed failure
- PR #39 placed ANDROID_I_WANT_MY_TCG under the action's `with:` inputs.
- Pinned ReactiveCircus/android-emulator-runner v2.38.0 action.yml declares no `env` input.
- GitHub rejected/failed the push-triggered workflow before creating any jobs (jobs endpoint returned total_count=0).
- Therefore the TCG opt-in was not passed as an environment variable and emulator boot was not tested.

## Planned correction
- Move ANDROID_I_WANT_MY_TCG=yes to the step-level `env:` mapping, adjacent to `uses:` and `with:`.
- Keep the one-line smoke wrapper unchanged.
- Add a regression contract test that checks indentation/structure or parses YAML and verifies env is a step property, not an action input.
- Do not claim emulator success until an actual build run boots, installs and launches the APK.

## Acceptance
- PR checks pass.
- Main workflow creates a job and executes source sync/build.
- TCG emulator boots and smoke installs/launches exact APK from approved source SHA 0.002.0045.
- APK artifact and reports upload even on smoke failure; smoke failure remains a failed quality gate.

## Scope and safety
- CI-only change; no Android source/version changes.
- No private Actions, paid services, new secrets, or billing changes.
- Emulator validation is not physical POCO media/PiP certification.
