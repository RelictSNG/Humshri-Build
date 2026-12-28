# Planner queue eligibility and retry gate — 2026-12-28

## Confirmed result

- Post-sync read-only queue dry-run #18 / run `52221198142` completed successfully and reported `ready=false`.
- The canonical registry contains one ready/P0 task, but a ready registry row is only the first eligibility gate. The selector also requires an exact matching open issue with explicit autonomous opt-in and labels, plus an available lease.
- The matching issue and opt-in envelope were inspected read-only and match the canonical task title, labels, and `Autonomous implementation` section.
- The existing issue lease is in an expired `PLANNING` phase for the unchanged task fingerprint. The normal public queue dry-run calls the selector with `planner_only_dry_run=false`; by design, it does not recover an expired planning lease. The only path allowed to inspect/recover an expired clean planning lease is the explicitly authorized Planner-only no-write preflight.
- This explains `ready=false`; it is not a queue schema, source-pin, validation-attestation, checkout, or credential failure.

## Safety decision

- Do not clear, overwrite, or mutate the lease.
- Do not edit the issue timestamp/body or change the baseline merely to force requeue.
- Do not run Planner inference. The Planner-only request remains `enabled=false`, and the prior authorization does not authorize a new inference after the latest checkpoint.
- Retry policy remains unchanged: a changed issue definition, changed approved baseline, or explicit manual same-run attempt increment is required to requeue an unchanged task fingerprint. Any manual retry requires explicit user authorization.
- No lease, model, Developer/Reviewer, candidate, attestation, publication, Android build, APK, or device action occurred during this investigation.

## Next

The infrastructure acceptance work is complete for the current source pins: exact validation #204, Guardian, zizmor, Scorecard, and read-only queue dry-run #18 all passed. The remaining blocker is an explicit owner decision on whether/how to retry the existing task lease, plus the scheduled Guardian audit. Keep all live inference and write-capable stages disabled until that decision and the $0 provider/quota gate are confirmed.
