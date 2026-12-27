# Public Planner diagnostic classifier checkpoint — 2026-12-27

## Trigger
Manual no-write Planner preflight run 52055194310 failed at the Planner step. Exact source and baseline pin checks, ephemeral workspace setup, read-only checkout verification, and queue dry-run passed. The workflow stopped immediately after Planner; no Developer, lease, write token, source changes, Android build, Reviewer, attestation, Draft PR, or publication occurred.

## Confirmed finding
The private coordinator now emits safe diagnostic codes on `CoordinatorError` (for example: `model_plan_invalid`, `model_tool_protocol_invalid`, `canonical_task_changed`). The private runner's `safe_error_message` formats these as:
`issue planning stopped (CoordinatorError; <safe_code>)`.

The public workflow classifier currently extracts diagnostic codes only from:
`issue planning stopped (InferenceError; <code>)`.
It then maps any bare `CoordinatorError` to `planner_coordinator_blocked`, discarding the newly added safe category. This is a confirmed public classifier mismatch, not evidence of the underlying Planner root cause.

## Planned change
Expand only the public stderr classifier to accept the existing allowlisted safe code set for both `InferenceError` and `CoordinatorError`. Keep the generic fallback for unknown exception types/codes. Do not expose private stderr, issue/model text, prompts, response bodies, credentials, or raw exception messages.

## Constraints
- `HUMSHRI_AGENT_PIPELINE_ENABLED` remains false.
- Planner-only no-write preflight only; no Developer/Reviewer/lease/write/publication.
- No Android source changes or builds.
- $0 cost; no paid fallback.
- Preserve exact source and application baseline pin checks.
- Validate the public workflow diff and its YAML/actionlint/contract checks before merge.
- A subsequent manual Planner-only run is required to reveal the safe diagnostic category; it may still fail for an independent Planner reason.

## Status
Checkpoint written before the classifier patch.