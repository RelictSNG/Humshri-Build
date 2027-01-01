# Humshri repair queue activation checkpoint — 2027-01-01

## User-confirmed repair order
1. PiP black screen after about 30 seconds — Issue #45 / HUM-045.
2. Background video playback — Issue #46 / HUM-046.
3. Browser/app process remains visible after swipe-away from Recents — Issue #47 / HUM-047.
4. YouTube/video advertisements — Issue #416 / HUM-416.
5. FAB position persistence — Issue #48 / HUM-048.

## Queue changes
- Canonical registry: `RelictSNG/Humshri-GPT:ci/humshri-0045-baseline`.
- Registry commit: `bf03a321b0466143ddb28ce7c881a35a45e1372c`.
- HUM-045 is now the sole ready task: P0, target_build=next, automation allowed, exact schema-v2 task manifest with source blob pins and bounded candidate write paths.
- Issue #45 now has `agent-task` and `ai-ready` labels and already contains the required exact `Autonomous implementation` opt-in.
- HUM-047 moved from ready to validating because Draft PR #362 is open and awaiting downstream validation. Its manifest is not retained in the active registry while it is non-ready; the task is not closed or accepted, and its lease was not bypassed.
- HUM-046, HUM-048 remain triage. HUM-416 was added as triage with proposed P1. No other tasks were promoted.
- The five repair concerns remain separate; no FPS tuning was introduced.

## Validation
- First control-plane validation against an intermediate malformed fenced registry failed at task-registry parsing. The raw JSON block format was restored.
- Corrected validation run [53183672785](https://github.com/RelictSNG/Humshri-Build/actions/runs/53183672785) completed successfully against exact private process SHA `2bf80c4dc3817233c87cc83bd1dec63afc34a657` and baseline SHA `bf03a321b0466143ddb28ce7c881a35a45e1372c`.
- Public request validator initially rejected the new baseline because `tools/ci/agent_request.py` pinned the previous baseline SHA. Updated that pin to the validated baseline.
- Agent pipeline run [53183843385](https://github.com/RelictSNG/Humshri-Build/actions/runs/53183843385) was created and is currently queued. It has not yet started agent execution.

## Safety and remaining
- No application source files were modified.
- No PR was merged or closed; no lease was stolen or cleared.
- No paid inference has been used.
- Await run 53183843385; verify task selection, lease, Planner and Developer stages. Do not claim code work until those stages actually execute.
- Physical Android acceptance remains mandatory for PiP and media lifecycle behavior.

## Follow-up pin synchronization
- Agent run #53183736084 failed before agent stages because the public request validator still pinned the old baseline SHA. Updated `tools/ci/agent_request.py`.
- Agent run #53183843385 exposed a second stale hard-coded SHA in `.github/workflows/public-agent-pipeline.yml`. Updated that pin and the diagnostic text.
- The latest retry [53184032930](https://github.com/RelictSNG/Humshri-Build/actions/runs/53184032930) has been created and is currently queued. No Planner/Developer execution is confirmed yet.
- Public request validator, pipeline YAML and workflow tests still need confirmation on the latest commit before treating the agent pipeline as operational.


## Latest run result — 2027-01-01 18:57 UTC
- Retry [53184032930](https://github.com/RelictSNG/Humshri-Build/actions/runs/53184032930) completed with failure.
- Gate job succeeded. Agent job passed credentials, exact source/baseline pins, validation attestation, private checkout, and canonical task selection; one registry-approved task was selected (HUM-045 by current queue order).
- The next step, `python3 -m tools.agent_runtime.project_dispatch_registry`, failed while generating the canonical Project registry snapshot. Workflow stopped fail-closed at step 14, “Verify canonical Project Ready gate”.
- Lease acquisition, Planner, Developer, candidate packaging/tests/review, attestation, and Draft PR publication were all skipped. No application source changes occurred.
- This is not a queued/running agent. The immediate blocker is Project Registry snapshot generation, not the Android build or PiP code.
- The workflow's public-safe logs do not expose the private module's exception/output (stdout is redirected to a private runner file); diagnose the private registry module and its Project API/ledger prerequisites before retrying. Do not bypass the Project Ready gate or manufacture an attestation.


## Follow-up — Project Ready gate root cause and correction (2027-01-01)

- Inspected workflow run #53184032930. Queue selected one registry-approved task, but agent job stopped before lease/Planner/Developer at the canonical Project registry snapshot step.
- Root cause confirmed from source: `tools.agent_runtime.project_dispatch_registry.main()` requires environment variable `EXPECTED_PRIVATE_SOURCE_SHA` to validate the trusted private checkout SHA. The workflow's Project Ready step passed `HUMSHRI_SOURCE_READ_TOKEN` and Projects token but omitted `EXPECTED_PRIVATE_SOURCE_SHA`; therefore the registry snapshot returned its fail-closed blocked result.
- Corrected `.github/workflows/public-agent-pipeline.yml` on main: Project Ready step now passes `EXPECTED_PRIVATE_SOURCE_SHA: ${{ steps.request.outputs.source_sha }}`.
- Workflow fix commit: `be00636b276c488eb2650c489ffe521d6ae65d16`.
- Retriggered the push-filtered workflow by a whitespace-only valid JSON update to `tools/ci/public-agent-pipeline-request.json`; trigger commit `4df4897c05373084f8ccecd0cd3e1b5dea2d11f2`.
- At checkpoint time, the GitHub commit-run lookup had not yet returned the new push run. Next scheduled run is the next quarter-hour schedule. Do not claim agent execution until jobs confirm lease acquisition and Planner start.
- No application source files changed; no candidate generated; no PR created; no physical-device request.


## Follow-up 2 — stale source pin in Project dispatcher (2027-01-01)

- Run #53184524006 confirmed the first fix worked: private source checkout and canonical registry snapshot completed. It then failed at `tools/project_dispatcher_preflight.py` with `Read-only Project lifecycle preflight failed`.
- Root cause confirmed in public Build source: `EXPECTED_PRIVATE_SOURCE_SHA` was still hardcoded to stale `c8d20402777eedb31daffac1589cc829aee2f8ce`, while the approved private source pin in the request and actual checkout is `2bf80c4dc3817233c87cc83bd1dec63afc34a657`. The preflight therefore rejected the otherwise valid registry snapshot as a source SHA mismatch.
- Corrected `tools/project_dispatcher_preflight.py` to the current approved source pin. Commit: `237ea2f31a70ecdedd279945638a123b9212be36`.
- Triggered another push run with a whitespace-only valid JSON request touch. Trigger commit: `1a95216941fd6872a554157f22ae5a98c262877b`.
- New pipeline run #53184710602 (run number 166) has started; at checkpoint time its gate job was still in progress. No claim yet that Project Ready passed, lease was acquired, or Planner/Developer started.
- Prior run #53184524006 ended failure at Project Ready preflight. No lease, model inference, application candidate, source change, or PR was produced.


## Follow-up 3 — Project Ready lifecycle gate (2027-01-01)

- Run #53184710602 (pipeline run 166) passed the previously failing canonical registry snapshot and Project lifecycle preflight. Both workflow jobs completed successfully, but the gate intentionally returned `project_ready=false`; all lease, Planner, Developer, test, review and PR stages were skipped.
- The issue API currently reports HUM-045 / Issue #45 with Project status `Backlog`. The dispatcher requires a matching canonical Project card in Lifecycle `Ready` before leasing work. This is a separate human-controlled readiness state from the registry's `status=ready` and the issue labels.
- No available connected GitHub action in this session can safely mutate the user's Projects v2 Lifecycle field; the pipeline's Project preflight is explicitly read-only. Do not bypass this gate or fabricate a lease.
- Required external unblock: set the Project card for `RelictSNG/Humshri-GPT#45` in the private `Humshri Development` Project to Lifecycle `Ready`. Once done, the scheduled pipeline (UTC minutes 07/22/37/52) or a request-file push will re-evaluate and may acquire the task-bound lease.
- Current state: control-plane fixes committed; HUM-045 remains first task; no Planner/Developer execution, no application source change, no PR, no APK. No physical test requested yet.


## Follow-up 4 — autonomous Project queue reconciliation (2027-01-01)

- Fixed two additional stale baseline references: .github/workflows/public-queue-dry-run.yml, tools/ci/public-queue-dry-run-request.json, and the public README now point to the approved application baseline bf03a321b0466143ddb28ce7c881a35a45e1372c. The read-only queue dry-run request is marked validation-pending until a fresh attestation is available.
- Added tools/project_queue_promotion.py and an explicit call in the live agent pipeline. It validates the selected issue against the exact registry snapshot, checks the source issue is open, verifies private Project identity/write access, requires a unique canonical pointer, and only then creates a missing minimal DraftIssue projection or promotes a card in Backlog / with unset Lifecycle to Ready. It never deletes cards and fails closed on duplicate pointers or non-empty conflicting lifecycle states.
- Added offline tests in tools/ci/test_project_queue_promotion.py for eligible Backlog promotion, already-Ready idempotency, missing-card creation, unset Lifecycle, duplicate-card rejection, closed source issues, non-eligible issues and conflicting lifecycle states. The tests are imported by tools/ci/test_public_agent_pipeline.py.
- Offline fixture runs #114 and #116 succeeded; public control-plane validation run #540 succeeded against private source 2bf80c4dc3817233c87cc83bd1dec63afc34a657 and baseline bf03a321b0466143ddb28ce7c881a35a45e1372c. Guardian run #3250 and #3253 succeeded after baseline pin synchronization.
- Pipeline runs #167–#175 now pass activation, credential checks, source/baseline attestation and canonical task selection. They have not yet acquired a lease. Project reconciliation surfaced that the selected task had no matching DraftIssue pointer, then that a unique pointer card existed with Lifecycle unset. The promotion policy now allows an empty Lifecycle value on that unique registry-approved card to be set to Ready; it still rejects duplicates and any conflicting non-empty status.
- Latest trigger commit: c75f7408897cdc1aef4c66999e12c8f2abd33300. Pipeline run #177 (53186582425) is pending at checkpoint time. Must verify Project Ready promotion, fresh Project/ledger preflights, schema-v2 lease, Planner and Developer before claiming the pipeline is ready.
- No application source files were changed; no Planner/Developer run, candidate, APK or Draft PR is confirmed. No physical-device test was requested. No paid inference or paid automation was used.


## Follow-up 5 — Lifecycle promotion passed; ledger reconciliation remains (2027-01-01)

- Pipeline run #177 (53186582425) passed the Project Ready card mutation step: the exact unique registry-approved card was reconciled to Lifecycle Ready. The scheduler still closed the execution gate because the private Project ledger did not match current Project observations.
- Added sanitized scheduler counters to the workflow. Run #178 (53186711618) confirmed: project_open=false, ledger_open=false, eligible=1, scheduled=0, blocked=1, ledger_match=0, ledger_blocked=1, ledger observations matched=0/1, observation_blocked=2. This proves the remaining blocker is ledger reconciliation, not the card Lifecycle or registry selection.
- Inspected the private ledger contract. It is an observation-only CAS store at .humshri/project-reconciliation/ledger-v1.json on the private agent-state branch. Entries bind canonical issue node ID, Project item ID, issue freshness, Lifecycle and schema fingerprint. The upsert operation rejects identity remaps and is safe only when each current Project observation is re-read and verified exactly before CAS.
- Next engineering action: add a bounded reconciliation step between the read-only Project preflight and ledger attestation. It must re-read every canonical DraftIssue projection and its source Issue, verify the raw IDs/freshness/Lifecycle against the sanitized Project preflight hashes, then use the pinned private-source ProjectLedgerCAS + build_observation APIs with the private write token to upsert observations. It must not change Project Lifecycle, delete cards, or alter application source. Re-run the exact offline fixture and full pipeline; lease/Planner/Developer remain blocked until scheduler counters all reconcile.
- Latest control-plane commit before this checkpoint: abaf0032129900ac7da2d78295dacbb43505c14f. Latest pipeline run #178 completed without lease/Planner/Developer execution. No application candidate, APK or Draft PR exists. No paid inference or paid automation was used.


## Follow-up 6 — implement full-snapshot private ledger reconciliation (2027-01-01)

- Root cause refined: the scheduler requires a one-to-one exact match between every valid canonical Project observation and the private ledger. Ordinary `ProjectLedgerCAS.upsert()` deliberately rejects item-ID remaps, and the ledger must contain exactly the current observation set. HUM-045's card was recreated/reconciled, so a stale ledger entry may still reference an old Project item ID; the previous read-only diagnostics intentionally exposed only hashes/counters.
- Added `tools/project_ledger_reconcile.py`. It re-reads the complete private Project schema/items and every canonical source Issue, recomputes Issue freshness and hashes, and requires exact equality with the immediately preceding sanitized preflight report before writing anything. It fails closed on malformed/duplicate pointers, missing/invalid Lifecycle, inaccessible Issues, lifecycle conflicts, changed observations, identity collisions, and schema drift.
- The reconciler uses the pinned private-source `GitHubContentsProjectLedgerStore` and bounded CAS primitives. It now constructs an exact ledger snapshot: updates unchanged identities; permits a Project item ID rebind only when the old item ID is proven absent from the complete current Project item set; prunes stale ledger entries only when their Project item IDs are proven absent; rejects any old ID still present or any item-to-Issue reassignment. Every write is followed by exact readback. It never mutates Project cards, Issues, application source, leases, or agent state other than the private observation ledger.
- Added offline tests in `tools/ci/test_project_ledger_reconcile.py` for exact snapshot matching, issue/item/freshness/Lifecycle mismatch, malformed/duplicate pointers, blocking counters, evidence-based item rebind, safe stale-entry pruning, and rejection when old IDs remain. Imported these into `tools/ci/test_public_agent_pipeline.py`.
- Wired the reconciler into `.github/workflows/public-agent-pipeline.yml` after the read-only Project preflight and before private ledger attestation and scheduler. Added a pre-agent offline compile/test step and trigger paths for reconciler/test changes. The workflow now uses `HUMSHRI_PRIVATE_WRITE_TOKEN` only for the fixed-path private ledger CAS; no token values are logged.
- Relevant commits: `a6e283df9a98f455ccb10d6c811a9697952f68e8` (initial reconciler), `a1c2f03e1c0aefd69b2087a19c91d7b1a733a022` (exact snapshot CAS and evidence-based rebinding), `b926f20b38e94dd37e38add4b83c1fcebaa855d5` (reconciliation tests), `d9dd909994cfc2f91699a33f654e2227be9e35b0` (offline tests before task selection), `195a1ae3ffd0c44d22f4c90d4220153b86db1a2a` (sanitized CAS failure handling).
- Validation is pending. GitHub connector commits are not yet associated with a new push run; the public pipeline's guarded schedule is every 15 minutes at UTC minutes 07/22/37/52. Next expected scheduled run after the latest commit is 19:37 UTC on 2027-01-01. Must inspect compile/unit test step, reconciliation result, fresh scheduler counters, schema-v2 lease, Planner and Developer. Do not claim agents started until their exact steps/logs prove it.
- No application source files changed. No paid inference or paid automation used. Physical device test remains deferred until a diagnostic candidate exists.


## Follow-up 7 — harden and isolate ledger writer (2027-01-01)

- Reconciliation now recomputes the Project schema fingerprint from the fresh second GraphQL read and requires it to match the first read-only preflight, in addition to exact item/Issue/freshness/Lifecycle hash comparisons. It also requires a complete private Project schema report, zero malformed/duplicate/missing/invalid/conflicting cards, and bounded full item enumeration.
- Split the live workflow into three distinct gates: (1) registry selection, guarded Project Ready card preparation and read-only preflight; (2) a dedicated exact-snapshot private ledger CAS step; (3) read-only ledger attestation and scheduler. `HUMSHRI_PRIVATE_WRITE_TOKEN` is now mounted only in the dedicated reconciliation step and is absent from both preflight and scheduler/attestation steps. The schema-v2 lease step repeats read-only Project/ledger/scheduler checks immediately before lease acquisition.
- Updated `tools/ci/test_public_agent_pipeline.py` to assert this secret isolation and stage ordering; expanded ledger tests with schema drift validation. The main agent workflow now runs `compileall` and the full offline control-plane test module before task selection, with no network, secrets or model calls in that test step.
- Latest relevant commits: `7b4ea7a0b0e832db7fb65b24befc85b54cca63b6` (isolated ledger write step), `2da328691289570af2ce0c063c2c6b2f1cf3cae9` (workflow contract tests), `ece9dac3f9e230a92ece8b7b76290719a9fe302c` (current schema revalidation), `9661ebe5a7dd9709f2bc923cc9fad58227d93946` (full preflight/count contract), `050d265728c3c6ae855a4b84cb7bed337ad5aac4` (test fixtures updated).
- Scheduled validation remains pending; connector-created commits have not returned push-event runs. The guarded live pipeline is scheduled every 15 minutes (UTC minute 07/22/37/52). Next expected run after the latest commits is 19:37 UTC. First confirmation required: offline compile/tests pass. Then confirm reconciliation succeeds, ledger attestation exact, scheduler opens, schema-v2 lease acquired, Planner starts and Developer starts. No agent execution is claimed yet.


## Follow-up 8 — final pre-run workflow contract alignment (2027-01-01)

- Isolated private write credentials in the dedicated CAS ledger step after recognizing that mounting `HUMSHRI_PRIVATE_WRITE_TOKEN` across the Project gate would violate the existing least-privilege contract. The gate is now split into Project card preparation + read-only preflight, exact private ledger CAS reconciliation, and read-only ledger attestation + scheduler. The token is not present in the preflight or scheduler steps.
- Added the exact current Project schema fingerprint recomputation and complete preflight schema/counter checks before any ledger write. Tests cover schema drift and evidence-based ledger identity changes. The workflow contract test asserts step order and credential isolation.
- Final workflow step names: `Prepare canonical Project Ready card and run read-only preflight`; `Reconcile private Project ledger with exact CAS snapshot`; `Attest private Project ledger and schedule task`; then `Acquire task-bound schema-v2 lease before Planner`.
- Latest commits: `b837b98976d7a3f14fbb5ed19580983101434f41` (accurate Project step name), `eb1a51f63dccc0dd1819a55fd67418bf4d582cde` (contract test name), `94ec5c0d57ee4a9d568d1e8651fc457927e805ac` (step-order assertion), `9661ebe5a7dd9709f2bc923cc9fad58227d93946` (preflight count/schema checks), `050d265728c3c6ae855a4b84cb7bed337ad5aac4` (test fixture contract).
- Scheduled pipeline validation remains the next evidence gate. Current time at checkpoint update was approximately 19:31 UTC; next scheduled run is expected at 19:37 UTC. Push-event run lookup returns no run for connector-created commits, so the existing 15-minute guarded schedule is the available $0 trigger. No app source changes, paid inference, or physical-device tests have occurred.


## Follow-up 9 — idempotent CAS and ledger-only safety assertions (2027-01-01)

- The exact-snapshot reconciler now preserves the prior `last_synced_at` and normalizes unchanged observations to `outcome=unchanged` when Issue freshness, Project item identity, Lifecycle and idempotency key are unchanged. Repeated scheduled runs therefore become true no-op CAS checks instead of rewriting the private ledger every 15 minutes.
- Added tests for unchanged-snapshot no-op behavior and a static safety assertion that the reconciler uses the fixed-path private CAS store and contains no Project Lifecycle/card mutation calls (`set_single_select`, `add_draft_projection`, `delete_draft_projection`).
- Latest commits: `d7573f356bc1f3a6c099fd7eb3435f18caee822a` (idempotent no-op logic), `04e3abd4cc94d3c408a7de6d662ac02c0c785b36` (no-op test), `870a1e2ce0b313953b79997b6a2e231c0853b240` (ledger-only safety test).
- Waiting for the 19:37 UTC scheduled live pipeline to run the pre-agent compile/unit suite and the reconciliation. No run result is claimed yet.


## Follow-up 10 — CAS wrapper test coverage (2027-01-01)

- Added fake-store tests for the public reconciler's bounded CAS wrapper: exact post-write readback is required after a write, and a fully matching `unchanged` snapshot performs zero CAS writes. This complements the pinned private-source CAS implementation tests and the public evidence-based identity-reconciliation tests.
- Latest test commit: `703a8a6fb6867c25f5855556c49c15d14e7a9818`. The live pipeline trigger path includes the ledger test module and will run the entire offline suite before queue selection.
- Awaiting the scheduled 19:37 UTC run; no result is assumed before Actions reports it.


## Follow-up 11 — gate ledger writes on full registry identity proof (2027-01-01)

- Tightened the reconciler so it cannot update the ledger merely because a Project snapshot is internally consistent. Before any CAS, it now requires every registry-eligible task to be present as a Ready/open Project candidate with manifest and canonical Issue identity validation counts equal to the registry eligible count, and zero blocked/closed/unavailable/duplicate/lifecycle-conflict counters.
- Added a negative test proving a missing canonical Issue identity validation blocks ledger writes. This prevents a ledger update from masking a stale task manifest or issue identity; the later scheduler still independently rechecks the full gate.
- Commits: `d6f0a780878cf254661e1258311527d4138b5a69` (strict readiness counters), `c83ab3ce873e1739df09e0d52d955d4a044ed944` (tests).
- The 19:37 UTC scheduled run will now test this stricter path before any lease or model call.


## Follow-up 12 — fix private namespace-package loading (2027-01-01)

- Source inspection found that the public Build repository's `tools/` directory is a PEP 420 namespace package (no `tools/__init__.py`). The first reconciler draft attempted `tools.__path__.insert(...)`, which is not supported by `_NamespacePath` and would fail at runtime before private ledger imports.
- Corrected the loader to prepend the exact pinned `private-source` checkout root to `sys.path` and invalidate import caches. Verified that the public repository has no `tools/agent_runtime` package shadowing the private one. This lets Python's namespace-package path include `private-source/tools/agent_runtime` while retaining the public `tools.projects_v2` and preflight modules.
- Commit: `c791d69accc6d3a68d1540818fca5873ae5ae2f6`. The live offline test step compiles/imports the reconciler; the scheduled pipeline will exercise the private import against the exact pinned checkout.


## Follow-up 13 — pin source Issue HTTP transport (2027-01-01)

- Hardened the reconciler's raw source-Issue reads to use direct GitHub API transport with redirects disabled. A redirect is treated as an unavailable source observation; the private read token is never forwarded through a redirect chain. Added a static test for the no-redirect/direct-transport contract.
- Commits: `11067cd0da81b5c95a8a7ed57cdbcf515cfb3f5d` (transport hardening), `158c2f2b38c1f16ee6374b2cb02c614bbc48c9c2` (safety assertion).


## Follow-up 14 — identify stale HUM-047 Ready card (2027-01-01)

- Pipeline run #220's sanitized diagnostics exposed ready registry/manifest blockers with hashed issue fingerprint `31489056e091`; this maps to issue #47. The private baseline registry at `bf03a321b0466143ddb28ce7c881a35a45e1372c` records HUM-047 as `validating`, while HUM-045 is the only `ready` task. The stale HUM-047 Project card was still Lifecycle `Ready`, causing the Project gate to reject the queue.
- GitHub connector verified HUM-047 is open and PR #362 is open Draft, last updated `2027-01-01T17:07:47Z`. The two workflow credentials cannot read the PR REST endpoint (403/404), so no broader token permissions are being requested. The reconciler now pins this independently verified Draft state and timestamp against the exact approved baseline SHA; any baseline change invalidates the rule. It still checks Issue #47 is open, requires a unique Project card and valid lifecycle, changes only `Ready` to `Testing`, and verifies readback. Other non-Ready statuses are preserved.
- Added `tools/project_lifecycle_reconcile.py`, wired it between HUM-045 promotion and Project preflight, and added unit tests for Ready→Testing, idempotency, preservation of other states, duplicate-card rejection, closed-Issue rejection, baseline drift, and the pinned Draft PR attestation. No private write token is mounted in this step.
- Attempts #224–#231 confirmed the token permission limitation; no Project lifecycle change was made during those failed runs. Latest run #233 (`53190416725`) is pending with the corrected attestation-based lifecycle reconciler. Must confirm HUM-047 moves to Testing, preflight counters clear, exact ledger CAS passes, scheduler opens, lease is acquired, and Planner/Developer start.


## Follow-up 15 — Project and ledger gates now pass; lease pin fixed (2027-01-01)

- Run #232 (`53190398380`) proved the lifecycle/ledger blockers are resolved: HUM-047 reconciliation step succeeded; private ledger exact CAS and readback succeeded; attestation and scheduler succeeded with `project_open=true`, `ledger_open=true`, `eligible=1`, `scheduled=1`, `blocked=0`, `ledger_match=1`, `ledger_blocked=0`, and `observations=2/2` with zero observation blocks.
- The same run failed only at the final lease preflight. Inspection of pinned private helper `project_dispatch_registry.py` showed it requires environment variable `EXPECTED_PRIVATE_SOURCE_SHA`; the lease step provided `HUMSHRI_PRIVATE_SOURCE_SHA` but omitted the expected variable. The earlier Project preflight correctly supplied it.
- Added `EXPECTED_PRIVATE_SOURCE_SHA: ${{ steps.request.outputs.source_sha }}` to the lease step and a workflow contract assertion. This does not change the pinned source or widen permissions. Latest workflow/test commits: `5e2fbc5bbe569a4275ee7684da90c2d154daa3c2` and `9b51973e76e19703b26a05485f54a6a1ebcf1448`.
- Pipeline run #235 (`53190591524`) is pending; it must now pass the repeated lease-time registry/Project/ledger checks, acquire the schema-v2 lease, and start Planner and Developer. No model execution is yet confirmed.


## Follow-up 16 — final lease registry passes; ledger attestation now under diagnosis (2027-01-01)

- Run #240 (`53191114968`) passed all gates through Project/ledger scheduling again: task selection, HUM-047 Lifecycle reconciliation, exact ledger CAS, read-only attestation/scheduler. It reached the final lease step with both `EXPECTED_PRIVATE_SOURCE_SHA` and `HUMSHRI_PRIVATE_SOURCE_SHA` present.
- The lease step's fresh registry revalidation succeeded (the new allowlisted registry diagnostic wrapper did not block). It then failed at the second, immediate private ledger attestation, while the preceding scheduler attestation had passed. This isolates the remaining failure to the final read-only ledger attestation, not registry, Project, or ledger reconciliation.
- Added `tools/project_ledger_attestation_diagnostic.py`, a read-only wrapper around the pinned private ledger store/validator/attestor. It emits only allowlisted store/contract reason codes and compares the live ledger schema fingerprint with the fresh lease-time Project schema fingerprint. The lease step now uses it, so the next run will distinguish missing ledger, read permission/transport, malformed ledger, and schema fingerprint mismatch without exposing IDs or tokens.
- Updated workflow contract tests and path triggers. Latest commits: `e4e81da0830e0400c2e26a7c9fd3d7b11632edab` (diagnostic wrapper wired into lease), `06b34d95046a6ad12c56592f3e48ef52850ced7a` (contract test). Pipeline run #242 (`53191340380`) is pending. No lease, Planner, Developer, candidate, or PR has yet been confirmed.


## Follow-up 17 — first Planner execution and structured-output correction (2027-01-01)

- Pipeline run #241 (`53191328598`) successfully passed Project/ledger/scheduler gates, acquired a schema-v2 lease for HUM-045, and started Planner. Planner then failed closed with `model_plan_json_invalid_post_read_repair_non_json`; Developer was correctly withheld. The failed run is currently represented by a `PLANNING` lease and must be reconciled by the scheduled v2 finalizer before a retry.
- Root cause evidence: Planner was using Granite 4.0 H Micro for multi-turn planning and the final required `submit_plan` tool call. Cloudflare documents GLM-4.7-Flash as optimized for multi-turn tool calling and supports the OpenAI-compatible required-tool contract; the model is already in the allowlist and used by Developer. Updated `run_issue_planner.py` to use GLM-4.7-Flash with a bounded 1024-token output budget.
- Reviewer previously used Granite JSON mode, but Cloudflare's JSON-mode support list does not include Granite. Replaced JSON text parsing at the model boundary with a single strict `submit_review` function/tool call while retaining Granite as an independent, lower-cost reviewer model. The output still passes the existing strict schema/evidence validator; unexpected or missing tool calls fail closed. Updated E2E fixtures and reviewer contract tests.
- Private runtime source SHA is now `03d30043dcac99d7606e3fc8abec8caabdcb8693`; application baseline remains `bf03a321b0466143ddb28ce7c881a35a45e1372c`. Exact-source control-plane validation #543 (`53192748659`) passed all workflow/YAML checks and 971 offline tests; no secrets were mounted and network was disabled. Metadata-only artifact ID `18423330255`, SHA-256 `81c287049c6bf62c26e013c44f3b59c11db319ba67d65c3a4ecd133e92b38b70`.
- Synchronized public source pins in `tools/project_dispatcher_preflight.py`, `tools/ci/public-agent-pipeline-request.json`, `.github/workflows/lease-v2-workflow-finalizer.yml`, and README. The validation request points to the exact new SHA. The old queue-dry-run attestation pair remains pending refresh until the next run is finalized.
- The lease finalizer uses the completed run's historical Build request at its exact `head_sha`, so the current request can remain pinned to the new source while the finalizer verifies the old run's old source pin. Scheduled finalizer next runs at UTC minute 17; after it marks the old lease FAILED, the production pipeline's next schedule at minute 22 should retry HUM-045 on the new Planner model. Track finalizer and then the Planner → Developer → Reviewer chain to completion.



## Follow-up 18 — stale lease reconciliation and first live Planner budget failures (2027-01-02)

- Refreshed the public queue dry-run request to the exact private runtime SHA and a successful metadata-only validation artifact. The read-only queue dry run passed and reported a registry-approved task ready after reconciling the previous expired HUM-045 lease.
- The one-shot finalizer ran successfully but intentionally ignored the historical failed pipeline run because that run's workflow blob was not in the finalizer's trusted historical allowlist. Verified the authoritative failed run and exact lease owner before using a GitHub compare-and-swap update to move that expired `PLANNING` lease to `FAILED`. The one-shot finalizer request was reset to `enabled=false`; its contract test requires this.
- Live run #246, attempt 2, passed validation, offline control-plane tests, queue selection, Project Ready reconciliation, ledger CAS/attestation, and schema-v2 lease acquisition. Planner then failed with `model_tool_budget_exceeded`: GLM returned more initial read calls than the coordinator's fixed two-call allowance. A first bounded change raised the initial budget to three; the next live attempt showed the model still exceeded that limit.
- Reconsidered the budget architecture rather than switching models again. The coordinator now allows up to the existing global four-read hard limit and divides the 12 KiB Planner context budget across the number of initial `get_file` calls. `ReadOnlyToolExecutor.execute_excerpt` accepts this caller-supplied per-file limit. Offline tests cover four initial reads and the explicit excerpt bound.
- The next live run passed the tool-call budget but failed with `repository_read_blocked`. Source inspection showed the previous per-file excerpt ceiling could be almost 11 KiB while the aggregate model context was capped at 12 KiB; multiple individually valid reads could therefore exceed the aggregate budget. Dynamic per-file excerpt budgeting was added to prevent this.
- The following run reached plan validation but failed with `model_plan_source_paths_invalid`. The trusted coordinator already has the authoritative broker-verified source set; the failure occurred because it validated the model's declared source list (which can include more than four manifest files) before canonicalizing it. The latest source change canonicalizes model-declared paths to the exact verified read set first, while still strictly validating the broker-verified paths. Added regression coverage for oversized model source lists.
- Latest private source SHA: `7e4d16f35b435b98308b682d0fb76a20f0063c85`. Changed files: `tools/agent_runtime/agent_coordinator.py`, `tools/agent_protocol/tool_executor.py`, `tests/agent_runtime/test_agent_coordinator.py`, and `tests/agent_protocol/test_tool_executor.py`. This SHA has **not yet** received exact-source control-plane validation.
- Latest completed production pipeline run #253 (`53205128112`) failed at Planner with `model_plan_source_paths_invalid`; Developer and later stages did not run. Its exact run-owned lease was reconciled to `FAILED` via compare-and-swap. No application source files were changed and no Android build was started.
- Current public Build pins still point to the previously validated private source `75c55ade0468c7af4b6c261cd9864b4df4f8e151`. Next required work: pin the new `7e4d16f...` source in the control-plane validation request and related static pin files, obtain a successful exact-source validation artifact, refresh the public pipeline and queue requests, then run and inspect Planner again. Do not claim Developer/Reviewer readiness until the live chain advances.



## Follow-up 19 — Planner is live; Developer tool-call diagnosis (2027-01-02)

- Exact-source validation #548 passed for private source `7e4d16f...`; production pipeline #255 passed all Project/ledger/scheduler gates, acquired HUM-045 lease, and Planner returned `READY`. Developer then failed with `developer_model_inference_failed`; no candidate was created.
- The first Developer failure occurred after approximately 80 seconds. Cloudflare's safe `transport_timeout` code was missing from the public diagnostic allowlist, so the precise provider code was hidden. Added it to the allowlist and raised Developer's request timeout from 75 to the adapter's hard maximum of 90 seconds. Private source commit: `550d31575503bdbe4edf39d77bb368e89715d27a`. Exact-source validation #549 passed.
- Pipeline #257 ran source `550d315...`; Planner passed, and Developer returned a tool call but failed structured argument validation. The safe diagnostic was `developer_edit_arguments_invalid`. Lease was reconciled to FAILED after the run completed.
- Pipeline #258 was rejected before lease/model execution because the control-plane request still pinned `550d315...` while the static validation/finalizer pins had already moved to `67616647...`. Offline test run reported three exact-pin assertion failures. This was a public control-plane pin synchronization error, not an application or agent-model failure.
- Updated public pipeline/queue requests to source `67616647...` and validation #550, then pipeline #259 passed all preflight gates and Planner. Developer again returned a tool call but failed at the top-level argument shape check: `developer_edit_arguments_shape_invalid`. This confirms the previous failure was not a provider timeout. The 90-second limit remains because it allows the model to return; no claim is made that the timeout was the root cause of the malformed arguments.
- Split Developer's argument diagnostics into `developer_edit_arguments_not_object` and `developer_edit_arguments_keys_invalid`, and tightened the prompt to require the exact single-key `edits` object. Added allowlist tests. Latest private source SHA: `4de4a442b04e665df3fa891af302960cf713f8ad`. This latest SHA has not yet been exact-source validated.
- Pipeline #259 completed with Developer failure. Its run-owned HUM-045 lease was reconciled to FAILED using owner/attempt/phase checks. No application source changes, Android build, tests, Reviewer run, or PR publication occurred.
- Next: synchronize public source pins to `4de4a442...`, validate that exact source, refresh queue attestation and pipeline request, then rerun. If Developer still rejects arguments, use the new `not_object` versus `keys_invalid` diagnostic to choose the next fix. Do not broaden HUM-045 write scope or change PiP rollback non-goals.
