# Public repository automation checkpoint — 2026-12-25 (phase 2)

## Scope and baseline
- Repository: `RelictSNG/Humshri-Build` (public).
- Base branch: `main`.
- Exact base SHA at start: `fa629320e74fe9916e48a5eef32a26c2c924b21f` (includes public source sync commit `fa62932` after the prior automation PR merge).
- Working branch: `automation/public-pr-security-ci`.
- Previous automation is already on main: Dependabot weekly Gradle/Actions and CodeQL Java/Kotlin security-extended with manual Gradle 9.3.1 compile. Previous PR #7 was merged as `77d57e6015858ea0fa20056a964f258d3dea73e1`.

## User authorization and constraints
- User explicitly instructed: "Делай" in response to the proposed public/private GitHub automation expansion.
- Preserve $0 budget; use GitHub-hosted free public-repository capabilities and open-source actions.
- Do not expose or use private-source credentials from untrusted pull_request workflows.
- Do not modify app source, package ID, version, signing, or physical-device behavior.

## Confirmed architecture facts
- The trusted public build workflow checks out private source with `HUMSHRI_SOURCE_READ_TOKEN`, synchronizes allowlisted files, and pushes the public snapshot. It triggers only on main push or manual dispatch; it must never be invoked for untrusted PR code.
- Public snapshot requires GeckoView AAR patching before Gradle can resolve the dependency. The public patcher and vendor support files are in the repository. PR validation must reproduce this preparation from the public Mozilla Maven artifact without checking out private source or using secrets.
- Build environment is JDK 17, Android SDK 37/build-tools 37.0.0, Gradle 9.3.1, GeckoView `163.0.20261218090400`.
- GitHub Secret Scanning is available for public repositories at no cost; a separate licensed Gitleaks Action is not added in this phase to avoid introducing a license-dependent commercial action that overlaps native public secret scanning.

## Intended changes in this phase
1. Add read-only Android PR validation: JS syntax/tests, patched GeckoView AAR preparation, Gradle unit tests and debug assemble. No artifact publication, signing key cache, secrets, or write permissions.
2. Add zizmor workflow audit for PRs and main pushes, pinned to verified immutable commit `53290badfa369cb0bf7ad16342cb62c2fa47ac7b` (v0.8.0). Use annotations, not SARIF upload, to keep PR checks compatible with forked PRs and avoid unnecessary permissions.
3. Add Dependency Review on PRs, pinned to verified immutable commit `a1d282b36b6f3519aa1f3fc636f609c47dddb294` (v5.0.0), failing on newly introduced moderate-or-higher vulnerabilities.
4. Add OpenSSF Scorecard on main push and weekly schedule only, pinned to verified immutable commit `fa7117db83c52d787ae5a89f350999701505d78e` (v2.5.0), following official public-repository publication model.
5. Keep all workflow permissions minimal. No changes to private repo, build/publish workflow, app source or release artifacts.

## Files planned
- `.github/workflows/pr-validation.yml`
- `.github/workflows/zizmor.yml`
- `.github/workflows/dependency-review.yml`
- `.github/workflows/scorecard.yml`
- This checkpoint.

## Validation plan
- Review all YAML and action pins.
- Open a PR and wait for actual GitHub Actions results.
- Investigate and fix failures caused by these workflows before merge; do not merge on a red check.
- Confirm workflows appear on main after merge.
- No APK physical test is required because application source and runtime behavior are not changed.

## Pending / not claimed
- Branch protection/rulesets are not verified; earlier API read returned 403 due connector permissions. Do not claim checks are enforced as merge requirements.
- GitHub native Secret Scanning / push protection settings have not been inspected or enabled; public-repo secret scanning is the preferred free baseline.
- SBOM and artifact provenance are deferred until the existing APK publication workflow can attach provenance without changing its trust boundary.
- Private repository automation is not changed in this phase.
- Existing browser bugs remain untouched: PiP briefly black before frame returns; media notification elapsed and duration both report 00:06 for an approximately 50-minute video; YouTube preroll ad observed.
