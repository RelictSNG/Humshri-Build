# Public build security hardening checkpoint

Date: 2026-12-24
Repository: RelictSNG/Humshri-Build
Branch: main
Scope: public build infrastructure and source-export sanitizer only. No private Humshri source or browser behavior changes.

## Findings being addressed
1. The public repository checkout persisted its write-capable GITHUB_TOKEN in .git/config while Gradle executed copied source build scripts. A compromised or malicious build script could read it.
2. The source exporter rejected a few sensitive filenames but did not reject symlinks/special files and had no content-level high-confidence secret scan.

## Planned changes
- Disable persisted credentials on the public checkout.
- Authenticate the single public snapshot push using a one-command Git HTTP authorization header; verify no auth header is persisted before Gradle.
- Reject symlinks and non-regular files in the exported source tree and reject symlinked Gradle inputs.
- Add a conservative high-confidence secret scan over exported text files after sanitization. Fail closed without printing matched secret values.
- Keep workflow_dispatch-only; do not enable schedule or PR triggers.
- Preserve the private source repository, private APK, application ID separation, and current app behavior.

## Validation
- Review exact workflow and sanitizer diff.
- Run Python syntax and sanitizer tests where available.
- Run the public GitHub Actions workflow and verify source sync, unit tests, APK metadata/signature, artifact upload, and absence of persisted public-token credentials before Gradle.

## Status
- Checkpoint created before patch.
- Implemented: scoped push authentication, non-persisted checkout credentials, pre-Gradle credential guard, symlink/special-file rejection, high-confidence secret scan, README update.
- Commits: checkpoint `f961f9374f86ccbefa6c18a1b74b5956792391c4`; workflow `e8a798de36c61b8a117f5cd44821256914045726`; exporter `b248e5972698f6dcd55290a0c192d53c868db22e`; push trigger `a2e5980bfd2ad0504deb39d9b39744100c769571`; README `ad7ffbb08c068a420fe9a9b7d131a55c12f7b2bd`; scanner regex fixes `14a42b874d5ad8dc8808bbb4e74195a148cd394a` and `c34264e91746e461913183251e131e97d9d1a07b`.
- CI run #8 (`51665521801`) confirmed private checkout, source synchronization, and the no-persisted-credentials guard; Android/Gradle setup was still running at checkpoint update. Run #11 (`51665592363`) contains the final corrected scanner and is pending behind the serialized workflow.
- Pending: final CI result, unit tests, APK metadata/signature verification, and artifact upload.
- User feedback: authorized necessary changes after public build audit.
- Cost constraint: $0; no paid services or runners.
- Physical POCO testing is not part of this infrastructure-only patch.


## Follow-up patch: README/synchronizer contract

Date: 2026-12-25

### Finding
- Public README was rewritten for visitors and intentionally no longer contains the old internal-style `- App version:` line.
- The source synchronizer still required that exact line and failed before Gradle. Latest affected run: #13, run ID `51666569367`, commit `fe8fc8a705df601a5739437856ca1cc3290e10f9`; failing assertion: `Public README version line is missing`.

### Planned changes
- Make version display resilient: replace a legacy version line when present; otherwise insert a visitor-friendly current test-build version under the public build-status section.
- Keep private repository and branch identifiers out of visitor-facing README and public source-revision metadata; retain source commit SHA and version metadata for traceability.
- Preserve all source allowlists, sanitizer checks, token handling, app ID separation, and build behavior.

### Validation / status
- Inspected exact failed job log and current README/exporter/workflow.
- Patch not yet applied at checkpoint creation.
- Required validation: rerun public workflow through sync, credential guard, unit tests, APK metadata/signature, and artifact upload.
- No private app source or browser behavior changes; no paid services.


### Follow-up implementation status (2026-12-25)
- Implemented in `tools/sync_private_source.py`, commit `ee20b11b4e0432a80640761cafee92d5d5bfbca9`:
  - legacy README version line is replaced when present;
  - otherwise a visitor-facing current test-build version is inserted below the build-status heading;
  - public `SOURCE_REVISION.txt` now records only source commit and version metadata, not private repository or branch names.
- The preceding checkpoint commit `f224c203338e544c30c0b4cc550ff9579001b4a7` records this plan before implementation.
- Validation in progress: run `51666800419` is processing the checkpoint commit; run `51666822990` is queued for the exporter fix. The exporter-fix run must complete the full sync, credential guard, unit tests, APK metadata/signature checks, and artifact upload before this patch is considered verified.
- The prior README-triggered run `51666569367` failed at the obsolete README-line assertion; no Gradle build was started.


### Follow-up correction checkpoint (2026-12-25)
- The first exporter compatibility patch in `ee20b11b4e0432a80640761cafee92d5d5bfbca9` introduced a Python syntax error because a newline escape in the replacement block was written as a literal line break inside a quoted string.
- Runs `51666822990` and `51666864232` failed at Python parsing before source export or Gradle; no APK was produced.
- Planned correction: replace the complete README update block with a syntax-safe implementation; run Python compilation and a local fixture test before committing; then verify the public workflow end-to-end.
- No app source or browser behavior changes.


### Public analytics removal checkpoint (2026-12-25)

#### Finding
- Public source currently blanks PostHog configuration, but still exports the PostHog Android SDK dependency, PostHog imports/event calls in `BrowserController.kt`, and `HumshriApplication.kt` with PostHog initialization code. The public manifest still names that Application class.
- Public build must contain no PostHog SDK or event/init code, rather than relying only on blank configuration.

#### Planned changes
- In the public exporter only: remove the PostHog Gradle dependency and PostHog BuildConfig fields; remove the PostHog import/event calls from exported BrowserController source; remove exported HumshriApplication analytics class and its manifest application-name reference.
- Keep private source, private analytics configuration, and private browser behavior unchanged.
- Keep the public README free of private repository/branch names; keep SOURCE_REVISION metadata limited to commit/version.
- Validate exporter Python syntax, exact transformation fixtures, no PostHog references in exported tree, then run full public Actions build and APK verification.

#### Cost / scope
- No paid services, no new dependencies, no private app changes. Public test app only.


### Duplicate-tail correction checkpoint (2026-12-25)
- The latest exporter run exposed a second syntax issue: an obsolete duplicate tail remained after the final status print statements, producing an unmatched closing parenthesis at line 311.
- The active exporter logic above that point already contains the intended README fallback, public analytics stripping, and secret/symlink scans.
- Planned correction: remove only the duplicated trailing fragment after the final `private_signing_material=excluded` print; retain the complete first implementation. Verify the resulting file ends at the expected print statements and rerun CI.


### Scoped push-auth correction checkpoint (2026-12-25)
- The corrected exporter completed source synchronization and analytics stripping successfully on run `51667320587`: version `0.002.0014`, code 17; it removed the public PostHog Application class and reported analytics disabled.
- The same run failed at the public snapshot push with `fatal: could not read Username for 'https://github.com'`. No Gradle step ran and no APK was produced.
- Planned correction: replace the URL-scoped one-command extraheader with a temporary runner-local GIT_ASKPASS helper. The helper supplies username/password only to the single push process; delete the helper and unset token variables immediately afterward. Keep checkout `persist-credentials: false` and the pre-Gradle no-persisted-credentials guard.
- No token value is to be logged or written to repository configuration/files. Validate the push, guard, full Gradle build, APK metadata/signature, and artifact upload.


### Askpass script generation correction checkpoint (2026-12-25)
- The first GIT_ASKPASS attempt failed because the YAML block's heredoc terminator was indented, so the shell consumed the rest of the workflow script as heredoc content.
- The second attempt failed because line continuations were over-escaped; the shell treated the script lines as commands.
- Planned correction: generate the runner-local askpass script with one single-line `printf '%s\\n' ...` command, avoiding heredoc and line-continuation parsing entirely. The script remains under `RUNNER_TEMP`, outside the repository, and is deleted immediately after the push.
- No token was printed or persisted; no Gradle build ran in these attempts.


### Askpass newline-escape correction checkpoint (2026-12-25)
- The single-line askpass generator reached the push step, but Git could not execute the temporary helper. The generated script did not contain real line breaks because the outer workflow printf format was over-escaped.
- Planned correction: use one literal backslash-n in the outer printf format and in the embedded helper printf strings, then rerun the public build. A local shell test with a dummy token verified the intended script logic; the workflow escaping must match that exact form.
- The token remained masked and was not persisted; the push failed before any Gradle build.


## Isolated validation checkpoint — Humshri 0.002.0019

Date: 2026-12-25
Validation branch: `validation/geckoview-0.002.0019`
Private source SHA to check out read-only: `4a30683acf9473c2e3daaf25350f3acbde0816ef`
Expected versionName: `0.002.0019`; versionCode: `22`

### Included changes
- Recreate the visible GeckoView/TextureView surface after Activity background/resume using existing Compose `viewGeneration`.
- Reassert active/focused state after the new GeckoView attaches.
- PiP eligibility allows current fullscreen, a 3-second fullscreen-exit transition, or an app-initiated pending request; rejects unrelated embedded/non-fullscreen video.
- Remove fragile media delegate state checks from Gecko's PiP entry callback; rely on Gecko's PiP request result to indicate whether a playing video can be cloned.
- Add four unit tests for PiP transition policy.
- Align source keep-active handling with Mozilla's GeckoView example.

### Isolation and validation
- Only sanitized public test package `com.humshri.geckospike.publicbuild` is built.
- Private source checkout is read-only and pinned to the exact SHA above.
- Sanitization happens only in ephemeral runner workspace; no private source/APK/keystore is committed.
- Stable public-only test signing identity; artifact retention 1 day.
- Run `testDebugUnitTest assembleDebug`; verify app ID, version, source SHA, signature and SHA-256.
- No main branch, release, or production signing key changes.
- No CI result exists yet. Physical POCO X4 GT verification remains pending.


### Final source pin update before validation
- Final private source SHA (includes the resume-preview safeguard and updated private recovery checkpoint): `4a30683acf9473c2e3daaf25350f3acbde0816ef`.
- On resume-triggered GeckoView recreation, the release callback skips capturing the transient black frame as a tab preview.
- No build result yet.


### Queue isolation note
- This retry branch duplicates the same isolated validation configuration to avoid waiting behind an older queued runner on the primary validation branch.
- Source pin remains exactly `4a30683acf9473c2e3daaf25350f3acbde0816ef`.
- No application source or build settings differ from the primary 0.002.0019 candidate.


## Isolated diagnostic-only validation — Humshri 0.002.0020

Date: 2026-12-25
Public validation branch: `validation/geckoview-0.002.0020-diagnostics`
Private source repository: `RelictSNG/Humshri-GPT`
Exact private source commit to checkout read-only: `91109b8a3a046a6382b4a41d03fc37e8e91b3467`
Expected public package: `com.humshri.geckospike.publicbuild`
Expected versionName: `0.002.0020`; versionCode: `23`
Artifact: `Humshri-0.002.0020-diagnostics`

### Scope
- Diagnostic-only source changes. No PiP behavior/eligibility/session/task/Activity policy change.
- App-private bounded diagnostic journal and Settings copy action.
- Logs distinguish Android leave callbacks, app eligibility decisions, Gecko request/delegate response, token-backed clone creation, Activity launch/create, native PiP entry result, PiP mode callbacks, and cleanup.
- Records Android SDK/device model, target SDK, PiP feature and PiP AppOps mode.
- Does not record page URLs, page content, media title, placement token contents, credentials, or account data.
- Functional root cause and fix are deliberately pending device log review.

### Security and validation plan
- Public repository only receives sanitized exported source; private checkout is read-only and pinned to the exact source SHA.
- Stable public-only test signer; no private signing material or analytics credentials.
- Run unit tests + assembleDebug; verify package, version, source SHA, signature, APK SHA-256, and one-day artifact.
- No merge, release, or main branch changes.
- Emulator can check build/install/launch and log-copy UI only. PiP behavior must be tested on POCO X4 GT.
- Cost limit remains $0.
- Checkpoint written before changing the workflow source pin or triggering CI.


### Final pre-build source review correction
- Final source implementation SHA pinned for this validation: `91109b8a3a046a6382b4a41d03fc37e8e91b3467` (diagnostic-only code and version 0.002.0020; the following private-repository checkpoint commit only records review notes and does not change application source).
- Strict review corrected the nullable active-tab capture in the async PiP request callback and safely handles a missing AppOpsManager service.
- No functional PiP policy or lifecycle change was introduced.

- Trigger note: final reviewed workflow pin committed atomically with this checkpoint; build is initiated by the subsequent contents-API push event.

- Parallel validation branch created to avoid a stale queued run; source pin and build inputs are unchanged.


### Diagnostic compile correction before retry
- Initial build #38 failed only because diagnostic lifecycle logging used `hasWindowFocus` as a property; Kotlin requires `hasWindowFocus()`.
- Five occurrences corrected in the private source. No PiP behavior changed.
- Retry pins exact corrected source SHA `91109b8a3a046a6382b4a41d03fc37e8e91b3467`.
- Failed run produced no APK and no artifact is to be used.

- Trigger note: corrected source pin committed; this contents update starts the isolated retry workflow.

- Isolated final retry branch created with the corrected source pin; build configuration is otherwise unchanged.


### Kotlin string-template correction before final retry
- The preceding build still failed because `$hasWindowFocus()` is parsed as a variable template, not a method call. Corrected to `${hasWindowFocus()}` in all five log strings.
- Exact source SHA for this retry: `91109b8a3a046a6382b4a41d03fc37e8e91b3467`.
- Diagnostic-only; no browser/PiP behavior changed. Earlier failed builds produced no usable APK.

- Trigger note: final Kotlin string-template correction pinned; run isolated validation against the exact source SHA above.
