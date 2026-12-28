# Queue attestation and reusable one-shot Planner authorization policy — 2026-12-28

Private source SHA `781d4dcfda622d9ec8b7d877c3565ea730d0505f` passed full private control-plane validation:
- run #52196953845
- workflow SHA `c775af333d5630ad758d300958b940d404cdeae9`
- artifact `Humshri-Control-Plane-Validation-175`, artifact ID `18011645029`
- 587 Python tests passed; project state validator passed.

This branch:
1. Refreshes public queue dry-run attestation to that exact run/artifact.
2. Generalizes the public contract test so `enabled: true` is permitted only on a dedicated branch beginning `run/planner-only-no-write-`, with request ID matching `planner-only-YYYY-MM-DD-...` and mode `planner_only_no_write`. All other branches must keep the request disabled.

This supports future one-shot runs without changing the test every time. The request remains disabled on main at rest; after each run it is reset to disabled by a follow-up PR. Workflow remains path-scoped, read-only, and terminates after Planner.
