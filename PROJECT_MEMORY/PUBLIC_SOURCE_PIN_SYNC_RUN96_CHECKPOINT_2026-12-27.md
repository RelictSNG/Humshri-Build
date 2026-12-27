# Public source pin synchronization checkpoint — 2026-12-27

## Scope and baseline
- Private source repository: `RelictSNG/Humshri-GPT`.
- Exact private `main` source SHA synchronized: `45cf8fbafb46165d49c764acc745278c29fde438`.
- Approved Android baseline unchanged: `ci/humshri-0045-baseline` @ `30ac49c57c9575a587b18b5d167bfddacacdcece` (0.002.0045 / versionCode 48).
- Public execution repository: `RelictSNG/Humshri-Build`.
- Public `main` before this checkpoint: `be9bf2d6aac559c1dec61a30bb6297f7d8db1dc3`.

## Changes merged
### PR #140 — source pin synchronization
- Merged as `2bf0204a0ad0150d7462e5db86c1135db72458b2`.
- Synchronized source SHA in:
  - `tools/ci/public-agent-pipeline-request.json`
  - `tools/ci/control-plane-validation-request.json`
  - `tools/ci/planner-only-preflight-request.json`
  - `tools/ci/public-queue-dry-run-request.json`
  - `.github/workflows/manual-agent-no-write-preflight.yml` inline reviewed pin.
- Added a contract test requiring those pins to match the canonical pipeline source SHA.
- Added an explicit assertion that the Planner-only request remains disabled.
- PR checks passed: workflow security audit, GeckoView content-script and CI helper validation, dependency review, and Gradle dependency submission. Android SDK/Gradle/APK steps were skipped.

### Exact-source validation
- Run #96: https://github.com/RelictSNG/Humshri-Build/actions/runs/52128280261
- Run ID: `52128280261`; job ID: `161188846769`.
- Exact private source: `45cf8fbafb46165d49c764acc745278c29fde438`.
- Exact application baseline: `30ac49c57c9575a587b18b5d167bfddacacdcece`.
- Result: success; 551 tests passed; project-state validator passed; task registry validation passed; private and baseline workflow YAML checks and actionlint passed.
- Validation was network-disabled and secret-free. Metadata artifact: `Humshri-Control-Plane-Validation-96` (artifact ID `17982594447`).

### PR #141 — public synchronization reference and fresh queue attestation
- Merged as `be9bf2d6aac559c1dec61a30bb6297f7d8db1dc3`.
- Updated README synchronization target from the stale `78499618…` SHA to `45cf8fba…`, recorded validation run #96, and rebound the queue dry-run request to the exact run/artifact.
- Queue request now pins source `45cf8fb…`, baseline `30ac49c…`, validation run `52128280261`, validation workflow commit `2bf0204a…`, artifact `Humshri-Control-Plane-Validation-96`.

## Post-merge evidence
- Initial queue dry-run run `52128280401` failed closed at exact-source attestation verification because the request still referenced an older validation artifact. It did not check out private source or run queue selection.
- Repository Guardian run #253 (`52128280328`) detected README pin drift after PR #140; PR #141 corrected it.
- After PR #141:
  - Repository Guardian run `52128632688`: success.
  - Workflow security / zizmor run `52128632627`: success.
  - OpenSSF Scorecard run `52128632585`: success.
  - Gradle dependency submission run `52128631291`: success.
  - Queue dry-run run `52128632586`: success; exact validation artifact and source/baseline attestation verified; private read-only queue completed.
- The queue dry-run reported that one registry-approved ready task exists. The task identity and private task content were not exposed.
- No lease, model inference, Developer, candidate, review, attestation, publication, or repository write was performed by the queue dry-run.

## Safety and remaining boundary
- `planner-only-preflight-request.json` remains `enabled: false`.
- No fresh Planner inference was authorized or performed. The next live operation is a single Planner-only no-write inference and requires separate explicit user authorization.
- Full agent-pipeline activation variables, secrets, credentials, billing configuration, broker allowlist and write permissions were not changed.
- No Android source changes, Android build, APK, or physical-device test occurred.
- The Guardian's historical `PROJECT_STATE_SNAPSHOT_EXPIRED` warning is not represented as fixed; the snapshot remains point-in-time and must be refreshed from a complete inventory before relying on it.
