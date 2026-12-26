# Pre-change checkpoint — move Humshri build execution to public Actions and pin approved 0045 source

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Base: main @ ea865aaac9a6845c0b6547b9f87fb3517436be42
Private repository: RelictSNG/Humshri-GPT
Approved app baseline: ci/humshri-0045-baseline @ 4712bbd80acf6c15416ff328376a3b089053d78e
Android source commit anchor: aea61f5d61b2e5fa31124a5bad7102141b0ff166
Agreed version: 0.002.0045 / versionCode 48

## Evidence
- Public runner executed trusted dual-revision control-plane validator run #15 successfully (485/485 tests, registry parser, project-state validator, YAML and actionlint).
- Private repository Actions jobs repeatedly fail before runner assignment (runner_id=0, no steps), including minimal one-step workflow. Private Actions are not required for this plan.
- Existing public-build.yml hardcodes private source commit 3662cfb5fb4cb520cc0077f143e4d26078fe4831 (0046 candidate), has push trigger and can automatically build a different source revision than the user's approved 0045 baseline.
- Existing public-build workflow already checks out private source with read-only token, copies an allowlisted snapshot, runs JS checks, Gradle tests/build, emulator smoke, and uploads APK named Humshri.apk.
- Existing private-source-validation.yml and private-control-plane-validation.yml already demonstrate public-runner read-only checkout of private source.

## Planned change
- Make public-build.yml explicitly workflow_dispatch-only.
- Add required exact source SHA input, defaulting to approved 0045 Android source anchor aea61f5d61b2e5fa31124a5bad7102141b0ff166.
- Validate SHA format before checkout; checkout that exact SHA instead of hardcoded 0046 commit.
- Keep private token read-only and non-persisted; retain allowlisted public snapshot, existing build/test/emulator gates, signer checks and artifact integrity.
- Do not run or publish a build as part of this PR. A later manual dispatch against the exact approved SHA is a separate verification step.

## Acceptance
- PR checks pass on public Actions.
- Workflow has no push trigger and no private-repo Actions dependency.
- Exact source SHA is used for checkout and recorded in SOURCE_REVISION.txt/artifact.
- Existing Android tests/build, emulator smoke, signing identity and APK naming remain unchanged.
- No auto-run on arbitrary private pushes; no secrets added; no paid services.

## Out of scope
- No app source or version changes.
- No issue-to-PR autonomous writeback yet; current public workflow's private token is read-only.
- No change to canonical task registry or zero-cost activation gate.