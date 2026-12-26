# Pre-change checkpoint — dual-revision Humshri validator

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Branch: ci/validate-control-plane-plus-app-baseline-20261226
Base SHA: 31c31bd0e0ef356914223075d8e87eec2d9e04d1
Scope: CI validation tooling only. No Android app source, APK, release, signing or production workflow changes.

## Confirmed failure and reason
Public control-plane validation run #13 (run ID 51941733932) checked exact private PR #124 head 8c526d0d276cb271e5e2a40a1debef9f9aa84f66. Private source checkout, exact SHA, YAML/reusable workflow validation and actionlint passed. The Python test stage failed closed with zero discovered tests because PR #124 is based on the 0.002.0045 application branch, which does not contain the Python agent runtime/test tree. The validator correctly rejected zero tests; project-state validation was not run.

The full Python agent suite has separately passed 485/485 on PR #122 process-code SHA 4e7d130599c3bde0444dd3e0b1ec852dcc775756. That SHA does not contain the latest 0.002.0045 backlog/workflow metadata from PR #124.

## Planned change
Extend the trusted public validation workflow to validate two exact private revisions in one isolated run:
1. Process/control-plane source SHA: 4e7d130599c3bde0444dd3e0b1ec852dcc775756 (contains Python runtime, tests, project-state validator).
2. Application baseline SHA: 8c526d0d276cb271e5e2a40a1debef9f9aa84f66 (contains exact 0.002.0045 canonical backlog registry and GeckoView workflow PR changes).

The workflow must:
- Verify both exact SHAs after read-only checkout.
- Run the existing full Python test suite only from the process-code checkout.
- Validate the canonical task registry in the application-baseline checkout by importing the trusted parser from the process-code checkout, using the expected approved baseline ref.
- Parse and actionlint the application-baseline GeckoView workflow in addition to the process-code workflow contracts.
- Mount both checkouts read-only into a networkless, secret-free test container.
- Record both source SHAs and each validation stage in the metadata-only attestation.
- Preserve the zero-test fail-closed behavior.

## Acceptance criteria
1. The workflow never treats an absent Python test suite on the application branch as a code failure or success; it uses the process SHA for tests and app SHA for baseline metadata.
2. Both SHAs are validated as 40 lowercase hex and actual checked-out HEADs match.
3. Full Python suite has nonzero count and all tests pass.
4. Actual 0.002.0045 PATCH_BACKLOG registry parses with the process-code parser and expected base ref.
5. The GeckoView workflow on the application baseline passes YAML parsing and actionlint.
6. Artifact attestation records both exact SHAs, nonzero test count, registry status and workflow status.
7. No secrets enter the test container; network remains disabled.
8. No Android APK is built or promoted.

## Rollback
Revert this branch's workflow and request changes. Existing single-revision validator remains available on main until this PR is merged.

## Constraints
$0 budget; no paid services or additional runner. No app feature work. No activation of autonomous issue processing. Physical-device validation remains separate.
