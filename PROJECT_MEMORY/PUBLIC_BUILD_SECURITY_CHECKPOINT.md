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


## Isolated validation build checkpoint — Humshri 0.002.0018

Date: 2026-12-25
Public validation branch: `validation/geckoview-0.002.0018`
Private source SHA pinned in workflow: `999320c637f9c5157b550d6ac17283928649450c`
Version expected: `0.002.0018` / versionCode `21`

### Scope
- Build the sanitized public test package only: `com.humshri.geckospike.publicbuild`.
- Include the new dedicated Gecko PiP Activity/session handoff and the YouTube auth redirect guard.
- Private source is checked out read-only at the exact pinned SHA and sanitized only inside the ephemeral runner.
- No private source, APK, keystore, or repository metadata is committed to this public branch.
- No public `main`, private `main`, release, or production signing key is touched.
- Stable public-only test keystore is used; artifact retention is 1 day.
- CI runs `testDebugUnitTest assembleDebug`, then verifies app ID, version, source SHA, APK signature and unit-test XML before upload.

### Status at checkpoint creation
- Validation branch created from the previous isolated validation branch.
- Workflow source pin and artifact label updated for 0.002.0018.
- Build has not yet been triggered/completed.
- Pending: workflow success, test counts, signer fingerprint, APK size/SHA-256 and artifact availability.
- Physical device testing remains exclusively on POCO X4 GT after artifact verification.
- Cost constraint remains $0.


## Isolated validation result — Humshri 0.002.0018 SUCCESS

- Workflow run #22 / ID `51687380927`: success.
- Workflow: https://github.com/RelictSNG/Humshri-Build/actions/runs/51687380927
- Source SHA checked out read-only: `999320c637f9c5157b550d6ac17283928649450c`.
- Gradle: `testDebugUnitTest assembleDebug`; BUILD SUCCESSFUL in 3m 40s.
- Tests: 25 passed, 0 failures, 0 errors, 0 skipped.
- App ID: `com.humshri.geckospike.publicbuild`.
- Version: `0.002.0018`, versionCode `21`.
- APK: `Humshri.apk`, 221642451 bytes.
- APK SHA-256: `6bce062e8b218903a6b101246c8387fc5757684981f9496f1c2d7e6f22cccae2`.
- V2 signature verified. Public-only test certificate SHA-256: `ccdbff39fb2197e1c3d310df93340aaa90e400b13e3c5a962f01b707c9e00b15`.
- Artifact ID `17810035407`, name `Humshri-0.002.0018-standalone-test`, expiry `2026-12-25T23:40:21Z`.
- Artifact ZIP SHA-256: `e7149ff2654f2c1131d41c568997f4bd6e6ae3d6a2b50285b26dd900df8f3017`.
- Local ZIP checksum verified; extracted APK SHA-256 matches CI exactly.
- The artifact was not committed to this repository. Only the sanitized public test package was built.
- PR #2 against validation branch 0017 was closed unmerged after the successful run. PR #1 to main was also closed unmerged. Public `main` remains untouched.
- Remaining validation: physical POCO X4 GT tests for YouTube login/resume and fullscreen-to-PiP. No claim of physical correctness until user confirms.
