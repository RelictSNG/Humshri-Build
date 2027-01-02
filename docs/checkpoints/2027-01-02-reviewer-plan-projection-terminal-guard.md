# Reviewer input projection and terminal lease guard — 2027-01-02

## Live reproduction
- Production run [53242861478](https://github.com/RelictSNG/Humshri-Build/actions/runs/53242861478) acquired a lease, completed Planner, Developer, candidate packaging and Android unit tests, then failed before Reviewer inference with `reviewer_contract_input_plan_limit`.
- The failure was not a model rejection: the upstream full plan contract permits 24 KiB, while Reviewer's 8 KiB check incorrectly included duplicate immutable task manifest and source metadata.
- Automatic finalizer run [53243343907](https://github.com/RelictSNG/Humshri-Build/actions/runs/53243343907) independently verified terminal failure and finalized one lease, zero blocked. No candidate publication or physical-device fix was established.

## Corrective changes
- Verify exact original canonical plan identity and secret checks, bound the full plan at 24 KiB, then project explicit semantic fields to a maximum of 8 KiB for the Reviewer model. Preserve original criteria, scope, write paths, gates, non-goals and baseline identity; continue exact evidence hydration and independent fail-closed review.
- Regressions cover a valid full plan above 8 KiB, over-limit full and projected plans, secrets in omitted metadata, and existing independent-review evidence contracts.
- Found separate autonomy defect: valid Planner BLOCKED or Reviewer REJECT could exit successfully after leasing and strand the lease. The trusted workflow now requires publication for any acquired lease, with failure-driven finalization otherwise. Validated rejection feedback is bounded, secret-scanned and posted only to the authorized private diagnostics issue, not public logs.
- Private source SHA `5196c0f1d949763a37a4a17affbff5eae2c8e47e`; approved application baseline remains `bf03a321b0466143ddb28ce7c881a35a45e1372c`.
- Reviewed production workflow blob `78d0872721dc1d304be4307b95c56bc96702fbe9` added to the existing finalizer allowlist; older verified blobs retained.

## Evidence
- Local focused private tests: 172 passed. Public contract tests: 80 passed; full public suite: 147 passed; public CI suite: 219 tests, two existing skips. Actionlint 1.7.12 passed for all three changed workflow files; the unrelated existing scorecard cache-mode key is unsupported by this local actionlint. Offline zizmor 1.31.1 passed for the workflow directory under the existing configuration.
- Exact [validation run 53243696050](https://github.com/RelictSNG/Humshri-Build/actions/runs/53243696050), public workflow SHA `ab7f7ffd92fdfd35e10b32b6f4ab1239e5cbb952`: attestation `Humshri-Control-Plane-Validation-575` confirms 999 tests, no failures, network disabled, no secrets mounted; workflow, baseline and task-registry validation passed.
- Next evidence required: real zero-cost public production run with Reviewer inference, Attestor and private draft PR publication. No bypass of independent review, task scope or physical Android acceptance.
