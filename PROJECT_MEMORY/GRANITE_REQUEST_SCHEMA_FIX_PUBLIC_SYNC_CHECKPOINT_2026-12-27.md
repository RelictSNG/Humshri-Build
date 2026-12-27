# Granite 4.0 H Micro schema fix — public sync checkpoint — 2026-12-27

## Root cause and correction
- Planner-only no-write Run #31 failed with HTTP 400 / Cloudflare code 5006.
- The second Planner request serialised the assistant tool-call turn with `content: null`.
- Cloudflare Granite requires `messages[].content` to be a string. OpenAI permits null for assistant tool-call turns, but Cloudflare's validator does not.
- Confirmed by Granite's model documentation and an independent minimal replay report where changing only `null` to `""` changed the result from HTTP 400 to HTTP 200.
- Fix: coordinator now emits `content: ""`; transport validation rejects null before network I/O; tests cover both conditions.

## Private source
- PR #160: https://github.com/RelictSNG/Humshri-GPT/pull/160
- Merged private main commit: `8e143dce073b3f6362e34af6631bbe0d014c63a8`.
- Private checkpoint: `PROJECT_MEMORY/GRANITE_REQUEST_SCHEMA_FIX_2026-12-27.md`.

## Exact-source validation
- Run #97: https://github.com/RelictSNG/Humshri-Build/actions/runs/52130859017
- Exact private source SHA verified: `8e143dce073b3f6362e34af6631bbe0d014c63a8`.
- Application baseline SHA verified: `30ac49c57c9575a587b18b5d167bfddacacdcece`.
- 551 Python tests passed.
- Project-state validation passed.
- Network disabled; no secrets mounted.
- No Android build, no model inference, no lease, no Developer/Reviewer, no candidate or publication.

## Public source pin synchronization
Updated to the merged private SHA:
- `tools/ci/control-plane-validation-request.json`
- `tools/ci/public-agent-pipeline-request.json`
- `tools/ci/planner-only-preflight-request.json` (remains `enabled: false`)
- `.github/workflows/manual-agent-no-write-preflight.yml`
- `README.md`

Guardian initially detected stale source references in the agent-pipeline pin and README. Those references were synchronized. Latest Guardian run #271 passed:
- https://github.com/RelictSNG/Humshri-Build/actions/runs/52131050795

Latest workflow checks for the synchronization commit:
- Guardian: success.
- zizmor: success.
- Scorecard: success.
- Gradle dependency submission: success (dependency metadata only; no Android build).

## Current authorization boundary
- Previous one-shot Planner request is consumed and disabled.
- Updated Planner-only request remains disabled.
- No new inference has been dispatched.
- A new explicit one-shot user authorization is required before re-arming and launching Planner.
- Full agent pipeline remains disabled.

## Final checkpoint verification
- Latest public main after this checkpoint update: `581215b7cc68fc42aca0a7329e04bf55b725c911`.
- Guardian run #273: success — https://github.com/RelictSNG/Humshri-Build/actions/runs/52131332385
- zizmor run #560: success — https://github.com/RelictSNG/Humshri-Build/actions/runs/52131332279
- Scorecard run #272: success — https://github.com/RelictSNG/Humshri-Build/actions/runs/52131332325
- Gradle dependency submission run #942: success — https://github.com/RelictSNG/Humshri-Build/actions/runs/52131331032
