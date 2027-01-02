# Scheduler backup and published draft Project reconciliation — 2027-01-02

## Exact repeat and idle behavior

- Prior live end-to-end production [53247663166](https://github.com/RelictSNG/Humshri-Build/actions/runs/53247663166) successful. Independently confirmed private draft remains open, unmerged and the same exact lease head.
- On the automatic Dot wake, reconciled the obsolete offline fixture source pin to the exact production runtime (all 54 intervening commits were agent/runtime/tests/memory only). Fresh isolated [fixture 53248701895](https://github.com/RelictSNG/Humshri-Build/actions/runs/53248701895), artifact `Humshri-Automation-Fixture-217`, confirmed 1020 tests with no failures, network disabled, no secrets mounted, no real model calls or GitHub writes, and no Android build or APK. Private runtime `838394007b5e23172e4bbcea2c74f1d8cc774a9a`.
- [Queue dry run 53248899573](https://github.com/RelictSNG/Humshri-Build/actions/runs/53248899573) on the same runtime and approved baseline: **Registry-approved ready task found: false**. All known registry issue leases independently checked; the two published drafts remain PR_OPEN, other registered issues have no active lease. No model, lease, candidate or publication action performed. Avoid duplicate drafts and product work until authorized.

## Scheduler

- GitHub production schedule remains `7,22,37,52 * * * *` UTC. Public run listing at 04:39 UTC still reported the last `schedule` event at 00:55:34 UTC; 04:07/04:22/04:37 ticks were not observed. The workflow is active; this is not a guarantee of punctual execution.
- Independent scheduled Dot wake has already initiated the isolated fixture and idle dry run without a user command. A recurring 30-minute fallback orchestration monitor was saved, first next run 08:00 UTC+03. It checks exact pins, public active states, canonical task eligibility and private lease identity, and never repeats PR_OPEN, launches unauthorized tasks or dispatches with ambiguous state. With no eligible authorized work it remains idle and silent. A separate Cloudflare Free worker is not deployed; panel requires login. Existing Guardian was not altered.
- The backup is an orchestrator contingency rather than proof that GitHub's native cron delivers every slot. Continue verifying live recurring wakes, and keep confidential tokens and zero-cost gates intact.

## Project publication status

- Verified the missing post-publication Project transition: the prior pipeline finished after publication and the ledger retained a Ready observation. New separate, one-shot trusted reconciliation verifies exact private PR_OPEN lease, successful reviewed pipeline definition and historical request, current issue identity, draft head/base and patch/test/review evidence markers, and exact Project schema/pointer. It acts only on Ready; non-ready human states are preserved and open draft marked Done/Release is blocked. No product source/lease/PR merge capability is invoked.
- [Read-only observation 53249333660](https://github.com/RelictSNG/Humshri-Build/actions/runs/53249333660): one verified published draft still Ready, would_move=1, writes=0.
- [Guarded apply 53249471335](https://github.com/RelictSNG/Humshri-Build/actions/runs/53249471335): success, moved=1, ledger_writes=1. Verified exact Project readback and private CAS ledger readback; both project ledger entries now record Testing. The actual draft PR remains open and unmerged. No Android code, app merge, physical acceptance or production dispatch.
- One-shot request disabled again. The separate reconciler is available for future verified drafts through the reserve orchestrator. No changes to the already attested production workflow definition or private runtime.
