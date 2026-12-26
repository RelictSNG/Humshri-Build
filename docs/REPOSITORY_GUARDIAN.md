# Humshri Repository Guardian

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
