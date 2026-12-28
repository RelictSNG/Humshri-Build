# Public sync for list_paths file-budget correction — 2026-12-28

Private PR #202 merged the executor correction to private main:
- source SHA: `781d4dcfda622d9ec8b7d877c3565ea730d0505f`
- `list_paths` no longer consumes the file-content budget; it remains capped at 50 paths and 512 KiB serialized result bytes.
- `get_file` continues to consume the 20-file budget.
- regression test covers three listed paths with a one-file content budget.

Public branch advances all five canonical private-source pins to this exact SHA. The Planner-only request remains disabled. The manual preflight still sets `HUMSHRI_PLANNER_ONLY_DRY_RUN=true` only after the one-run intent gate.

After merge, the full private control-plane suite must run on this SHA. Queue dry-run attestation must then be refreshed to the new successful run/artifact.
No Planner inference, lease write, Developer/Reviewer, private writes, Android build, or device test in this pin-sync PR.
