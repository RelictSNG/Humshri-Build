# Public execution source synchronization — checkpoint

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
Branch: ci/unify-private-source-sha-20261226
Base public main: 4dd61639ddcf4bcdabfad67a1cb03cf345449cf1
Private PR #132 merged into private main as `8a27438c7fbc726e53c196ad3f70ba1f76e2e4c0`.
Pinned private source target: 8a27438c7fbc726e53c196ad3f70ba1f76e2e4c0
Application baseline: ci/humshri-0045-baseline @ 4712bbd80acf6c15416ff328376a3b089053d78e

## Changes in this PR
- public-agent-pipeline-request.json: source_sha updated from 78dfb6fa... to 8a27438c...
- control-plane-validation-request.json: expected_sha updated to 2e3dfc73... and request ID advanced to ...-03. The path change triggers exact-source control-plane validation after merge.
- automation-fixture-request.json: private_source_sha updated from a83db875... to 2e3dfc73...
- README.md: documents private source/public execution responsibilities, exact SHA contract, unchanged app baseline and all three fail-closed activation variables.

## Deliberately deferred
- public-queue-dry-run-request.json is not changed in this PR. It must reference the new successful control-plane validation run ID, workflow commit SHA and artifact name. Those values do not exist until the request above is merged and its workflow completes successfully.
- A follow-up PR will update the queue request and add a contract test asserting all four source pins match.

## Validation expected after merge
- Control-plane validation must check out exact private source 2e3dfc73... and baseline 4712bbd80...
- Offline fixture must test exact private source 2e3dfc73... .
- Only after a successful validation artifact exists may queue dry-run be pinned to it.
- Public PR checks validate this configuration; no live agent execution is triggered by these changes.
- Three agent activation variables remain untouched. No secrets, app source, baseline, APK, or release changed.

## Safety
$0 policy preserved. No private GitHub Actions use, paid API, paid runner, self-hosted runner, Android build, or physical-device claim.
