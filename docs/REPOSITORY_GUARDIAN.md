# Humshri Repository Guardian

**Current operations:** Guardian is read-only; use [the 2027-01-02 operations index](OPERATIONS_INDEX.md) and actual workflow/API evidence. Dated deployment and operational checkpoints below describe their observation times, not current execution gates.

## Purpose

Continuously detect drift across the Humshri repositories and the durable project record. The Guardian is separate from the Android application and must never change Kotlin, Compose, GeckoView, Gradle application configuration, APKs, signing material, releases, or physical-device acceptance records.

Current repository roles:

- `RelictSNG/Humshri-GPT`: private source of truth for application source, engineering decisions, task registry, and project state.
- `RelictSNG/Humshri-Build`: public build and automation plane. It may read the private repository only at exact commit SHAs.

## Architecture

1. GitHub sends signed webhooks for default-branch pushes, pull requests, Issues, Releases, and completed default-branch workflows in the private source repository.
2. A Cloudflare Worker verifies `X-Hub-Signature-256`, rejects unknown repositories/events, strips the original payload down to non-sensitive metadata, and dispatches a `repository_dispatch` event to Humshri-Build.
3. Public Humshri-Build main pushes trigger the audit workflow directly. A GitHub Actions schedule performs full reconciliation every six hours, catching missed or failed private-repository webhook deliveries.
4. The public GitHub Actions workflow runs deterministic checks using the public GitHub token and the existing read-only `HUMSHRI_SOURCE_READ_TOKEN`.
5. The first release is read-only: it publishes a machine-readable report and fails the run when drift is found. It does not write to either repository, create PRs, run AI inference, acquire task leases, or activate the application-development agent.

This is event-driven monitoring with periodic reconciliation, not an always-running process. No personal computer or open ChatGPT session is required after the Worker is deployed and the webhooks are configured.

## First audit contracts

The initial deterministic audit checks:

- live private `main`, public `main`, and the approved application-baseline branch refs;
- source SHA pins in the public agent-pipeline and control-plane validation requests;
- the source SHA recorded in the public README;
- private `PROJECT_MEMORY/PROJECT_STATE.json` against live private/public refs and the application baseline;
- the open-PR count recorded in the project-state snapshot;
- the latest private-main SHA recorded in the agent automation status document.

Findings are evidence-based. A missing file, unavailable API, malformed response, or missing token is an audit error, not a clean result. The report records the observed SHAs and exact finding codes.

## Change policy

### Allowed in the initial phase

- Read repository metadata, refs, open PR metadata, and explicitly allowlisted project-state files.
- Produce JSON and Markdown audit reports.
- Fail closed when evidence is incomplete or contradictory.

### Not allowed in the initial phase

- Direct commits or automatic merges.
- Changes to private or public repository files.
- Changes to GitHub variables, secrets, permissions, billing, or Cloudflare account settings.
- Android source/build changes, APK builds, releases, signing operations, or physical-device claims.
- AI inference or paid-service fallback.

### Later controlled remediation phase

After the read-only audit has passed repeatedly, add a separate remediation worker that may open narrowly scoped Draft PRs. Each remediation must:
- be tied to a finding code and exact observed source SHAs;
- update only an explicit allowlist of generated status/pin/documentation files;
- re-fetch the base and verify it has not moved;
- run the full relevant offline validation;
- create a Draft PR, never merge it automatically;
- stop if a change touches product source, task approval, accepted/rejected device evidence, credentials, or security policy.

Semantic documentation changes that require engineering judgment remain recommendations for review. The model must not rewrite decisions or acceptance history based on inference.

## Deployment prerequisites

Create a Cloudflare Worker secret for `GITHUB_WEBHOOK_SECRET` and a fine-grained GitHub token as `GITHUB_DISPATCH_TOKEN`. The token should be restricted to `RelictSNG/Humshri-Build` and have only the repository permission required to create repository dispatch events (Contents: write). Do not put either secret in Git.

Configure a GitHub webhook on the private source repository:

- URL: the deployed Worker URL ending in `/github/webhook`
- Content type: `application/json`
- Secret: the same `GITHUB_WEBHOOK_SECRET`
- Events: Push, Pull requests, Issues, Releases, Workflow runs

The public Actions repository must already contain the read-only `HUMSHRI_SOURCE_READ_TOKEN` secret. Its value is never printed or copied into artifacts.

The Worker uses the Cloudflare Workers Free plan only. No Workers AI is required for deterministic auditing. No paid fallback, paid runner, self-hosted runner, or ChatGPT/OpenAI API is used.

## Operational acceptance

Deployment is not considered complete until all of these are proven:

1. Worker health endpoint returns `ok`.
2. A valid signed test webhook dispatches exactly one Guardian workflow.
3. An invalid signature is rejected with HTTP 401.
4. An event from a non-allowlisted repository is ignored.
5. A scheduled reconciliation dispatches the same audit workflow.
6. The audit reads both repositories and reports exact current refs.
7. A deliberately stale fixture is detected by unit tests.
8. No secret values or private issue/PR text appear in public logs or artifacts.

Until these checks pass, the system is implemented but not yet deployed or continuously monitoring.


## Implementation checkpoint — 2026-12-27

The read-only monitoring foundation is merged into `main`.

- PR #69 merged as `015926761f9127423fb3668a34fb746d39183b8a`: webhook bridge, deterministic audit, tests, and audit workflow.
- PR #71 merged as `94717ee5c0618dd9f1cd888bd102e7f42e683ecc`: public-main push trigger, six-hour reconciliation schedule, and private-only webhook bridge.
- Guardian offline tests passed in runs `52021820068` and `52021991371`.
- Existing PR validation passed in runs `52021820069` and `52021991376`. Android build/test steps were skipped because the diff was infrastructure-only.
- zizmor passed in runs `52021820234` and `52021991415`; Dependency Review passed in runs `52021820048` and `52021991375`.
- No Android source, APK, release, signing material, task approval, live inference, lease, or repository write was changed by these PRs.

**Not yet deployed:** the Cloudflare Worker is present in the repository but has not been deployed. The private-repository webhook has not been configured, and no live cross-repository audit result is claimed.

### Deployment gate

1. Connect the `cloudflare/repository-guardian-worker` directory to a Cloudflare Worker named `humshri-repository-guardian` using Cloudflare's Git integration.
2. Add Worker secrets `GITHUB_WEBHOOK_SECRET` and `GITHUB_DISPATCH_TOKEN`. The latter must be a fine-grained token restricted to `RelictSNG/Humshri-Build` with Contents: write, used only to dispatch the audit workflow.
3. Configure the GitHub webhook on private `RelictSNG/Humshri-GPT` for Push, Pull requests, Issues, Releases, and Workflow runs. Use the Worker URL ending in `/github/webhook` and the same webhook secret.
4. Trigger the Guardian workflow manually once. Verify the health endpoint, signed webhook dispatch, invalid-signature rejection, and the audit report artifact.
5. Keep the remediation/write phase disabled until repeated live read-only audits are clean and the report has been reviewed.

The public audit workflow already has the six-hour schedule and runs after public `main` pushes. Private-repository changes are immediate only after the Worker webhook is deployed and configured; the scheduled audit is the fallback.


## Snapshot and pin semantics — correction

The Guardian distinguishes live refs from recorded snapshots:

- Pipeline and validation request SHAs are the exact approved execution pins and must agree with each other and the README synchronization target. They are not required to equal the moving private `main` ref: validation attests an immutable source commit.
- The approved source commit must be an ancestor of live private `main`. Any commits after that pin are compared through GitHub's commit-comparison API. Only the three explicitly reviewed metadata-only continuity files (`PROJECT_MEMORY/AGENT_AUTONOMY_STATUS.md`, `PROJECT_MEMORY/NEXT_SESSION.md`, and `PROJECT_MEMORY/PLANNER_POST_READ_STRUCTURED_REPAIR_2026-12-28.md`) are currently allowlisted; any other post-pin file change is an execution-source drift error and requires fresh exact-source validation and pin synchronization.
- The README synchronization target describes that approved execution pin and is compared with the request pins. The private agent-status Markdown is historical narrative; it is deliberately not treated as a machine-readable live ref because changing that file changes the private main SHA it would be expected to contain.
- The application baseline is a separate ref. Its request pins and README pin must match the live baseline branch head; it is not the private repository main.
- PROJECT_MEMORY/PROJECT_STATE.json declares freshness.type=point-in-time. Its recorded branch heads and open-PR count are historical observations, not live invariants. The Guardian checks that its timestamp is valid and reports snapshots older than 24 hours as warnings. It does not fail the audit merely because live refs or PR counts changed after the snapshot.
- Audit exit status is non-zero for errors or incomplete evidence. Warning-only reports remain successful while preserving the warning in the JSON and Markdown artifacts.

The previous implementation compared the snapshot's historical refs and PR count directly with live GitHub state, contrary to PROJECT_MEMORY/START_HERE.md. This correction removes those false-positive drift findings without weakening exact-source validation. The status document is excluded from SHA equality checks to avoid a self-referential pin that becomes stale as soon as the document is committed.


## Operational checkpoint — 2026-12-27

### Verified

- PR #76 merged as `deeb740062d3ed9bf293d08029678ab91155fa38`: PROJECT_STATE is treated as a point-in-time snapshot; expired snapshots are warnings; exact execution pins remain strict.
- PR #77 merged as `e6c8a6367d680c2f2c4dc47faa0e7d2fe55661c3`: removed the self-referential private status-file SHA check. Current source identity is governed by the two execution request files and their live-ref equality checks.
- PR #79 merged as `7f5a150ccfb9f71d9fe3e91b5cd17934fdaa7c35`: queue dry-run request now references the exact validation artifact for the current private source.
- Private source `6e3520b776da5a227c5fca61271da9ed26b8a2c4` and application baseline `30ac49c57c9575a587b18b5d167bfddacacdcece` passed public control-plane validation run #49 / ID `52025968415`: 531/531 tests, project-state validator, task-registry validator, workflow checks and actionlint passed. The test container had no network and no secrets.
- Guardian push audit run #19 / ID `52026138870` completed successfully with result **clean**. It observed private main `6e3520b`, public main `7f5a150`, baseline `30ac49c`, and 16 open private PRs.
- Read-only queue dry-run #28 / ID `52026138950` passed against validation run #49 and its exact artifact. It reported that a registry-approved ready task exists. The canonical registry identifies it as HUM-047 / Issue #47, P0, target_build=next.

### Safety boundary

The queue run was a read-only dry run. It did not call a model, acquire or renew a lease, create a candidate, write to either repository, publish a Draft PR, build Android, or create an APK. Live agent activation remains disabled. No activation variables, secrets, Cloudflare account settings, billing settings or payment methods were changed.

### Not yet operationally proven

- The six-hour GitHub Actions reconciliation is configured, but a successful scheduled run has not yet been observed in this checkpoint.
- Cloudflare Worker deployment, health endpoint, signed webhook delivery, invalid-signature rejection and private-repository event dispatch have not been verified. No Guardian run was observed as a result of a private-repository webhook after the private status update.
- Therefore the deterministic Guardian audit is verified on GitHub push-triggered runs, but continuous private-event webhook monitoring is not yet accepted as operational. Do not describe the system as fully deployed 24/7 until the Cloudflare operational acceptance checklist above passes.

No Android source, app build, APK, release, signing material or physical-device acceptance record was changed.


## Latest reconciliation — 2026-12-27

The private repository advanced once more after the prior checkpoint. The new private commit `4bb772e7a06ddce992e3831fbe3e5830a07ca73a` (PR #141) changes only the agent runtime's Planner tool-call diagnostics and corresponding Python tests/documentation; it does not change Android source.

The public execution pins and queue attestation were refreshed and verified:

- Public PR #83 synchronized README, pipeline request and validation request to private main `4bb772e` and baseline `30ac49c`.
- Public control-plane validation run #50 / ID `52026512259` passed against exact private source `4bb772e7a06ddce992e3831fbe3e5830a07ca73a` and baseline `30ac49c57c9575a587b18b5d167bfddacacdcece`: 531/531 tests, project-state and task-registry validation, workflow checks and actionlint passed. The runner was offline and secret-free.
- Guardian run #26 / ID `52026697040` completed with result **clean**; observed private main `4bb772e`, public main `7081a36`, baseline `30ac49c`, and 15 open private PRs.
- Queue read-only dry-run #31 / ID `52026697008` completed successfully against validation run #50 and its exact artifact. It reported `Registry-approved ready task found: true`.
- The canonical task registry and open Issue #47 identify the sole ready P0 task as HUM-047, “restore browser session and prevent black-screen crashes”. Issue #47 is open and carries `agent-task` and `ai-ready` labels; the registry records user approval for HUM-047 as the first P0 task.

This remains a dry-run result only. It did not invoke an LLM, acquire a lease, prepare a candidate, write to GitHub, create a Draft PR, run an Android build or produce an APK. The live agent pipeline remains disabled.

The remaining deployment gate is unchanged: no successful Cloudflare Worker deployment/health check or signed private webhook dispatch has been observed, and no successful scheduled Guardian run has yet been confirmed. GitHub push-triggered Guardian audits and exact-source read-only queue dry-runs are verified; 24/7 private-event monitoring and live agent execution are not.


## Current deployment status — 2026-12-27 (supersedes earlier deployment-gate snapshots)

The earlier statements that the Worker was not deployed are historical checkpoints and are superseded by the live deployment evidence below.

### Verified since deployment

- Production Worker endpoint: `https://humshri-repository-guardian.alexandrgubko.workers.dev`.
- GitHub webhook is active on private `RelictSNG/Humshri-GPT` and targets the Worker `/github/webhook` route.
- A valid signed GitHub ping returned HTTP 200 with `pong`.
- Valid signed private-repository issue events reached the public `repository_dispatch` trigger. Guardian runs #35 and #36 (run IDs `52044080514` and `52044089514`) completed successfully.
- Both event-triggered runs audited private and public repositories and reported `clean` / no drift.
- A push event from a non-default test branch was ignored as designed.
- Inspected logs contained no unmasked token values. This is a targeted inspection, not a claim that every historical artifact has been exhaustively reviewed.

### Automated invalid-signature check

The audit workflow now probes the production Worker before reading repository state. It sends a deliberately invalid SHA-256 signature with a harmless synthetic issue payload and requires both HTTP 401 and JSON field `error: "Invalid signature"`. It uses no credentials and cannot dispatch an event because signature verification fails before payload processing.

This probe runs on each non-PR Guardian audit, including the six-hour scheduled reconciliation. A failed network request, missing Worker secret (HTTP 503), unexpected status, or unexpected response fails the audit job. The first successful workflow run after this change is required before marking the automated check as passed.

### Still pending

- Observe a successful scheduled Guardian run; schedule configuration alone is not acceptance evidence.
- Observe the automated invalid-signature probe passing in a live workflow run.
- Exercise a validly signed event for a non-allowlisted repository. The Worker source enforces the allowlist, but a live HMAC-valid negative test has not yet been observed.
- Rotate the webhook secret because its former value was disclosed in a prior conversation. Rotate it directly in Cloudflare Worker secrets and the matching GitHub webhook configuration; never put the value in GitHub Actions logs, issues, or chat.
- Review the report artifact contents, not only the workflow log and artifact metadata.

The system is deployed and its valid-event path is live, but full operational acceptance remains incomplete until the pending checks above are evidenced. No Android application source, build, APK, release, signing material, or physical-device acceptance record is changed by this operational work.


### Acceptance result — invalid-signature probe passed

- After PR #90 merged as `8786d89286f3ced8262c1e9e8ba016666c18ff6a`, push-triggered Guardian run #36 / ID `52045251364` completed successfully.
- The `Verify deployed Worker rejects invalid signatures` step completed with conclusion `success`; because the step is fail-closed, this confirms the production endpoint returned HTTP 401 and the response JSON contained `error: "Invalid signature"`.
- The audit then completed successfully and reported only the existing expired point-in-time PROJECT_STATE snapshot warning; there were no drift errors.
- Run log: https://github.com/RelictSNG/Humshri-Build/actions/runs/52045251364
- This verifies rejection of an invalid signature. It does not yet verify a validly signed event from a non-allowlisted repository, successful scheduled reconciliation, secret rotation, or artifact-content review.


### Acceptance update — Worker contract tests and report review

- PR #91 merged as `763b251fd0fc825f07ac426b6ef10347653db970`.
- Added dependency-free Node.js tests that import and execute the actual Worker module. All four passed: invalid signature rejected before dispatch; valid HMAC from a non-allowlisted repository ignored without dispatch; allowlisted issue dispatched with sanitized metadata only; missing secret returns HTTP 503.
- Existing Python Guardian suite also passed (6/6). zizmor, dependency review, and workflow checks passed. The Android validation workflow detected that no Android files changed; JDK/SDK setup, Gradle, unit-test, and APK-assembly steps were all skipped.
- PR test run: https://github.com/RelictSNG/Humshri-Build/actions/runs/52045625585
- The report artifact from push audit run `52045474962` (artifact ID `17950282183`) was downloaded and its JSON inspected. It contains schema version 1, exact private/public/baseline refs, 15 open private PRs, and one warning only: `PROJECT_STATE_SNAPSHOT_EXPIRED`. There are no error-severity findings. The report does not contain issue/PR body text or secret values.
- Push audit run `52045474962` completed successfully; the production invalid-signature smoke-test step also passed. Audit result is warning-only, not clean, because the historical PROJECT_STATE snapshot is older than 24 hours.

### Remaining operational acceptance gates

- **Scheduled reconciliation:** still unverified. The only schedule-triggered run currently listed is the earlier skipped run `52013255363`. Cron `17 */6 * * *` corresponds to 03:17, 09:17, 15:17, and 21:17 Minsk time; verify a completed successful schedule-triggered run before acceptance.
- **Webhook secret rotation:** still required because the previous value was exposed in a prior conversation. Rotate the secret in Cloudflare Worker secrets and update the matching GitHub webhook configuration. Never disclose the replacement value in chat, Git, issues, or logs.
- The non-allowlisted-repository check is now proven by a deterministic unit test against the actual Worker handler with a test-only HMAC secret and mocked outbound fetch. It is not a live production-secret negative webhook test.
- The artifact content review is complete for run `52045474962`; it should not be generalized to all historical artifacts.

The Worker source deployed in Cloudflare was not changed by PR #91, so no Worker redeployment was required. No Android source, Android build, APK, release, signing material, or physical-device evidence was changed.


## Guardian checkpoint — 2026-12-28 — README source-pin repair

The latest read-only Guardian audit on public main `f6ba2d922ccfda6ed9ef007591bbcb757f3dee0d` (run [#52185186044](https://github.com/RelictSNG/Humshri-Build/actions/runs/52185186044)) verified the deployed Worker's invalid-signature rejection and read both repositories. Its only error was `PUBLIC_README_PRIVATE_PIN_DRIFT`: README recorded `a8c16635c2712510030a00aaf885d2bf44528e81` while the production pipeline and validation requests were already synchronized to private `main` `900b63c30a3c8774ec26eebd52c4e45406b6e295`. The application baseline remained `30ac49c57c9575a587b18b5d167bfddacacdcece`.

Exact-source validation run [#164](https://github.com/RelictSNG/Humshri-Build/actions/runs/52184921803) completed successfully against private source `900b63c30a3c8774ec26eebd52c4e45406b6e295` and the unchanged application baseline. The pipeline request and control-plane validation request both currently pin that same source SHA. Queue dry-run run [#52185186093](https://github.com/RelictSNG/Humshri-Build/actions/runs/52185186093) passed against that exact source and validation artifact; it found no registry-approved ready task and performed no lease, inference, candidate, review, attestation or publication action.

This PR changes only the public README synchronization SHA to the validated private source revision. No request pin, application baseline, Worker, secret, variable, automation activation gate, Android source, APK, release, signing material, or physical-device record is changed.

The audit still reports `PROJECT_STATE_SNAPSHOT_EXPIRED` as a warning because the private point-in-time snapshot was last observed at `2026-12-26T02:30:24.168Z`. It is intentionally not rewritten here: refreshing that record requires a complete canonical inventory of current private refs, open PRs, workflow attestations, and queue state, followed by the private validator. A partial/manual timestamp edit would create false evidence.

**Completed:** PR [#171](https://github.com/RelictSNG/Humshri-Build/pull/171) merged by squash as `fa3c7382111b4d7408b1f1cfd21aa62689dc156c`. The exact PR head passed Guardian contract tests, Worker webhook contract tests, public PR validation (Android build steps correctly skipped for this documentation-only diff), zizmor, Dependency Review, and Gradle dependency submission. Post-merge push audit [#52185770129](https://github.com/RelictSNG/Humshri-Build/actions/runs/52185770129) completed successfully with result `warnings`: no errors or pin drift; Worker invalid-signature smoke passed; the sole remaining finding is `PROJECT_STATE_SNAPSHOT_EXPIRED` for the historical point-in-time snapshot observed at `2026-12-26T02:30:24.168Z`. Agent pipeline remains fail-closed/disabled. Android work remains paused.


## Guardian checkpoint — 2026-12-28 — private project-state refresh

- Private PR [#193](https://github.com/RelictSNG/Humshri-GPT/pull/193) merged by squash as `925dbcef16c2d902b5a67b6698105cb0dfc2d035`. It refreshes `PROJECT_MEMORY/PROJECT_STATE.json` from live refs/inventory/PRs/task registry and exact workflow evidence; updates the recovery handoff and entry point; and corrects the validator to preserve GitHub API `null` mergeability/protection values as unknown.
- Exact approved Android baseline remains `ci/humshri-0045-baseline` @ `30ac49c57c9575a587b18b5d167bfddacacdcece`; no Android source, build, APK, version, signing, release or physical-device record changed.
- Exact-source public validation for the new private main is pending. The preceding parent-source validation #164 passed 580 tests; it does not attest this new SHA.
- Current state records 270 private branches, 15 open PRs, one registry-ready HUM-047 P0 task, but runtime queue dry-run #79 selected no task while the zero-cost gate was false. Agent pipeline remains disabled.
- Latest Guardian #595 passed on public main by push event. Scheduled acceptance remains pending. No Worker, secret, variable, activation gate or Cloudflare setting changed.


## Guardian checkpoint — 2026-12-28 — PROJECT_STATE refresh validated

- Private PROJECT_STATE refresh PR [#193](https://github.com/RelictSNG/Humshri-GPT/pull/193) merged as `925dbcef16c2d902b5a67b6698105cb0dfc2d035`. Public source-pin synchronization PR [#172](https://github.com/RelictSNG/Humshri-Build/pull/172) merged as `af46e5c1813ea14a611e8a86b24a26cea3d73a97`; exact-source validation run [#165](https://github.com/RelictSNG/Humshri-Build/actions/runs/52187206427) passed 582/582 tests for private source `925dbcef16c2d902b5a67b6698105cb0dfc2d035` and baseline `30ac49c57c9575a587b18b5d167bfddacacdcece`. Artifact `Humshri-Control-Plane-Validation-165`, ID `18005893257`, digest `d0a16386fb0c37f8c8d9b41eeffd43b20ab99848486c0b1f8ea6ac2fdf0f752e`.
- Queue attestation PR [#173](https://github.com/RelictSNG/Humshri-Build/pull/173) merged as `57b277dc2b58b41cdfed082c623b85cd0904b6c5`; read-only queue dry-run [#81](https://github.com/RelictSNG/Humshri-Build/actions/runs/52187513237) completed successfully. It returned `task_ready=false` while `HUMSHRI_ZERO_COST_CONFIRMED=false`; no lease, inference, candidate, review, attestation or publication action was performed.
- Post-merge Guardian audit [#604](https://github.com/RelictSNG/Humshri-Build/actions/runs/52187513246) completed with result **clean** and `No drift detected`. Worker invalid-signature smoke also passed.
- Public PR checks passed: PR validation, workflow security, Dependency Review and Gradle dependency submission. The Android-specific build/test steps were skipped for these documentation/config-only changes; no Android APK was built.
- Agent pipeline and Planner-only request remain disabled. Scheduled Guardian acceptance is still pending; the successful #604 run was event=push, not schedule. No Android source, APK, release, signing material, secrets, variables, Worker deployment or Cloudflare setting changed.


## Guardian checkpoint — 2026-12-28 — approved-source ancestry semantics

The production pipeline intentionally pins the exact validated private source commit `5ba463702ace2dde242ba6f4edd32ef2139e3a7d`, while private `main` advanced to `ab67674db7838ebba03e0dc74a46513bd9253473` through two documentation-only continuity commits. GitHub's commit comparison confirmed that the only post-pin changes were the three allowlisted `PROJECT_MEMORY/*.md` records. Guardian run [#816](https://github.com/RelictSNG/Humshri-Build/actions/runs/52324882720) nevertheless failed because the implementation incorrectly required the approved execution pin to equal live private `main`. This was a false positive in the audit model, not evidence that the execution source was unvalidated.

The repair makes Guardian verify that the pinned source is an ancestor of private `main`, then inspect every post-pin changed path. It accepts only the three explicitly allowlisted documentation continuity files and fails closed for executable or unreviewed changes, missing comparison evidence, malformed pins, or diverged history. Pipeline, validation, and README pins must still agree exactly; the application baseline remains pinned to its live approved branch head. This does not change the production pins, task registry, $0 gate, agent activation variable, secrets, leases, or Android source.
