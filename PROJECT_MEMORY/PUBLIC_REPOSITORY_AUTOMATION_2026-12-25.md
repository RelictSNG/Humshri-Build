# Public repository automation checkpoint — 2026-12-25 (phase 2)

## Scope and baseline
- Repository: `RelictSNG/Humshri-Build` (public).
- Base branch: `main`, exact start SHA `fa629320e74fe9916e48a5eef32a26c2c924b21f`.
- Working branch: `automation/public-pr-security-ci`.
- PR #13: https://github.com/RelictSNG/Humshri-Build/pull/13
- Latest branch commit at this checkpoint: `c62fb06196086d1a091b5ad9e701fc15b394a75e`.
- Prior PR #7 merged as `77d57e6015858ea0fa20056a964f258d3dea73e1`; Dependabot and CodeQL were already active on main.

## User authorization and constraints
- User explicitly instructed "Делай" for the automation expansion.
- Preserve $0 budget; use free public-repository features and open-source Actions.
- Never expose/use private-source credentials in untrusted PR workflows.
- No application source, package ID, version, release signing configuration or runtime behavior changes.

## Confirmed architecture
- Trusted `public-build.yml` checks out private source with `HUMSHRI_SOURCE_READ_TOKEN`, synchronizes an allowlist and pushes the public snapshot. It triggers only on main push or manual dispatch, not PR.
- Public Gradle build requires patched GeckoView AAR from Mozilla Maven. Public patcher and vendor files are in the repo.
- Matching build environment: JDK 17, Android SDK 37/build-tools 37.0.0, Gradle 9.3.1, GeckoView `163.0.20261218090400`.
- GitHub Secret Scanning is the preferred free public-repo baseline; settings and push protection are not yet inspected/enabled.

## Dependency Review preflight hardening planned
- The public Dependency Review check currently skips on both HTTP 403 and 404. Official GitHub API documentation distinguishes 403 (private repo without Advanced Security or fork) from 404 (resource not found). Since this repository is public, only 404 should be treated as the expected disabled-graph case; 403 must fail loudly as an access/permission problem rather than silently bypassing the check.

## Additional build-trigger safeguard planned for this PR
- Merging workflow/documentation-only changes into `main` currently triggers the trusted `public-build.yml` because it listens to every push on `main`. That would rebuild and publish an unchanged APK for this automation-only PR.
- Before merge, restrict the push trigger to application/build inputs and the public-build workflow itself. Keep `workflow_dispatch` unchanged. The trusted workflow will still build immediately after its own private-source sync because that sync happens inside the same run; its GITHUB_TOKEN push does not start a second workflow run.
- This change is intended only to avoid unnecessary APK builds for docs/security-workflow-only changes; it must not omit any file that affects the Android build.

## Implemented on PR #13
1. `.github/workflows/pr-validation.yml`: PR-only read-only validation. Checks JS syntax/tests, downloads and patches public GeckoView AAR, runs Gradle unit tests and debug assemble, verifies patched AAR in APK. No secrets, private checkout, write permission, signing cache or artifact publication. Creates a fresh ephemeral debug key because the app's public test signing config requires one.
2. `.github/workflows/zizmor.yml`: workflow security audit on PR/main/schedule; pinned action commit `53290badfa369cb0bf7ad16342cb62c2fa47ac7b` (v0.8.0), scanner binary pinned to 1.31.1, annotations mode. Checkout action updated to v7.0.1.
3. `.github/workflows/dependency-review.yml`: pinned action commit `a1d282b36b6f3519aa1f3fc636f609c47dddb294` (v5.0.0), moderate-or-higher threshold. Preflight checks whether GitHub Dependency Graph is available; if disabled/API denied, warns and skips.
4. `.github/workflows/scorecard.yml`: default-branch push, branch-protection-rule event and weekly schedule only; pinned Scorecard v2.6.0 commit `23f22cd43608bae7a1f1fa2603d7314dee9538a5`, checkout v7, upload-artifact v7 and CodeQL upload action v4.39.3.
5. `.github/workflows/codeql.yml`: existing CodeQL Kotlin/Java manual build remains; checkout action updated to v7.0.1.
6. `.github/dependabot.yml`: seven-day cooldown for Gradle and Actions version updates; security updates are not delayed.

## Validation observations
- On PR head `606760929d3e9cccef0524bb98b3fe28e7a93905`, CodeQL succeeded, zizmor succeeded, and Android PR validation succeeded end-to-end: JS checks, JDK/SDK setup, GeckoView AAR download/patch, Gradle unit tests, `assembleDebug`, and APK verification. The temporary debug key fixed the earlier `:app:validateSigningDebug` failure. APK was not uploaded/published.
- Dependency Review job returned success but its preflight explicitly warned that GitHub Dependency Graph is unavailable; the actual dependency review action was skipped. It is not an active vulnerability gate until Dependency Graph is enabled in repository settings.
- Latest change updates CodeQL/zizmor checkout to v7.0.1; fresh checks for the new head are pending.
- Scorecard does not run on PR by design; it starts on main push/branch-protection-rule event or weekly schedule.
- Public-build workflow still uses checkout v4.2.2 (Node 20 deprecation warning); not changed in this PR because it is the privileged private-source synchronization/publish workflow and needs a separate focused review.

## Pending and constraints
- Do not merge PR #13 until fresh checks for the latest head complete.
- Dependency Graph cannot be enabled through the available GitHub connector permissions. Owner must enable it in Settings > Code security and analysis > Dependency graph for Dependency Review to become active.
- Branch protection/rulesets remain unverified; checks are not confirmed as merge-required.
- Native Secret Scanning/push protection settings are not inspected.
- SBOM and artifact provenance deferred until the privileged APK publication workflow can attach them without weakening its trust boundary.
- Private repository automation is handled separately in PR #116; its checks are still failing and need log-level diagnosis.
- Browser bugs remain untouched: PiP briefly black before frame returns; media notification elapsed and duration both report 00:06 for an approximately 50-minute video; YouTube preroll ad observed.
