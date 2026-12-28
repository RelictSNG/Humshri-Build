# Queue dry-run exact schema correction — 2026-12-28

Run #52194335674 failed closed during request validation. The required JSON schema is an exact seven-key set; the request had an extra `reason` key. The request ID now matches the required pattern, and all source/validation pins are correct, but the extra field caused the exact-schema check to reject the request before any private checkout or queue operation.

Change: remove the unsupported `reason` key. Keep exactly the seven required fields:
`request_id`, `source_ref`, `source_sha`, `application_baseline_sha`, `validation_run_id`, `validation_workflow_sha`, `validation_artifact_name`.

Attestation remains bound to successful full private validation run #52194013252, workflow SHA `865200464eb623cd8c9bbeb749c14276c025427a`, artifact `Humshri-Control-Plane-Validation-173`. Queue remains read-only; no Planner inference or lease.
