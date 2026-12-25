# PRE-CHANGE CHECKPOINT — public private-source validation ref fix

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Branch: main
Scope: CI workflow-only correction; no application source, build patcher, signing key, APK publication, or production app changes.

## Confirmed failure

- Public validation workflow: `.github/workflows/private-source-validation.yml`.
- Run #4 / ID `51848147050` set job-level `SOURCE_REF=ci/validate-youtube-pip-transition-20261225-final`.
- Raw job logs prove the private checkout step actually used `ref: automation/security-workflows`, because its expression independently fell back to that literal instead of using `SOURCE_REF`.
- Checked-out SHA `ad2888dc5b0c2271810d657f6732d2a5a92bfdff` is Humshri 0.002.0044 / versionCode 47, not candidate 0.002.0045 / versionCode 48.
- Therefore run #4 did not validate the requested candidate. Its successful 41 tests and debug assemble apply only to 0.002.0044.
- The run's final gate also failed on two Gitleaks potential findings. The checked-out source did not contain the candidate's `.gitleaks.toml`.

## Exact candidate to validate

- Private repository: `RelictSNG/Humshri-GPT`.
- Private ref: `ci/validate-youtube-pip-transition-20261225-final3`.
- Verified metadata: versionName `0.002.0045`, versionCode `48`.
- Verified critical source files `BrowserController.kt`, `pip-lifecycle.js`, and `YouTubeVideoEventPolicyTest.kt` are byte-identical to PR #117 head branch.
- The ref contains `.gitleaks.toml`; its narrow allowlist covers documented APK SHA-256 and keytool certificate SHA-256 lines only. Its effectiveness must be confirmed by the rerun.

## Planned workflow-only changes

1. Set the workflow_dispatch default and job-level fallback to `ci/validate-youtube-pip-transition-20261225-final3`.
2. Make the private checkout step use the already validated `env.SOURCE_REF`; eliminate the independent hardcoded `automation/security-workflows` fallback.
3. Keep the workflow on public `main`, with push trigger limited to this workflow file; retain read-only private checkout, no persisted credentials, no artifact upload, and $0 public runner.
4. Trigger a fresh public run via the workflow-file push and inspect the raw logs. Acceptance requires:
   - actual checkout ref = `ci/validate-youtube-pip-transition-20261225-final3`;
   - actual checked-out SHA recorded in the final summary;
   - source `versionName=0.002.0045`, `versionCode=48`;
   - JavaScript checks, GeckoView 163 AAR patch, Gradle unit tests, and APK assembly pass;
   - Gitleaks either returns clean or reports only specifically reviewed non-secret fingerprints with a narrow allowlist;
   - no APK or private source logs are uploaded.

## Constraints

- This workflow validation is not physical device acceptance.
- Do not merge private PR #117 or publish an APK from this workflow.
- Do not expose private source contents or raw Gradle logs in public output.
- Keep the user policy at $0; no paid runners/services.
- If the exact source SHA is not the expected 0.002.0045 revision, treat the run as invalid regardless of green status.
