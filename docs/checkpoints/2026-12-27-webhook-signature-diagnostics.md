# Webhook signature diagnostics checkpoint — 2026-12-27

## Scope
Infrastructure-only change in `cloudflare/repository-guardian-worker/src/index.js`. No Android source, build, APK, or device testing.

## Confirmed state before change
- GitHub webhook deliveries reach the Cloudflare Worker endpoint.
- Delivery `f8fe76ae-0189-11f2-86db-eac55fc9d0c2` is a `ping` event and includes a syntactically valid `X-Hub-Signature-256`.
- The Worker returned HTTP 401 `Invalid signature`.
- Existing Worker code reads the raw request body and computes HMAC-SHA256 using `env.GITHUB_WEBHOOK_SECRET`; no clear algorithm defect was found by source inspection.
- Cloudflare Runtime Secret value cannot be read through the available GitHub connection.

## Change
- Return HTTP 503 when the webhook secret binding is missing or empty.
- Return HTTP 400 when the SHA-256 signature header is missing or malformed.
- On an HMAC mismatch, return limited metadata: secret character count, whether outer whitespace exists, body byte count, and delivery ID.
- Never return the secret, secret digest, or webhook body.
- Successful signature handling and downstream event filtering/dispatch remain unchanged.

## Rationale
Distinguish a missing binding or malformed input from a genuine HMAC mismatch, and detect accidental whitespace around the configured secret without rotating credentials speculatively.

## Validation
- Source fetched back from the PR branch and manually reviewed.
- PR #88 opened against `main`.
- GitHub checks were still queued/in progress at checkpoint time; no merge or deployment claimed.
- Runtime behavior remains unverified until the Worker is deployed and the same GitHub delivery is retried.

## Recovery
- Branch: `fix/guardian-webhook-signature-diagnostics`
- Commit containing Worker change: `7573ed3fb3f38e81acefee44e22ed8e177822e85`
- PR: https://github.com/RelictSNG/Humshri-Build/pull/88
- Base at branch creation: `8215b670289a694b700e28894202ff97f813ff85`

## Pending
1. Wait for required PR checks and review their results.
2. Merge only if checks pass and diff remains limited to diagnostics.
3. Deploy the Worker from the merged source.
4. Retry the existing GitHub ping delivery and inspect the diagnostic response.
5. Correct the actual configuration or verifier issue based on that evidence; remove temporary diagnostic metadata once resolved.

## Constraints
- Do not change Android application code or produce APKs while Guardian infrastructure work is active.
- Do not expose or log any secret values.
- Do not rotate webhook credentials without evidence.
