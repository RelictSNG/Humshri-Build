# Planner push lease recovery validation attestation — 2026-12-28

Private main source SHA: `bf8ffa0d1aca4321a48ad85602d32afa11ee94e6`.

Public control-plane validation run #52195898499 completed successfully:
- exact private source and application baseline checkouts verified;
- private workflow/reusable contracts passed;
- full Python agent/project-state suite: 586 tests, all passed;
- checkout credential cleanup passed;
- metadata-only validation artifact uploaded.

Attestation:
- run ID: `52195898499`
- workflow commit SHA: `fb7011bcfd77b1bcc0458899c2918caeabb949c5`
- artifact: `Humshri-Control-Plane-Validation-174`
- artifact ID: `18010506069`

Update the read-only queue dry-run request to this exact successful attestation. Ordinary public queue dry run does not set `HUMSHRI_PLANNER_ONLY_DRY_RUN`; the special expired-clean-PLANNING recovery flag is only passed by the separately authorized Planner-only workflow.
