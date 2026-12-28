# Offline automation fixture acceptance evidence — 2026-12-28

## Verified run

- Workflow: Humshri offline automation lifecycle fixture.
- Run: `52262041749`, attempt 1, workflow commit `315fb514cdbe31f7155ed7aa1136a762137632a9`.
- Fixture artifact: `Humshri-Automation-Fixture-50`, artifact ID `18035284593`.
- Exact private source: `dad9ab7575d21c71d4ce9c8ed4ee8ac90617b304`.
- Result: `success`; 594 tests, zero failures.
- Private test log SHA-256: `ebb25c2f49c2ae4da66c44bfc07fd351c7e6dbddcd9777c43c680eecbb38b869`.
- Network disabled; secrets not mounted; real model calls false; real GitHub writes false; simulated Draft PR only; Android build false; APK false.
- The fixture request was refreshed by PR #256 to the exact private main SHA. Its comparison base is `a5dadf2ce87e2075c0dd9e0732d0afb9c5d18f3e`; the exact diff contains only two documentation/checkpoint files and the Android smoke classifier returned false.

## Security checks on the fixture update

- PR validation run `52261939279`: success.
- Dependency Review `52261939295`: success.
- Zizmor `52261939313`: success.
- Post-merge Repository Guardian `52262041819`: success.
- Post-merge Zizmor `52262041856`: success.
- Post-merge OpenSSF Scorecard `52262041870`: success.

## Planner gate status

- User authorized one Planner-only no-write attempt and confirmed the zero-cost Cloudflare Workers Free condition in chat.
- The repository variable `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED` was previously unconfirmed/unset. The successful fixture result is now available for owner acceptance.
- The connected GitHub actions do not expose a repository-variable update or `workflow_dispatch` action. Do not infer acceptance from the test passing or silently change the gate. The owner must explicitly accept the fixture and set `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true` in repository Actions variables.
- The workflow also requires `HUMSHRI_ZERO_COST_CONFIRMED=true`; its current repository-variable value cannot be read through the available GitHub connector.
- Planner request remains `enabled=false`. No Planner inference, lease recovery, Developer, Reviewer, candidate, attestation, publication, Android build, APK, emulator or physical-device action occurred.
- After the owner gate is accepted, use the one-shot Planner-only no-write preflight on exact private main `dad9ab7575d21c71d4ce9c8ed4ee8ac90617b304`. Do not enable the full agent pipeline.


## Exact-current-main refresh — 2026-12-28

The previous attestation was tied to an older private source SHA. The fixture was rerun against the exact current Planner source before treating the acceptance evidence as current.

- Refresh PR: #312, merged as public workflow commit `7e026b6b1b3ca032f74aa1a17d49894beaf62dc6`.
- Fixture run: #60 / `52363408770`, success.
- Exact private source: `261d4338a55ba6afe287758a2c2e8c16daca23b4`.
- Exact public workflow SHA: `7e026b6b1b3ca032f74aa1a17d49894beaf62dc6`.
- Exact diff base: `dad9ab7575d21c71d4ce9c8ed4ee8ac90617b304`; source diff contains only automation/control-plane files. Android smoke classifier returned false.
- Fixture attestation artifact: `Humshri-Automation-Fixture-60`, ID `18078896360`, digest `sha256:f0eb4c7ba23875d880727040c15e0d0d247596aff866191954a26e8699a56789`.
- Attestation contents independently inspected: `result=success`, `exit_code=0`, `test_count=606`, no failed tests or failure types, private log SHA-256 `6ae1c5ba386fbc3844f54b0e547029abc71894588114a691402e03675070de1b`.
- Isolation: `network_disabled=true`, `secrets_mounted=false`, `real_model_calls=false`, `real_github_writes=false`, `simulated_draft_pr=true`, `android_build_invoked=false`, `apk_created=false`.
- Source identity, fake adapter and fixture module inventory checks passed; no APK/AAB/DEX binary was present.
- PR checks: validation #542 / `52363381736`, Dependency Review #542 / `52363381847`, Zizmor #1113 / `52363381852` all succeeded.
- Post-merge checks: Guardian #941 / `52363408698`, Zizmor #1114 / `52363408767`, Scorecard #590 / `52363408837` all succeeded.

Technical review: **TECHNICAL_FIXTURE_ACCEPTANCE=PASS** for private source `261d4338a55ba6afe287758a2c2e8c16daca23b4` and public workflow `7e026b6b1b3ca032f74aa1a17d49894beaf62dc6`.

This technical acceptance does not itself change repository variables or activate live agents. The Planner-only workflow separately requires `HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED=true`; the full pipeline gate `HUMSHRI_AGENT_PIPELINE_ENABLED` must remain false. The one-shot Planner request remains disabled until the fixture-acceptance variable is explicitly authorized and set. The cost gate is confirmed by the user's Cloudflare Workers Free confirmation; the public preflight job condition also passed on run #108 while the Planner request was disabled.
