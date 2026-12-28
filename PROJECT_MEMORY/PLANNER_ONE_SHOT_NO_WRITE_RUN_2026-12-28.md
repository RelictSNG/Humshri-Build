# One-shot Planner-only no-write authorization — 2026-12-28

This request enables exactly one trusted path-scoped push run of `manual-agent-no-write-preflight.yml`.

- Request ID: `planner-only-2026-12-28-lease-recovery`
- Mode: `planner_only_no_write`
- Private source SHA: `bf8ffa0d1aca4321a48ad85602d32afa11ee94e6`
- Only enabled field: `enabled: true`

The request is bound to the exact private source SHA and the already-accepted offline fixture gate. The workflow uses read-only private checkout credentials and the explicit Planner-only dry-run lease-recovery flag. It stops immediately after Planner.

Hard boundary: no lease acquisition/write, Developer, Reviewer, candidate preparation, Android build/test, attestation, Draft PR, or publication. After the run completes, immediately reset this request to `enabled: false` in a follow-up PR.

The ordinary queue dry run remains strict and reported no task; the authorized Planner-only path is permitted to select only an expired, clean PLANNING lease under the existing selector invariants. This run will establish whether HUM-047 meets those conditions and whether the corrected source-listing prefix now recovers.
