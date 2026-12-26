# Post-change checkpoint — dual-revision Humshri validator

Date: 2026-12-26
Merged PR: #36
Merge commit: b8afde30260b92af4b731a90f54c72af32522260
Feature branch: ci/validate-control-plane-plus-app-baseline-20261226
Feature head: 541bf79ded2064b9bd96f556f86ceafe9caec41d
Pre-change checkpoint commit: 06355bfa6a06ecb727ad28cde78f73f970abce75

## Change
The trusted public control-plane validator now checks two exact private source revisions in one isolated run:
- Process/control-plane source: 4e7d130599c3bde0444dd3e0b1ec852dcc775756
- Application baseline / PR #124: 8c526d0d276cb271e5e2a40a1debef9f9aa84f66

The two checkouts are independently SHA-verified, read-only and have credentials removed. The test container mounts both read-only, has networking disabled and receives no secrets. The process parser validates the real application-baseline PATCH_BACKLOG registry. Ruby YAML parsing and actionlint validate the application-baseline GeckoView workflow.

## Exact validation result
Public workflow run #14:
- Run ID: 51950864353
- Public workflow commit: b8afde30260b92af4b731a90f54c72af32522260
- Attestation artifact ID: 17913625217
- Artifact name: Humshri-Control-Plane-Validation-14
- Artifact result: success, exit code 0
- Process source SHA verified: yes
- Application baseline SHA verified: yes
- Process workflow/reusable contract validation: passed
- Application baseline GeckoView workflow YAML validation: passed
- actionlint 1.7.12: passed
- Actual baseline task registry parser validation: passed
- Python test suite: 485/485 passed
- Project-state validator: passed
- Network: disabled
- Secrets mounted: false
- Final validation stage: complete

This closes the earlier run #13 zero-test mismatch, which occurred because the app-only baseline was incorrectly used as the Python test source. The zero-test fail-closed check remains in place.

## Remaining gates
- PR #122 private PR-triggered workflow still reports failure in two jobs with no step records and GitHub BlobNotFound for logs. The independent dual-revision validator passed; private Actions runner failure remains unresolved.
- PR #124 workflow branch-trigger change has YAML/actionlint and registry validation, but post-merge event behavior is not yet observed.
- No live Issue-to-Draft-PR end-to-end execution has been demonstrated.
- HUMSHRI_ZERO_COST_CONFIRMED remains false/unverified; autonomous issue processing stays disabled.
- No Android APK was built, promoted or physically tested by this validator change.
- 0.002.0045 remains the agreed development anchor and remains physically rejected for PiP/media behavior.

## Next decision gate
Do not enable autonomous execution until the owner confirms the account-level zero-cost budget and the full private workflow trigger path has a reliable observable run. Do not represent the private PR failures as passing merely because the public validator passed.
