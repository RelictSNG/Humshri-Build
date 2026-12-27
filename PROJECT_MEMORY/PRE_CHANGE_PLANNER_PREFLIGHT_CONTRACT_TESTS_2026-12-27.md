# Pre-change checkpoint — Planner preflight guard contract tests

Date: 2026-12-27

## Reason
PR #133 hardened the manual Planner-only preflight by requiring an explicit enabled request and removing the push trigger. The workflow's PR CI validated YAML and generic CI helpers, but the existing contract-test suite did not assert these specific security invariants.

## Change
Add a focused contract test in `tools/ci/test_public_agent_pipeline.py` asserting:
- the manual preflight remains manually dispatched and has no push trigger;
- request source SHA is checked against the pinned source;
- the disabled branch is present and emits `run_planner=false`;
- private workspace/setup/checkout/verification steps are gated on validated `run_planner=true`;
- queue selection is gated and the live agent pipeline must remain disabled.

- Add `.github/workflows/manual-agent-no-write-preflight.yml` to the PR workflow's pinned actionlint invocation; previously it was YAML-parsed but omitted from actionlint semantic validation.\n- Fix six `SC2155` warnings exposed by the newly enabled actionlint/shellcheck coverage by separating command substitutions from `export` declarations.\n\n## Scope and safety
- Test-only change; no workflow, runtime, request, activation variable, secret, or source pin changes.
- No workflow dispatch, model inference, private checkout, queue selection, lease, or repository write from an agent.
- No Android source/build/APK/PiP/media/UI work.
- No paid service or billing changes.

## Validation
Pending PR validation and security checks on the exact branch head.
