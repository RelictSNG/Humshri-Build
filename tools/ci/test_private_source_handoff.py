"""Trusted-host integration harness for the exact private sandbox worker.

The private checkout is read as Git objects only. Its source is staged into a
minimal directory and executed only by the pinned networkless Docker worker.
Agent responses are static synthetic fixtures; the orchestrator has no sink adapter.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.ci.infrastructure_developer_host import (
    run_synthetic_infrastructure_dry_run, run_candidate_test_suite,
    run_infrastructure_reviewer_gate, run_checked_out_source_pipeline, run_sandbox_phase,
    _read_pinned_git_blob, _git_blob_sha, _stage_source_snapshot,
)

IMAGE = "python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def run_synthetic_planner(private_root, task):
    # Execute the real private Planner module in an isolated interpreter. Its
    # read-only source executor is replaced with a fixture that reads only the
    # exact pinned Git blobs; its model response is deterministic and synthetic.
    script = r"""
import hashlib
import json
import subprocess
from types import SimpleNamespace
import tools.agent_runtime.infrastructure_planner as planner

payload = json.loads(__import__("sys").stdin.read())
task = payload["task"]
source_sha = task["source_sha"]
class FixtureExecutor:
    def __init__(self, fetch_response, *, repository, pinned_commit_sha, domain):
        if repository != "RelictSNG/Humshri-GPT" or pinned_commit_sha != source_sha or domain != "infrastructure":
            raise RuntimeError("planner fixture identity mismatch")
    def read_files_excerpt(self, paths, *, excerpt_terms):
        rows = []
        for path in paths:
            raw = subprocess.run(
                ["git", "show", f"{source_sha}:{path}"],
                capture_output=True, check=True, timeout=10,
            ).stdout
            blob = subprocess.run(
                ["git", "rev-parse", f"{source_sha}:{path}"],
                capture_output=True, check=True, timeout=10,
            ).stdout.decode("ascii").strip()
            rows.append({
                "path": path, "commit_sha": source_sha, "blob_sha": blob,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "content": raw.decode("utf-8"),
            })
        return {"ok": True, "result": {"files": rows}}

planner.ReadOnlyToolExecutor = FixtureExecutor
model_plan = {
    "block_reason_code": "none",
    "domain": "infrastructure",
    "issue_number": task["issue_number"],
    "source_sha": source_sha,
    "decision": "READY",
    "scope_paths": task["scope_paths"],
    "source_paths": task["source_paths"],
    "summary": "Validate the synthetic private-source handoff through Reviewer and Draft Publisher.",
}
model = SimpleNamespace(
    generate=lambda messages: SimpleNamespace(
        response=json.dumps(model_plan, ensure_ascii=False, separators=(",", ":")),
        tool_calls=(), usage=None,
    )
)
try:
    result = planner.plan_infrastructure_task(
        task, fetch_response=lambda _path: None, model=model,
    )
    output = {"ok": True, "plan": result}
except Exception as exc:
    safe_types = {
        "InfrastructureTaskError": "infra_planner_contract_rejected",
        "ToolExecutionError": "infra_planner_source_read_rejected",
        "ModuleNotFoundError": "infra_planner_import_failed",
        "ImportError": "infra_planner_import_failed",
        "RuntimeError": "infra_planner_fixture_runtime",
        "ValueError": "infra_planner_value_invalid",
        "AssertionError": "infra_planner_fixture_assertion",
    }
    code = getattr(exc, "safe_diagnostic_code", None)
    if not isinstance(code, str) or not __import__("re").fullmatch(r"infra_[a-z0-9_]{1,48}", code):
        code = safe_types.get(type(exc).__name__, "infra_planner_fixture_rejected")
    output = {"ok": False, "diagnostic_code": code}
print(json.dumps(output, sort_keys=True, separators=(",", ":")))
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        input=json.dumps({"task": task}, ensure_ascii=False, separators=(",", ":")),
        text=True, capture_output=True, timeout=30, cwd=private_root,
        env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if len(completed.stdout.splitlines()) != 1:
        raise SystemExit("synthetic infrastructure Planner returned invalid output")
    try:
        envelope = json.loads(completed.stdout)
    except (ValueError, TypeError):
        raise SystemExit("synthetic infrastructure Planner returned invalid output")
    if completed.returncode != 0 or not isinstance(envelope, dict) or envelope.get("ok") is not True:
        code = envelope.get("diagnostic_code", "infra_planner_fixture_rejected") if isinstance(envelope, dict) else "infra_planner_fixture_rejected"
        if not isinstance(code, str) or not code.startswith("infra_") or len(code) > 64:
            code = "infra_planner_fixture_rejected"
        raise SystemExit("synthetic infrastructure Planner rejected fixture (" + code + ")")
    plan = envelope.get("plan")
    if (not isinstance(plan, dict) or plan.get("decision") != "READY"
            or plan.get("source_sha") != task.get("source_sha")
            or plan.get("issue_number") != task.get("issue_number")):
        raise SystemExit("synthetic infrastructure Planner result did not bind to the task")
    return plan


def main():
    private_root = Path(os.environ["HUMSHRI_PRIVATE_SOURCE_PATH"]).resolve()
    source_sha = subprocess.run(
        ["git", "-C", str(private_root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, check=True, timeout=10,
    ).stdout.decode("ascii").strip()
    if len(source_sha) != 40:
        raise SystemExit("private source commit identity invalid")

    issue_number = 90001
    updated_at = "2026-12-31T00:00:00Z"
    scope_paths = ["tests/agent_runtime/fixtures/infrastructure_host_handoff_sample.py"]
    source_paths = [
        "tools/agent_runtime/infrastructure_task.py",
    ]
    acceptance_criteria = [
        "Candidate snapshot is bound to the approved fixture path and fixed test registry.",
        "Physical POCO verification remains an external gate.",
    ]
    external_gate_ids = ["physical_device_test"]
    identity = {
        "domain": "infrastructure",
        "repository": "RelictSNG/Humshri-GPT",
        "issue_number": issue_number,
        "updated_at": updated_at,
        "source_sha": source_sha,
        "scope_paths": sorted(scope_paths),
        "source_paths": sorted(source_paths),
        "schema_version": 2,
        "acceptance_criteria": acceptance_criteria,
        "external_gate_ids": external_gate_ids,
    }
    task_fingerprint = hashlib.sha256(canonical(identity)).hexdigest()
    task = {
        "repository": "RelictSNG/Humshri-GPT",
        "issue_number": issue_number,
        "state": "open",
        "labels": ["documentation", "github_actions"],
        "source_url": f"https://github.com/RelictSNG/Humshri-GPT/issues/{issue_number}",
        "updated_at": updated_at,
        "title": "[INFRA-PLANNER] Synthetic private-source handoff",
        "body": "Offline integration fixture; no real task or authorization.",
        "source_sha": source_sha,
        "scope_paths": scope_paths,
        "source_paths": source_paths,
        "domain": "infrastructure",
        "schema_version": 2,
        "acceptance_criteria": acceptance_criteria,
        "external_gate_ids": external_gate_ids,
    }
    plan = run_synthetic_planner(private_root, task)
    if plan.get("task_fingerprint") != task_fingerprint:
        raise SystemExit("Planner did not preserve the canonical task fingerprint")

    reviewer_fixture = json.dumps({
        "verdict": "APPROVE", "scope_ok": True, "security_review": "PASS",
        "criterion_coverage": [
            {"criterion_index": 0, "criterion": acceptance_criteria[0], "disposition": "implemented_and_tested", "evidence": ["path:tests/agent_runtime/fixtures/infrastructure_host_handoff_sample.py", "test:infra-reviewer-contract-v1"]},
            {"criterion_index": 1, "criterion": acceptance_criteria[1], "disposition": "pending_external_gate", "evidence": ["gate:physical_device_test"]},
        ],
        "findings": [], "rationale": "Synthetic Reviewer approval; no live model call.",
    }, ensure_ascii=False, separators=(",", ":"))
    developer_fixture = [{"name": "submit_edits", "arguments": {"edits": [{"file_id": "write_01", "old_text": "VALUE = 1", "new_text": "VALUE = 2"}]}}]
    result = run_synthetic_infrastructure_dry_run(
        task, plan, private_root, source_sha, image=IMAGE,
        developer_tool_calls=developer_fixture, reviewer_response=reviewer_fixture,
        workflow_run_id="777001", workflow_run_attempt=1, job_id="888001",
    )
    if (result.get("status") != "synthetic_dry_run_ready" or result.get("storage_writes") != 0
            or result.get("live_model_requests") != 0 or result.get("lease_acquisitions") != 0
            or result.get("github_writes") != 0 or result.get("task_acceptance_complete") is not False
            or result.get("pending_external_gate_ids") != external_gate_ids):
        raise SystemExit("synthetic dry-run orchestration invariants failed")

    # Exercise the fixed candidate test registry against real source bytes from
    # the exact private commit. This is a no-op candidate snapshot, not a
    # Developer patch; it proves the test runner can reconstruct and execute
    # the private Reviewer contract suite without exposing its logs.
    test_paths = sorted([
        "tools/agent_runtime/infrastructure_reviewer_contract.py",
        "tests/agent_runtime/test_infrastructure_reviewer_contract.py",
    ])
    candidate_files = []
    candidate_manifest = []
    for path in test_paths:
        raw = subprocess.run(
            ["git", "-C", str(private_root), "show", f"{source_sha}:{path}"],
            capture_output=True, check=True, timeout=10,
        ).stdout
        content = raw.decode("utf-8")
        row = {
            "path": path, "content": content, "size": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        candidate_files.append(row)
        candidate_manifest.append({key: row[key] for key in ("path", "size", "sha256")})
    candidate_digest = hashlib.sha256(canonical(candidate_manifest)).hexdigest()
    candidate_test_result = run_candidate_test_suite(
        private_root, source_sha, candidate_files, candidate_digest,
        registry_id="infra-reviewer-contract-v1", image=IMAGE,
    )
    if candidate_test_result.get("tests_run") != 25:
        raise SystemExit("candidate Reviewer contract suite returned an unexpected test count (expected 24)")

    # Run the production host pipeline with a synthetic Developer edit whose
    # candidate path selects the issue-intake registry. The exact test evidence
    # must flow through Reviewer, Attestor and Draft Publisher.
    intake_scope = sorted([
        "tests/agent_runtime/test_infrastructure_issue_intake.py",
        "tools/agent_runtime/infrastructure_issue_intake.py",
    ])
    intake_sources = sorted([
        "tools/agent_protocol/github_api_collector.py",
        "tools/agent_runtime/github_issue_intake.py",
        "tools/agent_runtime/infrastructure_task.py",
        "tools/agent_runtime/secret_scanner.py",
    ])
    intake_criteria = [
        "Infrastructure issue intake rejects malformed, oversized and duplicate-key manifests.",
        "Physical POCO verification remains an external gate.",
    ]
    intake_gates = ["physical_device_test"]
    intake_updated_at = "2026-12-31T23:59:00Z"
    intake_identity = {
        "domain": "infrastructure",
        "repository": "RelictSNG/Humshri-GPT",
        "issue_number": 90003,
        "updated_at": intake_updated_at,
        "source_sha": source_sha,
        "scope_paths": intake_scope,
        "source_paths": intake_sources,
        "schema_version": 2,
        "acceptance_criteria": intake_criteria,
        "external_gate_ids": intake_gates,
    }
    intake_fingerprint = hashlib.sha256(json.dumps(
        intake_identity, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()
    intake_task = {
        "domain": "infrastructure",
        "repository": "RelictSNG/Humshri-GPT",
        "issue_number": 90003,
        "state": "open",
        "labels": ["documentation", "github_actions"],
        "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/90003",
        "updated_at": intake_updated_at,
        "title": "[INFRA-PLANNER] Synthetic issue-intake validation",
        "body": "Synthetic integration fixture; no real issue or repository write.",
        "source_sha": source_sha,
        "scope_paths": intake_scope,
        "source_paths": intake_sources,
        "schema_version": 2,
        "acceptance_criteria": intake_criteria,
        "external_gate_ids": intake_gates,
    }
    intake_plan = {
        "domain": "infrastructure",
        "issue_number": 90003,
        "source_sha": source_sha,
        "decision": "READY",
        "scope_paths": intake_scope,
        "source_paths": intake_sources,
        "task_fingerprint": intake_fingerprint,
        "summary": "Validate the bounded issue-intake and GitHub collector contract.",
        "block_reason_code": "none",
        "schema_version": 2,
        "acceptance_criteria": intake_criteria,
        "external_gate_ids": intake_gates,
    }
    observed_intake_evidence = {}
    intake_store_calls = []

    def intake_developer_infer(request):
        return {
            "schema_version": 1,
            "request_sha256": request["request_sha256"],
            "tool_calls": [{
                "name": "submit_edits",
                "arguments": {
                    "edits": [{
                        "file_id": "write_01",
                        "old_text": '"""Offline tests for the infrastructure-only GitHub queue reader."""',
                        "new_text": '"""Offline tests for the infrastructure-only GitHub queue reader (synthetic candidate)."""',
                    }],
                },
            }],
        }

    def intake_reviewer_infer(envelope):
        observed_intake_evidence.update(envelope["test_evidence"])
        raw_review = {
            "verdict": "APPROVE", "scope_ok": True, "security_review": "PASS",
            "criterion_coverage": [
                {
                    "criterion_index": 0, "criterion": intake_criteria[0],
                    "disposition": "implemented_and_tested",
                    "evidence": [
                        "path:tests/agent_runtime/test_infrastructure_issue_intake.py",
                        "test:infra-issue-intake-v1",
                    ],
                },
                {
                    "criterion_index": 1, "criterion": intake_criteria[1],
                    "disposition": "pending_external_gate",
                    "evidence": ["gate:physical_device_test"],
                },
            ],
            "findings": [],
            "rationale": "Synthetic integration response; no live Reviewer model was called.",
        }
        return json.dumps(raw_review, ensure_ascii=False, separators=(",", ":"))

    def intake_store(proposal):
        intake_store_calls.append(True)
        return {"stored": True}

    intake_pipeline_result = run_checked_out_source_pipeline(
        intake_task, intake_plan, private_root, source_sha,
        image=IMAGE,
        infer=intake_developer_infer,
        revalidate=lambda task, plan: True,
        store=intake_store,
        reviewer_infer=intake_reviewer_infer,
        workflow_run_id="777003",
        workflow_run_attempt=1,
        job_id="888003",
    )
    required_intake_evidence = {
        "test_registry_id", "test_command", "test_command_sha256",
        "source_closure", "source_closure_sha256", "container_image_digest",
        "candidate_snapshot_sha256", "log_sha256", "network_disabled",
        "secrets_mounted", "candidate_mount_read_only", "exit_code",
    }
    if (intake_pipeline_result.get("status") != "draft_ready"
            or intake_pipeline_result.get("candidate_review_approved") is not True
            or intake_pipeline_result.get("candidate_tests_run", 0) < 1
            or intake_pipeline_result.get("publication", {}).get("draft") is not True
            or intake_pipeline_result.get("publication", {}).get("auto_merge") is not False
            or intake_pipeline_result.get("publication", {}).get("task_acceptance_complete") is not False
            or observed_intake_evidence.get("test_registry_id") != "infra-issue-intake-v1"
            or not required_intake_evidence.issubset(observed_intake_evidence)
            or intake_store_calls):
        raise SystemExit("issue-intake evidence was not bound through Reviewer, Attestor and Draft Publisher")

    # Exercise the merged private Reviewer worker with the exact host-built
    # evidence envelope and synthetic Reviewer output. This path has no sink.
    criteria = [
        "Reviewer contract validates candidate identity and test evidence.",
        "Physical POCO verification remains an external gate.",
    ]
    gates = ["physical_device_test"]
    reviewer_scope = [
        "tools/agent_runtime/infrastructure_reviewer_contract.py",
        "tests/agent_runtime/test_infrastructure_reviewer_contract.py",
    ]
    reviewer_sources = [
        "tools/agent_runtime/infrastructure_developer.py",
        "tools/agent_runtime/infrastructure_patch_validator.py",
        "tools/agent_runtime/infrastructure_task.py",
        "tools/agent_runtime/secret_scanner.py",
    ]
    reviewer_identity = {
        "domain": "infrastructure", "repository": "RelictSNG/Humshri-GPT",
        "issue_number": 90002, "updated_at": updated_at,
        "source_sha": source_sha, "scope_paths": sorted(reviewer_scope),
        "source_paths": sorted(reviewer_sources), "schema_version": 2,
        "acceptance_criteria": criteria, "external_gate_ids": gates,
    }
    reviewer_fingerprint = hashlib.sha256(json.dumps(
        reviewer_identity, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()
    reviewer_task = {
        "domain": "infrastructure", "repository": "RelictSNG/Humshri-GPT",
        "issue_number": 90002, "state": "open", "labels": ["documentation", "github_actions"],
        "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/90002",
        "updated_at": updated_at, "title": "[INFRA-PLANNER] Synthetic Reviewer gate",
        "body": "Offline Reviewer gate integration fixture.",
        "source_sha": source_sha, "scope_paths": reviewer_scope,
        "source_paths": reviewer_sources, "schema_version": 2,
        "acceptance_criteria": criteria, "external_gate_ids": gates,
    }
    reviewer_plan = {
        "domain": "infrastructure", "issue_number": 90002, "source_sha": source_sha,
        "decision": "READY", "scope_paths": reviewer_scope, "source_paths": reviewer_sources,
        "task_fingerprint": reviewer_fingerprint, "schema_version": 2,
        "acceptance_criteria": criteria, "external_gate_ids": gates,
        "summary": "Synthetic Reviewer gate integration.", "block_reason_code": "none",
    }
    reviewer_proposal = {
        "repository": reviewer_task["repository"], "issue_number": reviewer_task["issue_number"],
        "issue_updated_at": reviewer_task["updated_at"], "task_fingerprint": reviewer_fingerprint,
        "source_sha": source_sha, "acceptance_criteria": criteria, "external_gate_ids": gates,
        "candidate_snapshot_sha256": candidate_digest,
        "patch": "diff --git a/tests/agent_runtime/test_infrastructure_reviewer_contract.py b/tests/agent_runtime/test_infrastructure_reviewer_contract.py\\n+candidate change\\n",
        "patch_sha256": hashlib.sha256(b"diff --git a/tests/agent_runtime/test_infrastructure_reviewer_contract.py b/tests/agent_runtime/test_infrastructure_reviewer_contract.py\\n+candidate change\\n").hexdigest(),
        "validation": {"files": reviewer_scope, "changed_files": len(reviewer_scope)},
        "applied": False, "commands_run": False, "tests_run": False,
    }
    runtime_paths = [
        "tools/agent_runtime/infrastructure_developer_sandbox.py",
        "tools/agent_runtime/infrastructure_reviewer_contract.py",
        "tools/agent_runtime/infrastructure_attestor.py",
        "tools/agent_runtime/infrastructure_draft_publisher.py",
        *reviewer_sources,
    ]
    staged_rows = []
    for path in sorted(set(runtime_paths)):
        raw, blob_sha = _read_pinned_git_blob(private_root, source_sha, path)
        content = raw.decode("utf-8")
        staged_rows.append({
            "path": path, "content": content, "blob_sha": blob_sha,
            "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw),
            "commit_sha": source_sha,
        })
    with tempfile.TemporaryDirectory(prefix="humshri-reviewer-gate-") as temporary:
        staged = _stage_source_snapshot(staged_rows, Path(temporary) / "source")
        def reviewer_sandbox(envelope):
            return run_sandbox_phase(staged, envelope, image=IMAGE)
        raw_review = {
            "verdict": "APPROVE", "scope_ok": True, "security_review": "PASS",
            "criterion_coverage": [
                {
                    "criterion_index": 0, "criterion": criteria[0],
                    "disposition": "implemented_and_tested",
                    "evidence": [
                        "path:tools/agent_runtime/infrastructure_reviewer_contract.py",
                        "test:infra-reviewer-contract-v1",
                    ],
                },
                {
                    "criterion_index": 1, "criterion": criteria[1],
                    "disposition": "pending_external_gate",
                    "evidence": ["gate:physical_device_test"],
                },
            ],
            "findings": [], "rationale": "Synthetic integration response; no live Reviewer model was called.",
        }
        reviewer_result = run_infrastructure_reviewer_gate(
            reviewer_task, reviewer_plan, reviewer_proposal, candidate_test_result,
            sandbox=reviewer_sandbox,
            reviewer_infer=lambda envelope: json.dumps(raw_review, ensure_ascii=False, separators=(",", ":")),
            workflow_run_id="777001", workflow_run_attempt=1, job_id="888001",
        )
    if reviewer_result.get("status") != "candidate_review_approved" or len(reviewer_result.get("criterion_coverage", [])) != 2:
        raise SystemExit("actual private Reviewer worker did not approve the synthetic exact-evidence fixture")

    if ("patch" in result or not isinstance(result.get("proposal_sha256"), str)
            or len(result["proposal_sha256"]) != 64
            or any(character not in "0123456789abcdef" for character in result["proposal_sha256"])):
        raise SystemExit("host result leaked proposal data or digest metadata is invalid")
    print("INFRASTRUCTURE_PLANNER=PASS")
    print("SYNTHETIC_DRY_RUN_ORCHESTRATOR=PASS")
    print(f"DRY_RUN_REVALIDATIONS={result['local_revalidations']}")
    print("PRIVATE_SOURCE_HANDOFF=PASS")
    print("CANDIDATE_TESTS=PASS")
    print(f"CANDIDATE_TEST_COUNT={result['candidate_tests_run']}")
    print(f"CANDIDATE_TEST_LOG_SHA256={candidate_test_result['log_sha256']}")
    print(f"CANDIDATE_TEST_SNAPSHOT_SHA256={candidate_digest}")
    print("PRIVATE_REVIEWER_GATE=PASS")
    print(f"PRIVATE_REVIEWER_ENVELOPE_SHA256={reviewer_result['reviewer_envelope_sha256']}")
    print(f"PRIVATE_REVIEWER_RESULT_SHA256={reviewer_result['review_sha256']}")
    print("PRIVATE_REVIEWER_CRITERIA=2")
    print("PRIVATE_REVIEWER_SINK_WRITES=0")
    print("ISSUE_INTAKE_PIPELINE=PASS")
    print(f"ISSUE_INTAKE_CANDIDATE_TESTS={intake_pipeline_result['candidate_tests_run']}")
    print(f"ISSUE_INTAKE_TEST_COMMAND_SHA256={observed_intake_evidence['test_command_sha256']}")
    print(f"ISSUE_INTAKE_SOURCE_CLOSURE_SHA256={observed_intake_evidence['source_closure_sha256']}")
    print(f"ISSUE_INTAKE_TEST_LOG_SHA256={observed_intake_evidence['log_sha256']}")
    print(f"ISSUE_INTAKE_CANDIDATE_SNAPSHOT_SHA256={observed_intake_evidence['candidate_snapshot_sha256']}")
    print(f"ISSUE_INTAKE_IMAGE_DIGEST={observed_intake_evidence['container_image_digest']}")
    print("ISSUE_INTAKE_REVIEWER_ATTESTOR_PUBLISHER=PASS")
    print(f"ISSUE_INTAKE_ATTESTATION_SHA256={intake_pipeline_result['publication']['attestation_sha256']}")
    print(f"ISSUE_INTAKE_STORE_WRITES={len(intake_store_calls)}")
    print("DEVELOPER_REVIEWER_STORE_ORDER=PASS")
    print(f"PRIVATE_SOURCE_SHA={source_sha}")
    print(f"PROPOSAL_SHA256={result['proposal_sha256']}")
    print(f"SYNTHETIC_DEVELOPER_FIXTURE_CALLS={result['developer_fixture_calls']}")
    print(f"SYNTHETIC_REVIEWER_FIXTURE_CALLS={result['reviewer_fixture_calls']}")
    print("LIVE_MODEL_REQUESTS=0")
    print("LEASE_ACQUISITIONS=0")
    print("GITHUB_WRITES=0")
    print("DRAFT_PUBLISHER_PRIVATE_SINK_WRITES=0")
    print("DRAFT_PUBLICATION=true")
    print("AUTO_MERGE=false")
    print("TASK_ACCEPTANCE_COMPLETE=false")
    print("PATCH_APPLIED=false")
    print("COMMANDS_RUN=false")
    print("TESTS_RUN=false")


if __name__ == "__main__":
    main()
