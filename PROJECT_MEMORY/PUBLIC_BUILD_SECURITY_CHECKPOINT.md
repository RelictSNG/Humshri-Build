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
- Pending: workflow hardening, exporter hardening, CI run and verification.
- User feedback: authorized necessary changes after public build audit.
- Cost constraint: $0; no paid services or runners.
- Physical POCO testing is not part of this infrastructure-only patch.
