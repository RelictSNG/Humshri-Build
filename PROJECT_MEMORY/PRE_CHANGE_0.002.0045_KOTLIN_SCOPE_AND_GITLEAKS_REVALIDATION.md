# PRE-CHANGE CHECKPOINT — rerun 0.002.0045 after Kotlin/Gitleaks corrections

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Target branch: main
Private validation ref: ci/validate-youtube-pip-transition-20261225-final3
Private validation commit: ee12b0da55781b61cc7d20232a42cecff14d7daa
PR: RelictSNG/Humshri-GPT#117

## Previous result
Run #6 / 51852838046 / job 160309479657:
- Kotlin compile failed at BrowserController.kt:1680:43: unresolved reference tab.
- One Gitleaks generic-api-key finding: PROJECT_MEMORY/CURRENT_STATE.md:9.
- zizmor, JS validation, patched GeckoView AAR preparation, Gradle setup and credential cleanup passed.
- No APK uploaded.

## Changes now present in both private candidate refs
- Resolve sourceTab once from nativePipSourceSession before the branch-specific PiP exit path; reuse it in both branches. This fixes the exact unresolved reference without changing PiP policy.
- Replace the malformed scope reference with the sourceTab-based check; the normal restore branch now mirrors the existing Compose-rebind media-playing condition.
- Add a pure native-PiP frame-readiness policy and unit tests: only a valid requestVideoFrameCallback presentation or a ready paused frame can satisfy the HTML-video signal.
- Probe send failure, unsupported/failed probe, waiting state and control-port disconnect no longer count as a presented frame. Gecko onFirstComposite remains independently required.
- Narrow .gitleaks.toml allowlist to one exact documented sentence in CURRENT_STATE.md, in addition to the pre-existing fingerprint exceptions. No global rule disable or broad path suppression.
- Checkpoint recorded in private repository at PROJECT_MEMORY/PRE_CHANGE_0.002.0045_KOTLIN_SCOPE_AND_GITLEAKS_FALSE_POSITIVE.md.

## Validation request
Run the existing trusted workflow against the exact private validation ref above. Do not upload APK or raw private logs. Verify Gitleaks is clean, Kotlin compilation passes, all unit tests pass, APK assembles, and checkout credentials are absent.

## Remaining application gate
The native PiP first-frame gate has been tightened in source and covered by unit tests. CI run #7 may have checked an earlier branch head; run #8 was queued after the latest commit to validate the exact current revision. Do not publish APK or request POCO testing until run #8 confirms the latest source SHA and all checks pass.
