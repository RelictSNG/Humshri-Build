# Infrastructure Developer Trusted-Host Sandbox — Implementation Plan

> **For agentic workers:** Execute this plan task-by-task. Keep the public host code separate from private source code; never run private source modules outside the sandbox.

**Goal:** Add a testable trusted-host orchestration boundary that executes the private Infrastructure Developer worker in a bounded networkless container, keeps credentials on the host, and stores proposals only through an injected private sink.

**Architecture:** The public Build repository owns the trusted host adapter. It passes a bounded JSON envelope to the private worker inside Docker with `--network none`, read-only source mount, no secrets, and OS resource limits. The host alone performs provider inference and calls a private sink after identity revalidation. This first increment implements the orchestration contract and deterministic tests only; it does not enable inference or configure a real sink.

**Tech Stack:** Python 3.12, standard library, Docker CLI, GitHub Actions.

**Spec:** Humshri-GPT Issue #271 and `PROJECT_MEMORY/INFRASTRUCTURE_DEVELOPER_DESIGN.md`.

## Global Constraints

- Strict $0; no paid services, paid fallback, billing changes, or new paid resources.
- Full application pipeline remains `execute=false`.
- No live inference, lease, private write, Reviewer, Attestor, Publisher, Android build, APK, or device action.
- Private source code executes only in a read-only, networkless sandbox.
- Sandbox receives no GitHub, Cloudflare, runner, or other credentials; no GitHub env files or Docker socket are mounted.
- One task, one bounded inference callback, no retries/fallback; proposal is unapplied.
- Private proposal content must never enter public logs or artifacts.
- Missing sink or failed freshness check is a hard stop before persistence.

## Review Focus

- Sandbox process receives no host secrets or writable source mount.
- Docker arguments enforce network isolation, read-only root/source, no capabilities, no-new-privileges, PID/CPU/memory/time bounds.
- Malformed, duplicate-key, oversized, truncated, or wrong-phase JSON fails closed.
- Host revalidates exact task identity after inference and before sink.
- Sink is never called for stale, invalid, or non-proposal results.
- Failure and timeout paths do not retry inference or expose private source/patch content.

---

### Task 1: Trusted host orchestration contract

**Files:**
- Create: `tools/ci/infrastructure_developer_host.py`
- Create: `tools/ci/tests/test_infrastructure_developer_host.py`
- Modify: `.github/workflows/infrastructure-developer-offline-tests.yml`
- Modify: `tools/ci/infrastructure-developer-test-request.json` only for a one-shot offline test trigger, then reset it.

**Interfaces:**
- `run_sandbox_phase(source_dir, envelope, *, image, runner=subprocess.run)` invokes only the Docker CLI with a strict allowlisted command and returns one strict JSON result.
- `run_proposal_pipeline(task, plan, files, *, sandbox, infer, revalidate, store)` runs request phase → exactly one injected inference → response phase → freshness revalidation → private sink. It never logs or persists proposal content itself.
- `run_proposal_pipeline` returns only a sanitized receipt/status; the sink owns private persistence.

- [ ] Write tests first for Docker hardening arguments, no secret forwarding, bounded stdin/stdout, strict JSON parsing, one inference call, revalidation order, no sink on stale/invalid response, and no retry.
- [ ] Run tests and confirm they fail for the expected missing module/API.
- [ ] Implement the minimal host adapter and orchestration contract.
- [ ] Run the complete new host test module.
- [ ] Extend the existing public offline workflow to run the public host tests and existing private Developer/sandbox tests against exact private SHA `7e6b710acbf388dfbd790a03318283f541cd780c`.
- [ ] Trigger the offline workflow once, inspect the terminal run and sanitized logs, then reset the request to disabled.
- [ ] Open a draft PR; do not merge without required checks.

## Explicitly deferred

- Wiring a real GitHub issue/source reader, Workers AI transport, or private proposal sink.
- A live Developer invocation or any inference.
- Reviewer, Attestor, Publisher, candidate application, lease, branch/PR publication by an agent.
- Changes to private application Developer allowlists, Android/Kotlin/Gradle files, task registry/baseline, credentials, billing, or activation variables.

**Expected outcome:** A verified, reusable orchestration boundary with fake adapters and exact offline tests. A real Developer workflow remains disabled until source/plan transport and a private sink are independently implemented and reviewed.
