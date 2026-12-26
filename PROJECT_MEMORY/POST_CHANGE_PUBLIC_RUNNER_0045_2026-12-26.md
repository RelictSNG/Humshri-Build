# Post-change checkpoint — public Actions executor pinned to approved 0.002.0045

Date: 2026-12-26
Repository: RelictSNG/Humshri-Build
PR: #37 — https://github.com/RelictSNG/Humshri-Build/pull/37
Branch: maintenance/approved-0045-public-runner
Current branch HEAD: fb1d156fd14a1370c83825b1b776713cf5beb8cc
Base main SHA: ea865aaac9a6845c0b6547b9f87fb3517436be42
Private repo: RelictSNG/Humshri-GPT
Approved app source SHA: aea61f5d61b2e5fa31124a5bad7102141b0ff166
Approved app version: 0.002.0045 / versionCode 48

## Implemented in PR #37
- public-build.yml now triggers only by workflow_dispatch; automatic push-triggered builds were removed.
- Added source_sha input, defaulting to the exact approved 0045 Android source anchor.
- Input is validated as a 40-character lowercase commit SHA before private checkout.
- Private source checkout uses HUMSHRI_SOURCE_READ_TOKEN, persist-credentials=false.
- Added explicit post-checkout git SHA equality assertion before allowlisted sync.
- Existing allowlisted sync, security/syntax checks, Gradle tests/build, stable test signing, emulator smoke, and Humshri.apk artifact are preserved.
- No app source or version changed; no build was dispatched.

## Validation evidence
- Initial PR revision 7174e0c7a0988955f2219d3c7e0e7ce1f6f1a2ab: Android PR contract/YAML/helper tests passed; log showed 2/2 Python helper tests, all 9 workflow YAML files parsed, smoke wrapper contract passed.
- Dependency Review passed on that initial revision.
- After adding explicit checkout SHA equality guard, branch advanced to fb1d156fd14a1370c83825b1b776713cf5beb8cc. New PR checks are queued; must wait for checks on this exact latest SHA before considering merge.
- The workflow was not dispatched, so no APK was built or uploaded.

## Scope and limitations
- Public runner is the intended sole CI/build executor; private repo Actions are no longer a dependency for build execution.
- Private token remains read-only. This PR does not yet enable issue-to-branch/PR writeback in private repo.
- Public PR checks validate workflow contracts; they do not prove the workflow_dispatch build itself until exact 0045 is dispatched after merge.
- No billing settings changed; no paid services or runners introduced.
- Canonical task registry and HUMSHRI_ZERO_COST_CONFIRMED gate unchanged; no autonomous task execution enabled.

## Next gates
1. Wait for all required checks on exact head fb1d156fd14a1370c83825b1b776713cf5beb8cc.
2. Review zizmor findings and confirm the workflow remains restricted to workflow_dispatch from trusted main.
3. Merge only after all checks pass.
4. Dispatch public build with exact source SHA aea61f5d61b2e5fa31124a5bad7102141b0ff166; verify source SHA, 0045 version/code, tests, emulator install/launch, APK SHA256 and artifact.
5. Separately design least-privilege private writeback token and guarded agent PR creation; do not activate without a safe secret/access arrangement.

## Merge confirmation and exact remaining action (2026-12-26)
- PR #37 was marked ready after all four required checks passed on exact head `62eecd880526fd81c6584371360955c8cfe8056b`.
- PR #37 merged by squash as public main commit `8566113616f15fc6477285e591a1f123b1ffd247`.
- Verified live: PR is closed/merged and main points to the merge commit. The merged workflow is `workflow_dispatch` only and defaults to private source SHA `aea61f5d61b2e5fa31124a5bad7102141b0ff166`.
- The available GitHub connector supports reading workflow runs and rerunning jobs, but does not expose a workflow_dispatch action. The workflow dispatch API is a POST and the available fetch connector is GET-only. Therefore no dispatch was fabricated or claimed.
- To run the exact 0045 build, a user with GitHub Actions access must open Actions → Humshri public test build → Run workflow, keep branch `main`, and use source_sha `aea61f5d61b2e5fa31124a5bad7102141b0ff166`. No app build has yet run after this merge.
- Once run exists, inspect run/job logs, verify the checked-out SHA, Gradle tests, emulator install/launch report, APK SHA256 and artifact contents before considering it a usable build.
