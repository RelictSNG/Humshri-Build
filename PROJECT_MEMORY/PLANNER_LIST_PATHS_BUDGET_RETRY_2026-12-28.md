# One-shot Planner retry after list_paths budget correction — 2026-12-28

Authorize one Planner-only no-write run on private source SHA `781d4dcfda622d9ec8b7d877c3565ea730d0505f`.

- Request ID: `planner-only-2026-12-28-list-paths-budget-retry`
- Mode: `planner_only_no_write`
- Enabled: true for this one merged push only.

The latest private control-plane validation passed 587 tests. The executor now counts only get_file as file-content consumption; bounded list_paths results use the existing 50-entry and 512 KiB limits. The path-scoped manual preflight sets `HUMSHRI_PLANNER_ONLY_DRY_RUN=true` after intent validation, so the queue selector can reuse only an expired, clean PLANNING record.

No lease acquisition/write, Developer, Reviewer, candidate, Android build, attestation, or publication. Reset the request to disabled immediately after the workflow completes.
