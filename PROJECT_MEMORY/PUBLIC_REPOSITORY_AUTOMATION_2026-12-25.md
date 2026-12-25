# Public repository automation checkpoint — 2026-12-25 (phase 2)

## Scope and baseline
- Repository: `RelictSNG/Humshri-Build` (public).
- Base branch: `main`, exact start SHA: `fa629320e74fe9916e48a5eef32a26c2c924b21f`.
- Working branch: `automation/public-pr-security-ci`.
- PR: #13 — https://github.com/RelictSNG/Humshri-Build/pull/13
- Latest branch commit at this checkpoint: `6d7bb7ccdccfb2ed453fd2053ec62891bc452d4e`.
- Prior PR #7 already merged: `77d57e6015858ea0fa20056a964f258d3dea73e1`; public Dependabot and CodeQL workflows active on main.

## User authorization and constraints
- User explicitly instructed "Делай" for the proposed automation expansion.
- Preserve $0 budget; use free public-repository features and open-source Actions.
- Never expose/use private-source credentials in untrusted PR workflows.
- No application source, package ID, version, signing or runtime changes.

## Confirmed architecture
- Trusted `public-build.yml` checks out private source with `HUMSHRI_SOURCE_READ_TOKEN`, synchronizes an allowlist and pushes the public snapshot. It triggers only on main push or manual dispatch. It is not invoked for PRs.
- Public Gradle build requires patched GeckoView AAR from Mozilla Maven. Public patcher and vendor files are in the repo.
- Matching build environment: JDK 17, Android SDK 37/build-tools 37.0.0, Gradle 9.3.1, GeckoView `163.0.20261218090400`.
- A separate licensed Gitleaks Action was not added because it introduces license dependence and overlaps GitHub's free public-repository Secret Scanning. Native secret scanning/push protection settings are not yet inspected/enabled.

## Implemented on PR #13
1. `.github/workflows/pr-validation.yml`: PR-only read-only validation. Checks JS syntax/tests, downloads and patches public GeckoView AAR, runs Gradle unit tests and debug assemble, verifies patched actor in APK. No secrets, private checkout, write permission, signing cache or artifact publication.
2. `.github/workflows/zizmor.yml`: workflow security audit on PR/main/schedule. Pinned action commit `53290badfa369cb0bf7ad16342cb62c2fa47ac7b` (v0.8.0), scanner binary pinned to 1.31.1, annotations mode.
3. `.github/workflows/dependency-review.yml`: pinned action commit `a1d282b36b6f3519aa1f3fc636f609c47dddb294` (v5.0.0), moderate-or-higher vulnerability threshold. Preflight checks whether GitHub Dependency Graph is enabled; if disabled, it emits a warning and skips rather than failing every PR.
4. `.github/workflows/scorecard.yml`: default-branch push, branch protection rule and weekly schedule only; pinned Scorecard v2.6.0 commit `23f22cd43608bae7a1f1fa2603d7314dee9538a5`, checkout v7, upload-artifact v7 and CodeQL upload action v4.39.3; follows official public-repo template.
5. `.github/dependabot.yml`: added `cooldown.default-days: 7` for Gradle and Actions version updates. Security updates remain immediate; GitHub documents cooldown as applying only to version updates.

## Validation observations so far
- First PR run: JS validation passed; JDK 17, Android SDK 37 and Gradle 9.3.1 setup passed; GeckoView AAR download/patch succeeded. Gradle test/build was cancelled when PR head changed during iteration, so Android build result is still pending.
- First CodeQL PR run: initialization and toolchain setup passed; Kotlin compile was cancelled when PR head changed. Needs a fresh complete run.
- First zizmor run correctly caught Dependabot cooldown defaults under 7 days; fixed by explicit 7-day cooldown and pinned scanner binary. Needs a fresh complete run.
- First Dependency Review run failed because GitHub Dependency Graph is disabled for this repository. Workflow was changed to preflight and skip with a warning until the setting is enabled. The follow-up run observed so far still executed the earlier workflow revision; a fresh run on latest PR head is required.
- Scorecard does not run on PR by design; it starts after merge on main push or on its weekly schedule.

## Pending and constraints
- PR #13 must not be merged until fresh checks for the latest head complete. Do not treat cancelled runs as successful.
- Dependency Graph cannot be enabled through the available GitHub connector permissions. Owner must enable it in repository Settings > Code security and analysis > Dependency graph for Dependency Review to become active; until then the workflow explicitly skips with a warning.
- Branch protection/rulesets remain unverified (previous read returned 403). Checks are not confirmed as merge-required.
- SBOM and artifact provenance are deferred until the existing privileged APK publication workflow can attach them without weakening its trust boundary.
- Private repository automation is not yet changed; no claim that private repo security CI is complete.
- Existing browser bugs untouched: PiP briefly black before frame returns; media notification elapsed and duration both report 00:06 for an approximately 50-minute video; YouTube preroll ad observed.
