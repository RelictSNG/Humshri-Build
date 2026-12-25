# Public repository automation checkpoint — 2026-12-25 (phase 2)

## Scope and baseline
- Repository: `RelictSNG/Humshri-Build` (public).
- Base branch: `main`, exact start SHA: `fa629320e74fe9916e48a5eef32a26c2c924b21f`.
- Working branch: `automation/public-pr-security-ci`.
- PR: #13 — https://github.com/RelictSNG/Humshri-Build/pull/13
- Latest branch commit: `64c49d282f06623f3683a6b8d0916c436a0ec7bd`.
- Prior PR #7 merged as `77d57e6015858ea0fa20056a964f258d3dea73e1`; Dependabot and CodeQL are active on main.

## User authorization and constraints
- User explicitly instructed "Делай" for the automation expansion.
- Preserve $0 budget; use free public-repository features and open-source Actions.
- Never expose/use private-source credentials in untrusted PR workflows.
- No application source, package ID, version, signing configuration or runtime behavior changes.

## Confirmed architecture
- Trusted `public-build.yml` checks out private source with `HUMSHRI_SOURCE_READ_TOKEN`, syncs an allowlist and pushes the public snapshot. It triggers only on main push or manual dispatch, not PR.
- Public Gradle build requires a patched GeckoView AAR from Mozilla Maven. Public patcher and vendor files are in the repo.
- Matching build environment: JDK 17, Android SDK 37/build-tools 37.0.0, Gradle 9.3.1, GeckoView `163.0.20261218090400`.
- Native GitHub Secret Scanning is the preferred free public-repo baseline; settings and push protection are not yet inspected/enabled.

## Implemented on PR #13
1. `.github/workflows/pr-validation.yml`: PR-only read-only validation. Checks JS syntax/tests, downloads and patches public GeckoView AAR, runs Gradle unit tests and debug assemble, verifies patched AAR in APK. No secrets, private checkout, write permission, signing cache or artifact publication. Creates an ephemeral debug keystore because the app's `publicTest` signing config requires `~/.android/debug.keystore`. Checkout v7 and Gradle setup v6 are pinned to full SHAs.
2. `.github/workflows/zizmor.yml`: workflow security audit on PR/main/schedule, pinned action commit `53290badfa369cb0bf7ad16342cb62c2fa47ac7b` (v0.8.0), scanner binary pinned to 1.31.1, annotations mode.
3. `.github/workflows/dependency-review.yml`: pinned action commit `a1d282b36b6f3519aa1f3fc636f609c47dddb294` (v5.0.0), moderate-or-higher threshold. Preflight checks whether GitHub Dependency Graph is available; if disabled or API access is denied, it warns and skips instead of failing all PRs.
4. `.github/workflows/scorecard.yml`: default-branch push, branch-protection-rule event and weekly schedule only; pinned Scorecard v2.6.0 commit `23f22cd43608bae7a1f1fa2603d7314dee9538a5`, checkout v7, upload-artifact v7 and CodeQL upload action v4.39.3.
5. `.github/dependabot.yml`: seven-day cooldown for Gradle and Actions version updates; security updates are not delayed.

## Validation observations
- On PR head `bcf647c5813a4d291e9d00c5f9206773dd002cea`, CodeQL succeeded, zizmor succeeded, and Dependency Review workflow succeeded. Android PR build failed only at `:app:validateSigningDebug`: `~/.android/debug.keystore` was missing. JS validation, JDK/SDK setup, GeckoView download/patch and Gradle task execution had succeeded up to signing validation.
- Corrective change committed as `64c49d282f06623f3683a6b8d0916c436a0ec7bd`: create a fresh ephemeral debug key in PR validation; update checkout/Gradle setup actions to current pinned SHAs. Fresh PR checks for this head are pending.
- Earlier Dependency Review run failed because Dependency Graph was unavailable; workflow now handles HTTP 403/404 with an explicit warning/skip. Latest successful check must be inspected to confirm whether it actually reviewed dependencies or skipped.
- Scorecard does not run on PR by design; it starts on main push/branch-protection-rule event or weekly schedule.
- No APK from PR validation is uploaded or published.

## Pending and constraints
- Do not merge PR #13 until fresh checks for the latest head complete and Android build succeeds.
- Dependency Graph cannot be enabled through the available GitHub connector permissions. If preflight reports unavailable, owner must enable it in Settings > Code security and analysis > Dependency graph.
- Branch protection/rulesets remain unverified; checks are not confirmed as merge-required.
- SBOM and artifact provenance deferred until the privileged APK publication workflow can attach them without weakening its trust boundary.
- Private repository automation is handled separately in PR #116.
- Browser bugs remain untouched: PiP briefly black before frame returns; media notification elapsed and duration both report 00:06 for an approximately 50-minute video; YouTube preroll ad observed.
