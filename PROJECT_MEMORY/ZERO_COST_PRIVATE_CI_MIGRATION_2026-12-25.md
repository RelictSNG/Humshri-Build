# Zero-cost private CI migration checkpoint — 2026-12-25

## Objective
Restore automated Android/security validation for the private Humshri source repository without paying for GitHub-hosted runners, increasing spending limits, adding payment methods, or making private source public.

## Confirmed baseline
- Private source repository: `RelictSNG/Humshri-GPT` (private), base branch `geckoview-spike`.
- Private security PR #116: `automation/security-workflows`, head `ad2888dc5b0c2271810d657f6732d2a5a92bfdff`.
- GitHub Actions jobs in the private repository are blocked before runner startup with the account-level message: "The job was not started because recent account payments have failed or your spending limit needs to be increased."
- This is an account/billing gate, not evidence of a Gradle, Kotlin, Gitleaks or zizmor failure.
- Public repository: `RelictSNG/Humshri-Build`, public main at `d59f498d45d9cd76e07ca11d2d5b30ddbdff04de`.
- The public repository already has a trusted workflow that checks out the private source using the existing `HUMSHRI_SOURCE_READ_TOKEN`, synchronizes an allowlist and successfully builds on public GitHub-hosted runners.
- Public Android PR validation already contains the matching JDK 17 / Android SDK 37 / Gradle 9.3.1 / GeckoView 163 AAR patching procedure.
- User's hard constraint: total spend must remain exactly $0. Do not add a payment method, raise spending limits, enable paid products, or use paid runners.

## Planned changes in this branch
1. Add `.github/workflows/private-source-validation.yml` to the PUBLIC repository.
   - Trigger only by `workflow_dispatch` from the trusted public default branch.
   - Accept a private source branch ref (default: `automation/security-workflows`).
   - Checkout private source with the existing read-only `HUMSHRI_SOURCE_READ_TOKEN` and `persist-credentials: false`.
   - Keep permissions read-only; do not grant public workflow write access to either repository.
   - Run Gitleaks CLI, zizmor, JS checks, Gradle unit tests and debug APK assembly on the public repository's free runner.
   - Use the existing public GeckoView AAR patching helper and matching toolchain.
   - Do not upload APKs, source archives, test reports, raw logs, SARIF, or other private-source-derived artifacts from this validation workflow. Public Actions logs must contain only bounded/sanitized summaries, not source snippets or secret values.
   - Never expose the checkout token to Gradle, Gitleaks, zizmor, or other source-controlled build scripts. Checkout must not persist credentials.
   - Do not add `pull_request` or `pull_request_target` triggers to this privileged workflow. Untrusted PRs must never receive the private-source token.
2. Keep the existing private workflows and PR #116 unchanged for now. They remain blocked by the account-level Actions gate; the public workflow is an alternate validation lane, not proof that private PR checks have passed.
3. No app source, application ID, version, signing configuration, runtime behavior, release workflow, or public source synchronization policy is changed.

## Validation plan
- Review workflow security and YAML structure before opening the PR.
- Open a PR to public `main`; run public-repo checks.
- After merge, manually dispatch the new workflow against `automation/security-workflows`.
- A successful run validates the selected private source ref on a free public runner. It does NOT turn the red private-repository checks green and does NOT prove physical-device behavior.
- If the source ref contains a genuine secret or scanner finding, fail without printing secret values or private source excerpts.
- Do not merge this PR unless its own public-repository checks pass.

## Current status
- Checkpoint created before workflow implementation.
- Added `.github/workflows/private-source-validation.yml` on branch `automation/zero-cost-private-ci`.
- Workflow is restricted to trusted pushes to public `main` affecting its own file, plus manual dispatch on public `main`; it checks out the selected private branch using the already-existing `HUMSHRI_SOURCE_READ_TOKEN`, with `persist-credentials: false` and read-only public-repository permissions.
- It runs Gitleaks v8.30.1 (pinned SHA-256), zizmor v1.31.1, the private GeckoView JavaScript checks, and Gradle 9.3.1 unit tests plus debug APK assembly using the public GeckoView AAR patch helper.
- It deliberately uploads no APK, source archive, test reports, SARIF, or raw logs. Gradle diagnostics are reduced to a small allowlisted summary before appearing in public logs.
- Corrected the Gitleaks working directory to scan `private-source` rather than the public coordinator checkout.
- Implementation is present on the feature branch; workflow execution and PR checks are pending. The workflow has not yet been run against the private PR branch.
- Private PR #116: still open and unmerged; private Actions blocked by account billing gate.
- No payment, spending-limit, or subscription changes made.
- No browser runtime changes made; no APK claimed as fixed or physically tested.
