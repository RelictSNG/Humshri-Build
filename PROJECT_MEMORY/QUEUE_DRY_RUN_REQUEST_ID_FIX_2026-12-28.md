# Queue dry-run request identity correction — 2026-12-28

Run #52194196826 failed closed at request-schema validation before downloading artifacts or reading the private repository. The queue workflow requires request_id matching `public-queue-dry-run-YYYYMMDD-N`; the previous request ID used an internal descriptive slug and did not satisfy the existing schema.

Change: set request_id to `public-queue-dry-run-20261228-2`. All source and validation pins remain unchanged:
- private source SHA: `acb023469bb90a7e4a1f375e30c07a4fcc57a5b8`
- successful control-plane run: `52194013252`
- validation workflow SHA: `865200464eb623cd8c9bbeb749c14276c025427a`
- artifact: `Humshri-Control-Plane-Validation-173`

This is a schema-only correction. Queue remains read-only; no Planner inference or lease.
