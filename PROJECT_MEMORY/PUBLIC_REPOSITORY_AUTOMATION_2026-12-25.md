# Public repository automation checkpoint — 2026-12-25

## Scope
Repository: `RelictSNG/Humshri-Build` (public).
Base branch: `main`.
Exact base SHA: `07325bf0a3281ca6f7c87c9fd11a5d9b4bbcd303`.
Working branch: `maintenance/public-repo-security-automation`.

## User authorization
The owner requested implementation of useful GitHub repository automation while preserving the $0 budget and keeping the private source repository private.

## Audit findings
- Private source repository `RelictSNG/Humshri-GPT` already has Dependabot configured for Gradle and GitHub Actions on its active branches.
- Private repository CodeQL/code scanning is not enabled because the current private Free-plan setup lacks GitHub Code Security entitlement.
- Public build repository contains the curated Kotlin/Android source snapshot and is eligible for public-repository CodeQL scanning.
- Public build workflow uses private-source read credentials only for trusted main/dispatch execution; this change adds a separate security workflow that does not read secrets or execute the build workflow.

## Intended changes
1. Add public-repository Dependabot updates for Gradle and GitHub Actions.
2. Add CodeQL Kotlin/Java security analysis on trusted main pushes, pull requests targeting main, and weekly schedule.
3. Keep all external Actions pinned to full commit SHAs, with read-only source permissions and narrowly scoped CodeQL report permission. Use CodeQL `autobuild`: GitHub documents that `none` analyzes Java only and excludes Kotlin; Humshri must analyze Kotlin too.
4. Do not modify application source, version, package ID, signing, public build workflow, or private repository configuration.

## Files
- `.github/dependabot.yml`
- `.github/workflows/codeql.yml`
- `PROJECT_MEMORY/PUBLIC_REPOSITORY_AUTOMATION_2026-12-25.md`

## Validation plan
- Parse YAML and validate workflow syntax/action references in the PR checks.
- Confirm CodeQL workflow is listed and starts on the intended triggers after merge.
- Confirm Dependabot configuration is accepted by GitHub after merge.
- CodeQL findings, if any, must be triaged; adding the workflow is not proof of a clean scan.

## Constraints and pending work
- No paid services, runners, APIs, or subscriptions.
- Main has no branch protection because this repository uses GitHub Free; changes are isolated on a maintenance branch and will be submitted as a PR.
- The private repository's Dependabot configuration remains unchanged.
- No APK build or physical-device test is required because no Android source or build configuration changes are made.
- Current browser feedback remains unchanged: YouTube PiP briefly shows a black frame before video returns; notification elapsed and duration both report 00:06 for an approximately 50-minute video; a YouTube preroll ad was observed. None of these behaviors is addressed by this repository-automation change.
