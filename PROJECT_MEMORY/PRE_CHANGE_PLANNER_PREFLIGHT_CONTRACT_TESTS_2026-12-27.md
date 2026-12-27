# Pre-change checkpoint — Planner preflight guard contract and lint coverage

Date: 2026-12-27

## Reason
PR #133 hardened the manual Planner-only preflight by requiring an explicit enabled request and removing the push trigger. The workflow's PR CI validated YAML and generic CI helpers, but did not assert these specific security invariants and did not run actionlint against the manual preflight workflow.

## Changes
- Add a focused contract test in `tools/ci/test_public_agent_pipeline.py` asserting:
  - manual-dispatch only; no push trigger;
  - request source SHA matches the pinned source;
  - disabled request emits `run_planner=false`;
  - private workspace/setup/checkout/verification steps require validated `run_planner=true`;
  - queue selection is gated and the live agent remains disabled.
- Add `.github/workflows/manual-agent-no-write-preflight.yml` to the PR workflow's pinned actionlint invocation.
- Fix six existing ShellCheck `SC2155` warnings exposed by the expanded actionlint coverage by separating command substitutions from `export` declarations.

## Scope and safety
- Only the manual preflight's shell variable assignment style, PR lint target list, one contract test, and this checkpoint are changed.
- No request file, source pin, activation variable, secret, or live pipeline configuration is changed.
- No workflow dispatch, model inference, private checkout, queue selection, lease, or agent repository write was executed.
- No Android source/build/APK/PiP/media/UI work.
- No paid service or billing changes.

## Validation
- Initial exact-head CI exposed six `SC2155` warnings in the manual preflight's Planner step. This was the reason for the shell-only correction.
- Pending final PR validation, actionlint, zizmor and Dependency Review on the final branch head.
