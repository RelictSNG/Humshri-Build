# PRE-CHANGE CHECKPOINT — expose sanitized Kotlin compiler diagnostics

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Target branch: main

## Trigger
Public zero-cost validation run #5 (run ID 51851539987, job 160305936338) checked private source commit 6660bf2f52c2b9bc456d7ed706e7e82ac4b1b903 from ci/validate-youtube-pip-transition-20261225-final3. Security/workflow/JavaScript/AAR setup passed, but Gradle failed at :app:compileDebugKotlin.

The public workflow intentionally withholds raw private Gradle logs. Its current failure summary omits Kotlin compiler diagnostics, preventing a precise source correction. Private repository Actions run 51851711434 did not start a runner (runner_id=0), so it provides no compiler output.

## Planned change
- Modify only .github/workflows/private-source-validation.yml.
- On Gradle failure, print only compiler diagnostic lines matching Kotlin's structured "e: <file>:<line>:<column> <message>" form.
- Normalize absolute runner paths to the private module-relative path.
- Strip any source-code excerpts and avoid printing stack traces, environment, credentials, or raw Gradle output.
- Keep existing generic failure summary and nonzero exit behavior.
- Do not upload logs, source archives, test reports, or APKs.

## Rationale
Obtain the minimum diagnostic needed to identify the exact Kotlin compile error without exposing private source contents in public logs. This is a CI observability correction, not an application-code patch.

## Constraints
- $0 GitHub Actions only.
- Private source checkout remains read-only and credentials must not persist.
- No application behavior changes, merge, APK publication, or physical-device test from this checkpoint.
- After this change, rerun validation against the exact 0.002.0045 candidate ref and use the emitted diagnostic to decide the smallest verified source correction.
