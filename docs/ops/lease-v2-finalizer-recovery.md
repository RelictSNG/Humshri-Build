# Lease v2 finalizer recovery checkpoint

Date: 2026-12-30 — historical checkpoint; not current lease status or trigger instructions. See [current operations index](../OPERATIONS_INDEX.md) and the 2027-01-02 finalizer checkpoints.

## State

- HUM-047 (private issue #47) still has a schema-v2 lease in `PLANNING`, owned by Build workflow run `52782519325`, attempt 1.
- The lease expiry is `2026-12-30T16:24:09Z`. Expiry does not authorize queue takeover; only the trusted finalizer may transition the lease to `FAILED`.
- The trusted finalizer source is pinned at private commit `71ed066ad4a5213221c5184a16714dc39a6ad5b0`.
- The read-only observer run `52784292286` reported no scheduled finalizer run using the current trusted workflow definition.
- Private queue PR #327 adds schema-v2 queue compatibility. Its exact-commit offline test run passed 46 tests; the PR remains open.

## Recovery mechanism

Merged PR #504 added `.github/workflows/lease-v2-finalizer-push-dispatch.yml`. It dispatches the existing finalizer by fixed workflow ID `473834716` after pushes to Build `main`.

The dispatcher has only `actions:write` and `contents:read`. It does not read or write private lease state. The finalizer retains its independent exact workflow/run/index/task identity checks and CAS transition.

## Safety and verification

- Do not reset, overwrite, or steal the HUM-047 lease.
- Do not bypass the finalizer's workflow identity or CAS checks.
- Do not retry the production pipeline until the lease is authoritatively finalized and PR #327 is merged.
- A dispatcher commit alone is not proof of dispatch. Confirm the dispatcher workflow run, `FINALIZER_DISPATCH_ACCEPTED=1`, the finalizer workflow-dispatch run, and the resulting lease phase.
- No APK has been published and no POCO X4 GT physical-device validation has occurred.
- Cost constraint remains $0; no third-party browser automation is used.

## Next actions

1. Confirm push-triggered dispatcher execution and finalizer run.
2. Confirm HUM-047 reaches `FAILED` through the trusted finalizer.
3. Review and merge private PR #327.
4. Trigger and monitor one exact-source HUM-047 pipeline retry.
5. Keep physical-device validation as a required acceptance gate.
