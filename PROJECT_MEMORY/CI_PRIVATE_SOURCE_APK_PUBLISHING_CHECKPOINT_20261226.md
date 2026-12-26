# CI checkpoint — private-source APK publication (2026-12-26)

## Goal
Use the existing public `RelictSNG/Humshri-Build` repository and its free public GitHub-hosted runner to build private `RelictSNG/Humshri-GPT` source, while keeping source code, source archives, test reports, and raw private logs out of the public repository and artifacts.

## Confirmed baseline
- Existing workflow: `.github/workflows/private-source-validation.yml`.
- Successful public-runner validation: run [#13](https://github.com/RelictSNG/Humshri-Build/actions/runs/51864447002).
- Validated private commit: `3662cfb5fb4cb520cc0077f143e4d26078fe4831`.
- Result: JavaScript checks passed; Gitleaks reported no findings; Gradle unit tests passed (70/70); `assembleDebug` passed; APK archive integrity passed.
- Existing workflow used a read-only private-source token for checkout and verified that credentials were not persisted in the private checkout's Git config.
- The previous workflow deliberately did not upload the APK.

## Change on this branch
- Branch: `ci/publish-private-build-apk-20261226`.
- Base: `main` at `f284b4b27a8e6d503395827ffbb4d6a99383660d`.
- Workflow change: after all validation gates pass, copy only `app-debug.apk` to runner temp as `Humshri.apk`, calculate SHA-256, and upload those two files as a 7-day Actions artifact.
- Upload action pinned to `actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02` (v4.6.2).
- Credential-verification outcome is now included in the final gate; APK publication cannot occur if that check fails.
- No source code, source archive, test report, raw private log, or signing key is uploaded.

## Security and distribution boundary
- The APK artifact is publicly downloadable because it belongs to a public repository. APKs are reverse-engineerable; this does not keep application behavior secret.
- The workflow uses an ephemeral debug signing key. Different runs will have different signing certificates; installing a new build over an existing installation may require uninstalling the old build. A stable private signing key is not configured by this change.
- No persistent release-signing credentials are added or exposed.

## Validation status
- Previous baseline workflow run is proven successful.
- This proposed workflow modification has not yet run on GitHub Actions. A Draft PR is used so the trusted workflow remains unchanged on `main` until review/merge.
- No build, APK upload, device installation, or physical-device test is claimed for this modification.

## Constraints
- $0 spend; no payment method; no paid services.
- Keep `Humshri-GPT` private.
- Do not merge the Draft PR without explicit approval.
