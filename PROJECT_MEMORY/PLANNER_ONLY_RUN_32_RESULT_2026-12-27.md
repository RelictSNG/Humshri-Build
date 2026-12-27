# Planner-only inference result — 2026-12-27

## Authorization and scope
- User explicitly authorized exactly one Planner-only no-write inference.
- Request ID: `planner-only-2026-12-27-user-authorized-03`.
- Private source pin: `8e143dce073b3f6362e34af6631bbe0d014c63a8`.
- Application baseline: `30ac49c57c9575a587b18b5d167bfddacacdcece`.
- Workflow: `Humshri manual agent preflight (no lease, no Android build, no writes)`.
- Run #32: https://github.com/RelictSNG/Humshri-Build/actions/runs/52132212328

## Result
- Run completed with failure.
- Exact source and baseline checkouts passed.
- Planner-only request validation passed.
- Read-only queue dry-run passed and selected one eligible task.
- Cloudflare Workers AI Planner step failed.
- Public safe diagnostic: `model_tool_protocol_invalid`.
- This is a different failure class from the previously fixed Granite HTTP 400 / `http_400_cf_5006`; this run does not demonstrate a repeat of that HTTP schema error.
- Detailed private Planner stderr was intentionally withheld by the workflow. Do not infer the underlying malformed protocol field from the safe diagnostic alone.

## Safety boundary confirmed
- Workflow ended immediately after Planner.
- Developer and Reviewer did not run.
- No lease acquired.
- No private write token used.
- No source/repository files changed by the workflow.
- No Android build or tests ran.
- No candidate, attestation, Draft PR, or publication occurred.

## One-shot request consumed and disarmed
- The request file was reset to `enabled: false`.
- Disarm commit: `d8d77ddb15591e62e4fc58da8126cbdca399b8bf`.
- No retry or second inference is authorized by the prior approval.

## Follow-up
- Investigate `model_tool_protocol_invalid` from source-level evidence and safe logs without dispatching another inference.
- A new real Planner inference requires separate explicit user authorization.
