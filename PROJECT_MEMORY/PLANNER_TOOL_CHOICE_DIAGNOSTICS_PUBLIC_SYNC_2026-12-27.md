# Planner final-tool enforcement public sync — 2026-12-27

## Merged changes

- Public diagnostic artifact PR #144 merged: https://github.com/RelictSNG/Humshri-Build/pull/144
- Public merge commit: `7b07af07a37386d06135f456044d8c2665bfcb90`.
- Adds an always-uploaded sanitized JSON diagnostic artifact to every manual Planner-only preflight run (14-day retention).
- Artifact excludes task/issue identity and content, model output, tool names/arguments, private stderr, and raw logs.
- The artifact upload action is pinned to the existing verified `actions/upload-artifact@v4.6.2` commit.
- Security audit, dependency check, and Android no-secret validation checks succeeded. Gradle dependency submission completed successfully.

## Private source change

- Private PR #163 merged: https://github.com/RelictSNG/Humshri-GPT/pull/163
- Private main merge commit: `3f6126d68e4cb25b3ba059d67bf8f1b008480708`.
- Final Planner phase now requests `tool_choice=required` and `parallel_tool_calls=false` with only the `submit_plan` schema.
- The same forced single-tool behavior is applied to structured-plan repair.
- Post-read protocol errors are now separated into finite safe categories for call-count, call-shape, and unexpected tool-name failures.
- Offline regression tests were added. They have not yet been executed by the exact-source validation workflow.

## Public source pin synchronization branch

- Branch: `sync/planner-tool-choice-diagnostics`.
- The following files now pin private source `3f6126d68e4cb25b3ba059d67bf8f1b008480708`:
  - `.github/workflows/manual-agent-no-write-preflight.yml`
  - `tools/ci/control-plane-validation-request.json`
  - `tools/ci/planner-only-preflight-request.json` (still disabled)
  - `tools/ci/public-agent-pipeline-request.json`
- All four production request files now share the canonical source SHA. The queue dry-run request still carries the prior validation run/artifact identifiers; those will be replaced only after fresh exact-source validation succeeds. README attestation metadata is also held until then.
- Private application baseline remains `30ac49c57c9575a587b18b5d167bfddacacdcece`.
- No Planner-only request is armed yet.

## Next validation gates

1. Merge this public sync PR after public PR checks pass.
2. Run the exact-source control-plane validation for private main SHA above; this must remain network-disabled and secret-free.
3. Update the public queue dry-run request to reference that exact validation run and artifact, then complete a read-only queue dry-run.
4. Arm one Planner-only no-write request and wait for user to click Run workflow (the GitHub connector cannot dispatch).
5. Disarm immediately when the run starts; inspect the safe artifact and continue only with evidence.

## Scope and safety

No inference run was made by this sync. No lease, Developer, Reviewer, private write token, agent-pipeline source write, candidate, attestation, publication, Android build, or physical-device test occurred. The existing standing authorization remains limited to repeated Planner-only no-write inference runs.


## Live verification and disarm — 2026-12-27

- Planner-only workflow run #35 succeeded: https://github.com/RelictSNG/Humshri-Build/actions/runs/52139304447
- Exact private source pin: 3f6126d68e4cb25b3ba059d67bf8f1b008480708; application baseline: 30ac49c57c9575a587b18b5d167bfddacacdcece.
- Sanitized artifact Humshri-Planner-Diagnostic-52139304447-1 confirms queue selection, request validation, and Planner all succeeded; no safe failure diagnostic was emitted.
- The live run validates the forced single-tool Planner request for this inference. It is not a guarantee against every possible provider response.
- No lease, Developer, Reviewer, private write token, candidate, attestation, publication, repository-source change, Android build, or Android test occurred.
- One-shot Planner-only request was disarmed immediately after run detection. Disarm commit: 0414542949b1fa636d77e2fcbecd6511cb9a859c.
- Artifact ID 17987913266; 14-day retention. Private checkpoint updated with the full run evidence.


## Full agent pipeline made manual-only — 2026-12-27

- User explicitly authorized proceeding with HUM-047 execution and all required pipeline stages.
- Public workflow `.github/workflows/public-agent-pipeline.yml` changed in commit `823b6368a01d5c8429464ae7fc6a936f2ee842d8`.
- Removed the six-hour `schedule` trigger; retained only `workflow_dispatch`.
- Added an explicit `github.event_name == 'workflow_dispatch'` job guard, so scheduled or other event types cannot enter the agent job even if repository enablement variables are true.
- Existing zero-cost, accepted-fixture, pipeline-enabled, repository, and main-branch gates remain unchanged.
- No Guardian workflow was modified. No pipeline run was dispatched by this change.
- Remaining activation gate: `HUMSHRI_AGENT_PIPELINE_ENABLED == 'true'` (plus existing zero-cost and fixture acceptance variables). The available GitHub connector cannot read or change repository Actions variables and cannot dispatch a workflow. Therefore variable state is unverified and a manual Run workflow action is still required if the gate is not already enabled.
- Next: verify this workflow revision on main, then user-trigger the now-manual-only pipeline; monitor it through terminal completion and inspect the resulting private-safe stage summary. Do not claim any agent stage has run until Actions confirms it.


## Full pipeline run #6 — lease credential blocker — 2026-12-27

- User enabled the missing `HUMSHRI_AGENT_PIPELINE_ENABLED` repository variable and manually dispatched run #6: https://github.com/RelictSNG/Humshri-Build/actions/runs/52140949302
- Run used public workflow commit `6c35079ed54db2127569e6d6cb4339926c1598e6`, private source pin `3f6126d68e4cb25b3ba059d67bf8f1b008480708`, and application baseline `30ac49c57c9575a587b18b5d167bfddacacdcece`.
- Request validation, fresh control-plane attestation resolution, exact source/baseline verification, read-only checkouts, Python setup, canonical task selection, and Cloudflare Planner all succeeded.
- Planner completed with a READY plan; the workflow advanced to `Acquire private durable lease`.
- Lease step failed. Public job log shows the step's `GITHUB_TOKEN` environment variable resolved to an empty value (not masked/nonempty). The workflow maps this from `secrets.HUMSHRI_PRIVATE_WRITE_TOKEN`; therefore that Actions secret is absent, unavailable to this workflow, or empty. The connector cannot distinguish those account-side states.
- The step exited before any Developer proposal. All later steps (candidate packaging, Android SDK setup, tests, independent Reviewer, attestation, Draft PR publication) were skipped.
- Fail-closed behavior worked: no candidate, attestation, or publication; no raw private diagnostics or task metadata uploaded. Cleanup and public-safe summary succeeded.
- Next blocker is external configuration: set a non-empty `HUMSHRI_PRIVATE_WRITE_TOKEN` Actions secret in the public `Humshri-Build` repository. It must be a narrowly scoped token able to create/update the lease state in private `Humshri-GPT` and later create a private Draft PR; do not paste it into chat or logs. Verify token scope/expiry before another run. Existing source-read token and Cloudflare credentials were sufficient for earlier stages.
- Do not retry the full pipeline until the write-token secret is configured; retrying unchanged would repeat the same failure.
- Guardian was not modified. No Android build/test or physical-device test occurred.


## Full pipeline retry #6 attempt 2 — lease passed, Developer failed — 2026-12-27

- User confirmed creation of the `HUMSHRI_PRIVATE_WRITE_TOKEN` Actions secret. The secret value was not requested or exposed in chat.
- Re-ran only the previously failed `agent` job in workflow run #6. GitHub accepted the rerun; attempt 2 started at 2026-12-27T17:04:32Z.
- Run: https://github.com/RelictSNG/Humshri-Build/actions/runs/52140949302
- Exact public workflow commit remains `6c35079ed54db2127569e6d6cb4339926c1598e6`; private source pin remains `3f6126d68e4cb25b3ba059d67bf8f1b008480708`; application baseline remains `30ac49c57c9575a587b18b5d167bfddacacdcece`.
- Request validation, fresh control-plane attestation, exact source/baseline verification, read-only checkouts, Python setup, canonical task selection, and Cloudflare Planner all succeeded.
- Crucial credential result: `Acquire private durable lease` succeeded. This proves the configured Actions secret was available and sufficient for the private lease write path.
- `Generate bounded Developer proposal (Cloudflare only)` then failed. Public workflow log reports only: “Developer stage failed; private diagnostics withheld.” No safe diagnostic category or provider error is exposed in the public log; the exact cause is therefore not established.
- Candidate packaging, Android SDK setup, candidate unit tests, independent Reviewer, attestation, and private Draft PR publication were skipped. Cleanup and public-safe summary succeeded. Run ended failed.
- No candidate, attestation, or Draft PR was created. No Android build/test or physical-device test occurred. Guardian workflows remain untouched.
- Do not retry Developer blindly. Next investigation must inspect the exact pinned private Developer entrypoint and its safe failure classification / model request contract, then add a sanitized diagnostic that distinguishes provider HTTP errors, malformed tool protocol, and empty/invalid proposal without exposing task text, model output, or tool arguments. Only after that evidence-based change and its tests should another pipeline attempt be made.


## Developer diagnostics instrumentation and exact-source validation — 2026-12-27

- Full pipeline run #6 attempt 2 accepted the newly configured `HUMSHRI_PRIVATE_WRITE_TOKEN`; durable lease acquisition succeeded. Developer proposal generation failed, and the previous public wrapper hid all stage diagnostics.
- Private PR #164 merged as `1893da63d17f1e833c8ed33c6a4da112c2a0ea21`. It adds finite safe diagnostic codes for Developer contract failures, strict allowlisting in the public-safe formatter, and unit tests. No prompt, provider, task selection, patch policy, or write capability changed.
- Private checkpoint `PROJECT_MEMORY/DEVELOPER_SAFE_DIAGNOSTICS_2026-12-27.md` committed separately as `ae055bce675f8f8a501a3571fa3347b146750624`.
- Public PR #146 merged as `f4ed716f96b3cc624f7279f2418495df841afa18`. It surfaces only the bounded sanitized Developer summary (max 2048 bytes) on failure and updates stale contract tests to assert manual-only triggering and the single sanitized summary sink.
- Public PR #146 checks all passed: PR validation, workflow security audit, dependency review, and Gradle dependency submission. The first PR attempt exposed two stale contract tests that still expected the old scheduled trigger and prohibited all step summaries; those tests were corrected and the rerun passed.
- Exact-source validation run #105 succeeded: https://github.com/RelictSNG/Humshri-Build/actions/runs/52142920071
  - Private source validated: `1893da63d17f1e833c8ed33c6a4da112c2a0ea21`.
  - Application baseline: `30ac49c57c9575a587b18b5d167bfddacacdcece`.
  - `Ran 556 tests ... OK`; `PROJECT_STATE_VALID=1`.
  - Network disabled, secrets not mounted, exact source and baseline verified, private checkout credentials not persisted, metadata-only attestation uploaded.
  - Artifact ID `17988513625`, 30-day retention.
- Public pipeline request now pins private source SHA `1893da63d17f1e833c8ed33c6a4da112c2a0ea21`, which is the exact source SHA covered by run #105.
- Existing issue #47 lease from run #6 attempt 2 remains in `PLANNING` and expires at `2026-12-27T17:20:08Z`. Do not retry before expiry; no lease mutation was made manually.
- Next: after lease expiry (`2026-12-27T17:20:08Z`), start a NEW `workflow_dispatch` run (run #7), not a rerun of run #6. A rerun would retain run #6's older workflow YAML and would not include the newly merged sanitized-summary step. The GitHub connector cannot dispatch workflows, so the user must click Run workflow on the manual-only pipeline page after expiry. The new run will use the updated request pin and fresh validation attestation; its Developer failure path will expose only the finite safe diagnostic. Continue monitoring through completion.
- No candidate, Android tests, Reviewer, attestation, Draft PR, APK build, or physical-device test has occurred. Guardian workflows remain untouched.


## Same-run Developer diagnostic visibility and attempt 3 — 2026-12-27

- Private PR #166 merged as `eb0416cb34abdc919b96e7c36a83d789cf20ec20`.
- It centralizes access to the standard Actions step-summary path in `actions_context.public_step_summary_path()`; the Developer entrypoint writes only `safe_error_message()` output there when public execution is enabled. Raw exception text, stdout/stderr, issue text, source content, model output and tool arguments remain private.
- Exact-source validation run #107 succeeded for `eb0416cb34abdc919b96e7c36a83d789cf20ec20`: https://github.com/RelictSNG/Humshri-Build/actions/runs/52143784316
  - 558 tests passed; `PROJECT_STATE_VALID=1`.
  - Network disabled, no secrets mounted, exact source/baseline verified, metadata-only attestation uploaded (artifact `17989638336`).
- Pipeline request pins exactly this validated private source SHA.
- Reran failed `agent` job in run #6 as attempt 3 (same run ID, required by the lease retry protocol): https://github.com/RelictSNG/Humshri-Build/actions/runs/52140949302
  - Exact validation attestation and source/baseline checks passed.
  - Task selection, Planner and lease acquisition succeeded.
  - Developer proposal failed again.
  - The updated private Developer entrypoint writes a sanitized `Humshri Developer safe diagnostic` section to the Actions job summary. The connector can read job steps/logs but does not expose the GitHub job-summary markdown; the raw log continues to suppress private diagnostics.
  - User must open the run's `agent` job summary and provide only the line under `Humshri Developer safe diagnostic`. Do not paste raw logs, task text, model output, or credentials.
- Lease is now owned by run `52140949302`, attempt `3`, phase `PLANNING`, and expires at `2026-12-27T17:33:51Z`. Do not blindly retry attempt 4 before identifying the safe diagnostic.
- No candidate, Android tests, Reviewer, attestation, Draft PR, APK build, or physical-device test occurred. Guardian workflows remain untouched.

## Developer source-read diagnostics, exact validation and merge — 2026-12-27

- User provided the exact safe diagnostic from run #6 attempt 3: `developer_source_read_failed`.
- Private source review showed `ReadOnlyToolExecutor.execute()` returned only a generic failure envelope, while `propose_patch_from_snapshot()` collapsed all source-read failures into one diagnostic. The pinned read sequence is commit metadata → recursive Git tree → exact blob.
- Private PR #167 added finite, stage-specific safe diagnostics for commit/tree/blob transport and response failures, commit/tree identity, recursive tree integrity, missing/ambiguous path, blob identity/encoding, base64 and UTF-8. Only a fixed allowlist reaches the public Actions summary; private error text and response bodies remain withheld. Read-only permissions, endpoint allowlist, path allowlist, pinned SHA and integrity checks were not weakened.
- Private exact-source validation run #110: https://github.com/RelictSNG/Humshri-Build/actions/runs/52146570078
  - Validated source `8708fe9190a5ac03e9bbc9e0e14f594db1d56759`.
  - Baseline `30ac49c57c9575a587b18b5d167bfddacacdcece`.
  - 562 Python tests passed; private workflow YAML/action pins, exact source/baseline and credential cleanup passed.
  - Test container had network disabled and no secrets. Metadata-only validation attestation upload succeeded.
- Private PR #167 merged as `daa2815f523774e8e8475b656598b216b736d997`.
- Public pipeline request now pins this validated merged private source SHA.
- Existing issue #47 lease file remains phase `PLANNING`, run `52140949302` attempt 3, expiry `2026-12-27T17:33:51Z` UTC. It is expired relative to pipeline preparation; inspect the lease acquisition result on the next new manual run rather than editing lease state directly.
- New run #7 must be a fresh manual `workflow_dispatch` because the pipeline is manual-only and the connector cannot dispatch it. It must use the current request pin and fresh validation attestation. Continue monitoring all stages after the user starts it.
- Guardian workflows/checks were not edited. Push-triggered Guardian runs are platform automation and were not managed or modified.
- No Developer proposal, candidate, Android tests, Reviewer, attestation, Draft PR, APK build, or physical-device test has completed for HUM-047.
