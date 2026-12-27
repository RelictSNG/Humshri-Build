# Webhook signature diagnostics hardening — 2026-12-27

## Context
GitHub webhook deliveries to the production Guardian Worker returned HTTP 401 `Invalid signature`. The Worker was changed in PR #88 to return operational metadata, but review identified that secret length and outer-whitespace status should not be exposed in an unauthenticated response.

## Change
- Removed secret length, whitespace status, body length, and delivery ID from the public 401 response.
- Added SHA-1 HMAC verification using GitHub's legacy `X-Hub-Signature` header only as a diagnostic cross-check after SHA-256 verification fails.
- The 401 response now returns only one of two bounded diagnostic labels:
  - `sha1_matches_sha256_mismatch`: secret and raw body match the SHA-1 signature; investigate SHA-256 header/verification path.
  - `sha1_does_not_match_sha256_mismatch`: secret and/or raw body do not match; this does not distinguish which one.
- Successful SHA-256 verification and all event/dispatch behavior remain unchanged.

## Files
- `cloudflare/repository-guardian-worker/src/index.js`

## Validation
- Pending PR CI and source review.
- No production Worker deployment has been performed from ChatGPT; no Cloudflare control-plane connection is available.
- Do not claim webhook acceptance until a real GitHub Ping returns HTTP 200 `pong`.

## Safety
- Never print or store either webhook secret or dispatch token.
- Do not modify Android application sources or build APKs during Guardian infrastructure work.

## State
- Base: `main` after PR #88 merge (`ad0b89be56f8ca38b8087089462b489126affbc5`).
- Branch: `fix/guardian-safe-signature-diagnostics`.
- Worker change commit: `b0344016e506327d2bf45da97163651173bfc64a`.
- Pending: inspect diff; run CI; merge if all required checks pass; deploy Worker through Cloudflare; resend GitHub Ping; confirm dispatch behavior.
