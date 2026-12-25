# PRE-CHANGE CHECKPOINT — rerun 0.002.0045 after Kotlin/Gitleaks corrections

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Target branch: main
Private validation ref: ci/validate-youtube-pip-transition-20261225-final3
Private validation commit: 9d476bcff1125b2313ed5df6afe7a5528b4c27ce
PR: RelictSNG/Humshri-GPT#117

## Previous result
Run #6 / 51852838046 / job 160309479657:
- Kotlin compile failed at BrowserController.kt:1680:43: unresolved reference tab.
- One Gitleaks generic-api-key finding: PROJECT_MEMORY/CURRENT_STATE.md:9.
- zizmor, JS validation, patched GeckoView AAR preparation, Gradle setup and credential cleanup passed.
- No APK uploaded.

## Changes now present in both private candidate refs
- Resolve sourceTab once from nativePipSourceSession before the branch-specific PiP exit path; reuse it in both branches. This fixes the exact unresolved reference without changing PiP policy.
- Replace the malformed scope reference with sourceTab?.pipControlPort == null.
- Narrow .gitleaks.toml allowlist to one exact documented sentence in CURRENT_STATE.md, in addition to the pre-existing fingerprint exceptions. No global rule disable or broad path suppression.
- Checkpoint recorded in private repository at PROJECT_MEMORY/PRE_CHANGE_0.002.0045_KOTLIN_SCOPE_AND_GITLEAKS_FALSE_POSITIVE.md.

## Validation request
Run the existing trusted workflow against the exact private validation ref above. Do not upload APK or raw private logs. Verify Gitleaks is clean, Kotlin compilation passes, all unit tests pass, APK assembles, and checkout credentials are absent.

## Remaining application gate
The native PiP first-frame policy still treats unsupported/failed probes and control-port loss as successful frame readiness. This must be corrected and covered by tests before any APK is published or sent for POCO testing.
