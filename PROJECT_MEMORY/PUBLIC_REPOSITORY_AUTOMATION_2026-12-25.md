# Public repository automation checkpoint — 2026-12-25 (phase 2)

## Scope and baseline
- Repository: `RelictSNG/Humshri-Build` (public).
- Base branch: `main`, exact start SHA `fa629320e74fe9916e48a5eef32a26c2c924b21f`.
- Working branch: `automation/public-pr-security-ci`.
- PR #13: https://github.com/RelictSNG/Humshri-Build/pull/13
- Latest branch commit at this checkpoint: `2a9098c63da522b27ee5ac3f6dc945cfda494f61`.
- Prior PR #7 merged as `77d57e6015858ea0fa20056a964f258d3dea73e1`; Dependabot and CodeQL were active on main.

## User authorization and constraints
- User explicitly instructed "Делай" for the automation expansion.
- Preserve $0 budget; use free public-repository features and open-source Actions.
- Never expose/use private-source credentials in untrusted PR workflows.
- No application source, package ID, version, release signing configuration or runtime behavior changes.

## Confirmed architecture
- Trusted `public-build.yml` checks out private source with `HUMSHRI_SOURCE_READ_TOKEN`, synchronizes an allowlist and pushes the public snapshot. It triggers on manual dispatch and selected app/build input changes on main, not arbitrary documentation/security-workflow-only changes.
- Public Gradle build requires patched GeckoView AAR from Mozilla Maven. Public patcher and vendor files are in the repo.
- Matching build environment: JDK 17, Android SDK 37/build-tools 37.0.0, Gradle 9.3.1, GeckoView `163.0.20261218090400`.
- GitHub Secret Scanning, push protection and Dependabot alerts are not yet verified/enabled in repository settings.

## Implemented on PR #13
1. `.github/workflows/pr-validation.yml`: PR-only read-only validation. Checks JS syntax/tests, downloads and patches public GeckoView AAR, runs Gradle unit tests and debug assemble, verifies patched AAR in APK. No secrets, private checkout, write permission, signing cache or artifact publication. Creates a fresh ephemeral debug key because the app's public test signing config requires one.
2. `.github/workflows/zizmor.yml`: workflow security audit on PR/main/schedule; pinned action commit `53290badfa369cb0bf7ad16342cb62c2fa47ac7b` (v0.8.0), scanner binary pinned to 1.31.1, annotations mode. Checkout action pinned to v7.0.1 with matching version comment.
3. `.github/workflows/dependency-review.yml`: pinned action commit `a1d282b36b6f3519aa1f3fc636f609c47dddb294` (v5.0.0), moderate-or-higher threshold. Preflight skips only HTTP 404 (expected when Dependency Graph is not enabled); 403 and other unexpected statuses fail loudly.
4. `.github/workflows/scorecard.yml`: default-branch push, branch-protection-rule event and weekly schedule only; pinned Scorecard v2.6.0 commit `23f22cd43608bae7a1f1fa2603d7314dee9538a5`, checkout v7, upload-artifact v7 and CodeQL upload action v4.39.3.
5. `.github/workflows/codeql.yml`: CodeQL Kotlin/Java manual build; checkout action updated to v7.0.1.
6. `.github/workflows/public-build.yml`: push trigger now filters to app/build inputs and the public-build workflow itself. Future docs/security-workflow-only pushes won't cause redundant APK builds. Since this PR modifies `public-build.yml`, merging it will trigger one validation build.
7. `.github/dependabot.yml`: seven-day cooldown for Gradle and Actions version updates; security updates are not delayed.

## Validation observations
- On PR head `606760929d3e9cccef0524bb98b3fe28e7a93905`, CodeQL succeeded, zizmor succeeded, and Android PR validation succeeded end-to-end: JS checks, JDK/SDK setup, GeckoView AAR download/patch, Gradle unit tests, `assembleDebug`, and APK verification. The temporary debug key fixed the earlier `:app:validateSigningDebug` failure. APK was not uploaded/published.
- On head `876ca758cb09c087bf5e8d0ed9120c42864a3fe8`, zizmor found a mismatched version comment on the updated checkout SHA (the SHA was v7.0.1 but the comment still said v4.2.2). Corrected comment; zizmor passed on head `65690ba03d18067ce044e5b8b670f09d73d4c419`.
- Dependency Review preflight returned HTTP 403 Forbidden on a public-repository PR even though the workflow token has Contents: read. GitHub docs say Dependency Graph is not enabled by default; enabling it activates Dependency Review for public repos. The workflow is intentionally fail-closed until the owner enables Dependency Graph in repository Settings > Code security and analysis > Dependency graph.
- Latest head `2a9098c63da522b27ee5ac3f6dc945cfda494f61` has fresh checks queued/in progress after trigger-filter and preflight hardening; these results are still pending.
- Scorecard does not run on PR by design; it starts on main push/branch-protection-rule event or weekly schedule.
- Public-build workflow still uses checkout v4.2.2 (Node 20 deprecation warning); not changed in this PR because it is the privileged private-source synchronization/publish workflow and needs a separate focused review.

## Pending and constraints
- Do not merge PR #13 until fresh checks for the latest head complete.
- Dependency Graph cannot be enabled through the available GitHub connector permissions. Owner must enable it in repository Settings > Code security and analysis > Dependency graph for Dependency Review to become active.
- Branch protection/rulesets remain unverified; checks are not confirmed as merge-required.
- Native Secret Scanning/push protection settings are not inspected.
- SBOM and artifact provenance deferred until the privileged APK publication workflow can attach them without weakening its trust boundary.
- Private repository automation is handled separately in PR #116; its checks are still failing and require exact job-log diagnosis.
- Browser bugs remain untouched: PiP briefly black before frame returns; media notification elapsed and duration both report 00:06 for an approximately 50-minute video; YouTube preroll ad observed.
