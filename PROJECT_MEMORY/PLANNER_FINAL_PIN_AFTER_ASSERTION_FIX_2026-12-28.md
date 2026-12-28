# Final Planner source pin sync after test assertion correction — 2026-12-28

Private PR #200 merged the test-only correction:
- private main SHA: `acb023469bb90a7e4a1f375e30c07a4fcc57a5b8`
- restores the independent readable-root prompt assertion while keeping all list_paths test doubles in canonical trailing-slash form.
- production listing-prefix fix remains unchanged.

Advance all five public canonical private source pins to this exact SHA:
- live public-agent pipeline request
- disabled Planner-only preflight request
- public queue dry-run request
- manual no-write preflight workflow pin
- private control-plane validation request

Full private Python suite on the preceding SHA had five failures only in the unrelated assertion accidentally broadened by the prior fixture edit. This update pins the corrected private main for another full networkless run. No inference, lease, Developer/Reviewer, private writes, Android build, or device test.
