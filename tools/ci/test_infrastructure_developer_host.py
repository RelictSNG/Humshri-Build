"""Offline tests for the trusted Infrastructure Developer host boundary."""
import hashlib
import io
from contextlib import redirect_stdout
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from tools.ci.infrastructure_developer_host import (
    HostBoundaryError,
    run_proposal_pipeline,
    run_synthetic_infrastructure_dry_run,
    run_sandbox_phase,
    _checkout_snapshot,
    _run_bounded_process,
    _validate_host_task_plan,
    _validate_request,
    _validate_proposal,
    run_candidate_test_suite,
    build_infrastructure_reviewer_envelope,
    run_infrastructure_reviewer_gate,
    make_exact_issue_revalidator,
    make_environment_issue_revalidator,
    _git_blob_sha,
    select_candidate_test_registry,
    _CANDIDATE_TEST_REGISTRY,
    _trace_phase,
    _temporary_workspace,
)

IMAGE = "python:3.12-slim@sha256:" + "a" * 64
PINNED_PYTHON_IMAGE = "python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def request_result(task=None, plan=None):
    request = {
        "schema_version": 1,
        "source_sha": (task or {}).get("source_sha", "1" * 40),
        "task_fingerprint": (plan or {}).get("task_fingerprint", "2" * 64),
        "task_manifest_version": (task or {}).get("schema_version", 1),
        "acceptance_criteria": (task or {}).get("acceptance_criteria", []),
        "acceptance_criteria_sha256": digest((task or {}).get("acceptance_criteria", [])),
        "external_gate_ids": (task or {}).get("external_gate_ids", []),
        "source_manifest_sha256": "3" * 64,
        "messages": [{"role": "user", "content": "synthetic-only"}],
        "tools": [{"name": "submit_edits"}],
        "tool_choice": "required",
    }
    request["request_sha256"] = digest(request)
    return {
        "ok": True,
        "result": {
            "schema_version": 1,
            "phase": "request",
            "request": request,
            "request_sha256": request["request_sha256"],
        },
    }


def proposal_result(task, plan):
    patch = "diff --git a/tools/agent_runtime/example.py b/tools/agent_runtime/example.py\n"
    candidate_content = "VALUE = 2\n"
    candidate_rows = [{"path": "tools/agent_runtime/example.py", "size": len(candidate_content.encode("utf-8")),
                       "sha256": hashlib.sha256(candidate_content.encode("utf-8")).hexdigest()}]
    manifest = [
        {"path": "tools/agent_runtime/example.py", "blob_sha": "5" * 40, "sha256": "6" * 64, "size": 20},
        {"path": "tools/agent_runtime/readme.py", "blob_sha": "7" * 40, "sha256": "8" * 64, "size": 24},
    ]
    proposal = {
        "schema_version": 1,
        "domain": "infrastructure",
        "repository": task["repository"],
        "issue_number": task["issue_number"],
        "issue_updated_at": task["updated_at"],
        "task_fingerprint": plan["task_fingerprint"],
        "source_sha": plan["source_sha"],
        "task_manifest_version": task["schema_version"],
        "acceptance_criteria": task["acceptance_criteria"],
        "acceptance_criteria_sha256": digest(task["acceptance_criteria"]),
        "external_gate_ids": task["external_gate_ids"],
        "scope_paths": plan["scope_paths"],
        "source_paths": plan["source_paths"],
        "source_manifest": manifest,
        "source_manifest_sha256": digest(sorted(manifest, key=lambda row: row["path"])),
        "candidate_snapshot_sha256": digest(candidate_rows),
        "patch": patch,
        "patch_sha256": hashlib.sha256(patch.encode("utf-8")).hexdigest(),
        "validation": {"files": ["tools/agent_runtime/example.py"], "changed_files": 1, "preflight": {"applied_in_memory": True, "files": candidate_rows}},
        "applied": False,
        "commands_run": False,
        "tests_run": False,
    }
    return {
        "ok": True,
        "result": {
            "schema_version": 1,
            "phase": "proposal",
            "proposal": proposal,
            "proposal_sha256": digest(proposal),
        },
    }

def candidate_result(task, plan):
    content = "VALUE = 2\n"
    raw = content.encode("utf-8")
    rows = [{"path": "tools/agent_runtime/example.py", "content": content,
             "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}]
    manifest = [{"path": row["path"], "size": row["size"], "sha256": row["sha256"]} for row in rows]
    return {"ok": True, "result": {
        "schema_version": 1, "phase": "candidate", "candidate_files": rows,
        "candidate_snapshot_sha256": digest(manifest),
    }}


class SyntheticDryRunOrchestratorTests(unittest.TestCase):
    def _inputs(self):
        return ReviewerEnvelopeBuilderTests()._inputs()

    def test_rejects_empty_developer_fixture_before_pipeline_or_side_effects(self):
        task, plan, _, _ = self._inputs()
        with patch("tools.ci.infrastructure_developer_host.run_checked_out_source_pipeline") as pipeline:
            with self.assertRaises(HostBoundaryError) as caught:
                run_synthetic_infrastructure_dry_run(
                    task, plan, ".", task["source_sha"],
                    image=PINNED_PYTHON_IMAGE,
                    developer_tool_calls=[], reviewer_response="{}",
                    workflow_run_id="123", workflow_run_attempt=1, job_id="456",
                )
        self.assertEqual(caught.exception.safe_diagnostic_code, "dry_run_developer_fixture_invalid")
        pipeline.assert_not_called()

    def test_rejects_missing_reviewer_fixture_before_pipeline_or_side_effects(self):
        task, plan, _, _ = self._inputs()
        with patch("tools.ci.infrastructure_developer_host.run_checked_out_source_pipeline") as pipeline:
            with self.assertRaises(HostBoundaryError) as caught:
                run_synthetic_infrastructure_dry_run(
                    task, plan, ".", task["source_sha"],
                    image=PINNED_PYTHON_IMAGE,
                    developer_tool_calls=[{"name": "submit_edits", "arguments": {"edits": []}}],
                    reviewer_response="",
                    workflow_run_id="123", workflow_run_attempt=1, job_id="456",
                )
        self.assertEqual(caught.exception.safe_diagnostic_code, "dry_run_reviewer_fixture_invalid")
        pipeline.assert_not_called()

    def test_rejects_untrusted_workflow_identity_before_pipeline_or_side_effects(self):
        task, plan, _, _ = self._inputs()
        with patch("tools.ci.infrastructure_developer_host.run_checked_out_source_pipeline") as pipeline:
            with self.assertRaises(HostBoundaryError) as caught:
                run_synthetic_infrastructure_dry_run(
                    task, plan, ".", task["source_sha"],
                    image=PINNED_PYTHON_IMAGE,
                    developer_tool_calls=[{"name": "submit_edits", "arguments": {"edits": []}}],
                    reviewer_response="{}",
                    workflow_run_id="not-a-run-id", workflow_run_attempt=1, job_id="456",
                )
        self.assertEqual(caught.exception.safe_diagnostic_code, "dry_run_workflow_identity_invalid")
        pipeline.assert_not_called()




class PhaseTraceTests(unittest.TestCase):
    def test_successful_phase_emits_only_fixed_markers(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = _trace_phase("developer_inference", lambda: "ok")
        self.assertEqual(result, "ok")
        self.assertEqual(
            output.getvalue(),
            "HOST_PHASE_START=developer_inference\nHOST_PHASE_OK=developer_inference\n",
        )

    def test_unknown_phase_name_is_not_logged(self):
        output = io.StringIO()
        with redirect_stdout(output):
            _trace_phase("private candidate path", lambda: None)
        self.assertEqual(
            output.getvalue(),
            "HOST_PHASE_START=unknown\nHOST_PHASE_OK=unknown\n",
        )
        self.assertNotIn("private candidate path", output.getvalue())

    def test_temporary_workspace_cleanup_emits_fixed_markers(self):
        output = io.StringIO()
        with redirect_stdout(output):
            with _temporary_workspace(prefix="humshri-test-") as path:
                self.assertTrue(os.path.isdir(path))
        self.assertEqual(
            output.getvalue(),
            "HOST_PHASE_START=temporary_workspace_cleanup\nHOST_PHASE_OK=temporary_workspace_cleanup\n",
        )

    def test_temporary_workspace_preserves_host_boundary_diagnostic(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(HostBoundaryError) as caught:
            with _temporary_workspace(prefix="humshri-test-"):
                raise HostBoundaryError(
                    "safe test failure",
                    safe_diagnostic_code="infra_test_failure",
                )
        self.assertEqual(caught.exception.safe_diagnostic_code, "infra_test_failure")
        self.assertIn("HOST_PHASE_OK=temporary_workspace_cleanup", output.getvalue())

    def test_temporary_workspace_cleanup_failure_is_sanitized(self):
        class BrokenTemporaryDirectory:
            name = "/tmp/unused-test-path"
            def cleanup(self):
                raise RuntimeError("private cleanup detail")
        output = io.StringIO()
        with patch(
            "tools.ci.infrastructure_developer_host.tempfile.TemporaryDirectory",
            return_value=BrokenTemporaryDirectory(),
        ):
            with redirect_stdout(output), self.assertRaises(HostBoundaryError) as caught:
                with _temporary_workspace(prefix="humshri-test-"):
                    pass
        self.assertEqual(caught.exception.safe_diagnostic_code, "temporary_workspace_cleanup_failed")
        self.assertNotIn("private cleanup detail", str(caught.exception))

    def test_failed_phase_logs_no_exception_message(self):
        output = io.StringIO()
        def fail():
            raise RuntimeError("private source token=secret")
        with redirect_stdout(output), self.assertRaises(RuntimeError):
            _trace_phase("source_staging", fail)
        self.assertEqual(output.getvalue(), "HOST_PHASE_START=source_staging\n")
        self.assertNotIn("secret", output.getvalue())


class BoundedProcessTests(unittest.TestCase):
    def test_bounded_process_transfers_stdin_and_captures_small_stdout(self):
        result = _run_bounded_process(
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
            b"bounded-input", 10,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"bounded-input")

    def test_bounded_process_stops_before_capturing_oversized_stdout(self):
        with self.assertRaises(HostBoundaryError) as caught:
            _run_bounded_process(
                [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'x' * (1024 * 1024 + 1))"],
                b"", 10,
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "sandbox_output_too_large")




class ReviewerEnvelopeBuilderTests(unittest.TestCase):
    def _inputs(self):
        source_sha = "a" * 40
        criteria = ["Validate exact candidate paths.", "Keep physical-device checks external."]
        gates = ["physical_device_test"]
        scope = ["tests/agent_runtime/test_infrastructure_reviewer_contract.py"]
        reads = ["tools/agent_runtime/infrastructure_reviewer_contract.py"]
        task = {
            "domain": "infrastructure", "repository": "RelictSNG/Humshri-GPT",
            "issue_number": 293, "state": "open",
            "labels": ["documentation", "github_actions"],
            "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/293",
            "updated_at": "2026-12-31T16:00:00Z",
            "title": "[INFRA-PLANNER] Synthetic Reviewer envelope",
            "body": "Synthetic-only test fixture.",
            "source_sha": source_sha, "scope_paths": scope, "source_paths": reads,
            "schema_version": 2, "acceptance_criteria": criteria, "external_gate_ids": gates,
        }
        identity = {
            "domain": "infrastructure", "repository": task["repository"],
            "issue_number": task["issue_number"], "updated_at": task["updated_at"],
            "source_sha": source_sha, "scope_paths": sorted(scope), "source_paths": sorted(reads),
            "schema_version": 2, "acceptance_criteria": criteria, "external_gate_ids": gates,
        }
        plan = {
            "domain": "infrastructure", "issue_number": 293, "source_sha": source_sha,
            "decision": "READY", "scope_paths": scope, "source_paths": reads,
            "task_fingerprint": hashlib.sha256(json.dumps(
                identity, sort_keys=True, separators=(",", ":"), allow_nan=False,
            ).encode()).hexdigest(),
            "summary": "Synthetic Reviewer envelope fixture.", "block_reason_code": "none",
            "schema_version": 2, "acceptance_criteria": criteria, "external_gate_ids": gates,
        }
        candidate_digest = "b" * 64
        patch = "diff --git a/tests/agent_runtime/test_infrastructure_reviewer_contract.py b/tests/agent_runtime/test_infrastructure_reviewer_contract.py\n+candidate change\n"
        proposal = {
            "repository": task["repository"], "issue_number": 293,
            "issue_updated_at": task["updated_at"], "task_fingerprint": plan["task_fingerprint"],
            "source_sha": source_sha, "acceptance_criteria": criteria,
            "external_gate_ids": gates, "candidate_snapshot_sha256": candidate_digest,
            "patch": patch, "patch_sha256": hashlib.sha256(patch.encode("utf-8")).hexdigest(),
            "validation": {"files": scope, "changed_files": 1},
            "applied": False, "commands_run": False, "tests_run": False,
        }
        test_result = {
            "schema_version": 1, "tests_run": 21,
            "candidate_snapshot_sha256": candidate_digest,
            "test_registry_id": "infra-reviewer-contract-v1",
            "test_command": ["python3", "-m", "unittest", "tests.agent_runtime.test_infrastructure_reviewer_contract", "-v"],
            "test_command_sha256": digest(["python3", "-m", "unittest", "tests.agent_runtime.test_infrastructure_reviewer_contract", "-v"]),
            "source_closure": [
                {"path": "tools/agent_runtime/infrastructure_reviewer_contract.py", "blob_sha": "1" * 40},
                {"path": "tools/agent_runtime/infrastructure_task.py", "blob_sha": "2" * 40},
            ],
            "source_closure_sha256": digest([
                {"path": "tools/agent_runtime/infrastructure_reviewer_contract.py", "blob_sha": "1" * 40},
                {"path": "tools/agent_runtime/infrastructure_task.py", "blob_sha": "2" * 40},
            ]),
            "container_image_digest": "sha256:" + "d" * 64,
            "exit_code": 0, "log_sha256": "e" * 64,
            "network_disabled": True, "secrets_mounted": False,
            "candidate_mount_read_only": True,
        }
        return task, plan, proposal, test_result

    def test_builds_exact_reviewer_envelope_from_verified_host_inputs(self):
        task, plan, proposal, result = self._inputs()
        envelope = build_infrastructure_reviewer_envelope(
            task, plan, proposal, result,
            workflow_run_id="123456789", workflow_run_attempt=2, job_id="987654321",
        )
        self.assertEqual(envelope["task_fingerprint"], plan["task_fingerprint"])
        self.assertEqual(envelope["plan_sha256"], digest(plan))
        self.assertEqual(envelope["developer_proposal_sha256"], digest(proposal))
        self.assertEqual(envelope["test_evidence"]["workflow_run_id"], "123456789")
        self.assertEqual(envelope["test_evidence"]["workflow_run_attempt"], 2)
        self.assertEqual(envelope["test_evidence"]["job_id"], "987654321")
        self.assertEqual(envelope["test_evidence"]["candidate_snapshot_sha256"], "b" * 64)
        self.assertEqual(envelope["patch"], proposal["patch"])
        self.assertEqual(envelope["test_evidence"]["candidate_execution_stage"], "trusted_host_test_runner")

    def test_reviewer_envelope_rejects_patch_digest_mismatch_and_oversize(self):
        task, plan, proposal, result = self._inputs()
        changed = dict(proposal, patch="different diff")
        with self.assertRaises(HostBoundaryError) as mismatch:
            build_infrastructure_reviewer_envelope(
                task, plan, changed, result,
                workflow_run_id="123456789", workflow_run_attempt=2, job_id="987654321",
            )
        self.assertEqual(mismatch.exception.safe_diagnostic_code, "reviewer_patch_invalid")
        oversized = "x" * (256 * 1024 + 1)
        changed = dict(proposal, patch=oversized,
                       patch_sha256=hashlib.sha256(oversized.encode()).hexdigest())
        with self.assertRaises(HostBoundaryError) as too_large:
            build_infrastructure_reviewer_envelope(
                task, plan, changed, result,
                workflow_run_id="123456789", workflow_run_attempt=2, job_id="987654321",
            )
        self.assertEqual(too_large.exception.safe_diagnostic_code, "reviewer_patch_invalid")

    def test_reviewer_gate_validates_input_then_requires_approved_result(self):
        task, plan, proposal, result = self._inputs()
        events = []
        review = {
            "candidate_review_approved": True, "verdict": "APPROVE", "scope_ok": True,
            "security_review": "PASS", "findings": [],
            "criterion_coverage": [
                {"criterion_index": index, "criterion": criterion,
                 "disposition": "implemented_and_tested",
                 "evidence": ["path:" + proposal["validation"]["files"][0],
                              "test:infra-reviewer-contract-v1"]}
                for index, criterion in enumerate(task["acceptance_criteria"])
            ],
        }
        def sandbox(envelope):
            events.append(envelope["phase"])
            digest_value = digest(envelope["reviewer_envelope"])
            if envelope["phase"] == "reviewer-input":
                return {"ok": True, "result": {
                    "schema_version": 1, "phase": "reviewer-input",
                    "envelope_sha256": digest_value,
                    "test_registry_id": "infra-reviewer-contract-v1",
                }}
            return {"ok": True, "result": {
                "schema_version": 1, "phase": "reviewer-result",
                "envelope_sha256": digest_value, "review": review,
            }}
        def reviewer(envelope):
            events.append("reviewer-infer")
            self.assertEqual(envelope["candidate_snapshot_sha256"], "b" * 64)
            return '{"verdict":"APPROVE"}'
        approved = run_infrastructure_reviewer_gate(
            task, plan, proposal, result, sandbox=sandbox, reviewer_infer=reviewer,
            workflow_run_id="123456789", workflow_run_attempt=2, job_id="987654321",
        )
        self.assertEqual(events, ["reviewer-input", "reviewer-infer", "reviewer-result"])
        self.assertEqual(approved["status"], "candidate_review_approved")
        self.assertEqual(len(approved["criterion_coverage"]), 2)
        self.assertEqual(len(approved["reviewer_envelope_sha256"]), 64)

    def test_reviewer_gate_fails_closed_before_inference_or_sink_on_bad_attestation(self):
        task, plan, proposal, result = self._inputs()
        calls = []
        def bad_sandbox(envelope):
            calls.append(envelope["phase"])
            return {"ok": True, "result": {
                "schema_version": 1, "phase": "reviewer-input",
                "envelope_sha256": "0" * 64,
                "test_registry_id": "infra-reviewer-contract-v1",
            }}
        with self.assertRaises(HostBoundaryError) as caught:
            run_infrastructure_reviewer_gate(
                task, plan, proposal, result, sandbox=bad_sandbox,
                reviewer_infer=lambda _: calls.append("infer") or "{}",
                workflow_run_id="123456789", workflow_run_attempt=2, job_id="987654321",
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "reviewer_input_attestation_invalid")
        self.assertEqual(calls, ["reviewer-input"])

    def test_reviewer_gate_never_returns_approval_for_rejected_or_incomplete_coverage(self):
        task, plan, proposal, result = self._inputs()
        for review in (
            {"approved": False, "verdict": "REJECT", "scope_ok": False,
             "security_review": "FAIL", "findings": ["scope mismatch"], "criterion_coverage": []},
            {"approved": True, "verdict": "APPROVE", "scope_ok": True,
             "security_review": "PASS", "findings": [], "criterion_coverage": []},
        ):
            def sandbox(envelope):
                wrapped = {
                    "schema_version": 1, "phase": envelope["phase"],
                    "envelope_sha256": digest(envelope["reviewer_envelope"]),
                }
                if envelope["phase"] == "reviewer-input":
                    wrapped["test_registry_id"] = "infra-reviewer-contract-v1"
                else:
                    wrapped["review"] = review
                return {"ok": True, "result": wrapped}
            with self.subTest(review=review), self.assertRaises(HostBoundaryError):
                run_infrastructure_reviewer_gate(
                    task, plan, proposal, result, sandbox=sandbox,
                    reviewer_infer=lambda _: '{"verdict":"APPROVE"}',
                    workflow_run_id="123456789", workflow_run_attempt=2, job_id="987654321",
                )

    def test_rejects_candidate_digest_or_workflow_identity_substitution(self):
        task, plan, proposal, result = self._inputs()
        for changed, kwargs in (
            (dict(result, candidate_snapshot_sha256="f" * 64), {}),
            (dict(result, exit_code=False), {}),
            (dict(result, tests_run=True), {}),
            (dict(result, test_registry_id="model-selected-command"), {}),
            (result, {"workflow_run_id": "0", "workflow_run_attempt": 2, "job_id": "987654321"}),
            (result, {"workflow_run_id": "123456789", "workflow_run_attempt": True, "job_id": "987654321"}),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(HostBoundaryError):
                build_infrastructure_reviewer_envelope(
                    task, plan, proposal, changed,
                    workflow_run_id=kwargs.get("workflow_run_id", "123456789"),
                    workflow_run_attempt=kwargs.get("workflow_run_attempt", 2),
                    job_id=kwargs.get("job_id", "987654321"),
                )



class CandidateTestRunnerTests(unittest.TestCase):
    def setUp(self):
        fixture_blob = _git_blob_sha(b"# pinned fixture\n")
        self.runtime_pin_patch = patch(
            "tools.ci.infrastructure_developer_host._REVIEWER_RUNTIME_BLOBS",
            {
                "tools/agent_runtime/infrastructure_reviewer_contract.py": fixture_blob,
                "tools/agent_runtime/infrastructure_task.py": fixture_blob,
                "tools/agent_runtime/secret_scanner.py": fixture_blob,
            },
        )
        self.runtime_pin_patch.start()
        self.addCleanup(self.runtime_pin_patch.stop)
        fixture_registry = dict(_CANDIDATE_TEST_REGISTRY["infra-task-manifest-v1"])
        fixture_registry["pinned_blobs"] = {
            "tools/agent_runtime/infrastructure_task.py": fixture_blob,
            "tests/agent_runtime/test_infrastructure_task.py": fixture_blob,
        }
        self.registry_patch = patch.dict(
            _CANDIDATE_TEST_REGISTRY, {"infra-task-manifest-v1": fixture_registry},
        )
        self.registry_patch.start()
        self.addCleanup(self.registry_patch.stop)

    def _git(self, root, *args):
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True, check=True, timeout=10,
        ).stdout.decode("utf-8").strip()

    def _source(self, root):
        registry_paths = (
            "tools/agent_runtime/infrastructure_reviewer_contract.py",
            "tools/agent_runtime/infrastructure_task.py",
            "tools/agent_runtime/secret_scanner.py",
            "tests/agent_runtime/test_infrastructure_reviewer_contract.py",
            "tests/agent_runtime/fixtures/infrastructure_host_handoff_sample.py",
            "tests/agent_runtime/test_infrastructure_task.py",
        )
        for path in registry_paths:
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("# pinned fixture\n", encoding="utf-8")
        self._git(root, "init", "-b", "main")
        self._git(root, "config", "user.email", "ci@example.invalid")
        self._git(root, "config", "user.name", "CI")
        self._git(root, "add", ".")
        self._git(root, "commit", "-m", "candidate test registry fixture")
        return self._git(root, "rev-parse", "HEAD")

    def test_runs_only_fixed_registry_command_in_hardened_read_only_networkless_container(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_sha = self._source(root)
            content = "# candidate reviewer contract\n"
            raw = content.encode("utf-8")
            candidate = [{
                "path": "tools/agent_runtime/infrastructure_reviewer_contract.py",
                "content": content, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            }]
            manifest = [{"path": candidate[0]["path"], "size": len(raw), "sha256": candidate[0]["sha256"]}]
            snapshot_digest = hashlib.sha256(canonical(manifest)).hexdigest()
            captured = {}

            def fake_runner(command, **kwargs):
                captured["command"] = command
                captured["kwargs"] = kwargs
                return subprocess.CompletedProcess(command, 0, stdout=b"Ran 21 tests\nOK\n", stderr=b"")

            result = run_candidate_test_suite(
                root, source_sha, candidate, snapshot_digest,
                registry_id="infra-reviewer-contract-v1",
                image=PINNED_PYTHON_IMAGE, runner=fake_runner,
            )
            command = captured["command"]
            joined = " ".join(command)
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(result["tests_run"], 21)
            self.assertEqual(result["test_registry_id"], "infra-reviewer-contract-v1")
            self.assertEqual(result["container_image_digest"], PINNED_PYTHON_IMAGE.rsplit("@", 1)[1])
            self.assertEqual(result["network_disabled"], True)
            self.assertEqual(result["secrets_mounted"], False)
            self.assertEqual(result["candidate_mount_read_only"], True)
            self.assertEqual(command[-5:], [
                "python3", "-m", "unittest",
                "tests.agent_runtime.test_infrastructure_reviewer_contract", "-v",
            ])
            for required in ("--network", "none", "--read-only", "--cap-drop=ALL",
                             "--security-opt=no-new-privileges", "--pids-limit=64",
                             "--memory=512m", "--cpus=1", "--user=65532:65532"):
                self.assertIn(required, command if required.startswith("--") else joined)
            self.assertIn("readonly", joined)
            self.assertEqual(captured["kwargs"]["timeout"], 120)
            self.assertFalse(captured["kwargs"]["check"])
            self.assertNotIn("GITHUB_TOKEN", joined)
            self.assertNotIn("CLOUDFLARE_API_TOKEN", joined)
            self.assertEqual(
                (root / "tools/agent_runtime/infrastructure_reviewer_contract.py").read_text(encoding="utf-8"),
                "# pinned fixture\n",
            )

    def test_rejects_task_manifest_source_closure_pin_mismatch_before_docker(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_sha = self._source(root)
            content = "VALUE = 2\\n"
            raw = content.encode("utf-8")
            candidate = [{
                "path": "tests/agent_runtime/test_infrastructure_task.py",
                "content": content, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            }]
            snapshot = digest([{
                "path": candidate[0]["path"], "size": len(raw), "sha256": candidate[0]["sha256"],
            }])
            entry = dict(_CANDIDATE_TEST_REGISTRY["infra-task-manifest-v1"])
            entry["pinned_blobs"] = {
                "tools/agent_runtime/infrastructure_task.py": "0" * 40,
                "tests/agent_runtime/test_infrastructure_task.py": "0" * 40,
            }
            called = []
            with patch.dict(_CANDIDATE_TEST_REGISTRY, {"infra-task-manifest-v1": entry}):
                with self.assertRaises(HostBoundaryError) as caught:
                    run_candidate_test_suite(
                        root, source_sha, candidate, snapshot,
                        image=PINNED_PYTHON_IMAGE,
                        runner=lambda *args, **kwargs: called.append(True),
                    )
            self.assertEqual(caught.exception.safe_diagnostic_code, "candidate_test_dependency_pin_mismatch")
            self.assertEqual(called, [])

    def test_selects_task_manifest_registry_and_rejects_unknown_mixed_duplicate_and_traversal_paths(self):
        self.assertEqual(
            select_candidate_test_registry(["tests/agent_runtime/test_infrastructure_task.py"]),
            "infra-task-manifest-v1",
        )
        self.assertEqual(
            select_candidate_test_registry(["tools/agent_runtime/infrastructure_task.py"]),
            "infra-task-manifest-v1",
        )
        with self.assertRaises(HostBoundaryError) as unknown:
            select_candidate_test_registry(["tests/agent_runtime/test_unregistered.py"])
        self.assertEqual(unknown.exception.safe_diagnostic_code, "candidate_test_registry_unknown")
        with self.assertRaises(HostBoundaryError) as mixed:
            select_candidate_test_registry([
                "tools/agent_runtime/infrastructure_reviewer_contract.py",
                "tools/agent_runtime/infrastructure_task.py",
            ])
        self.assertEqual(mixed.exception.safe_diagnostic_code, "candidate_test_registry_mixed")
        with self.assertRaises(HostBoundaryError) as duplicate:
            select_candidate_test_registry([
                "tools/agent_runtime/infrastructure_task.py",
                "tools/agent_runtime/infrastructure_task.py",
            ])
        self.assertEqual(duplicate.exception.safe_diagnostic_code, "candidate_snapshot_duplicate_path")
        with self.assertRaises(HostBoundaryError) as traversal:
            select_candidate_test_registry(["tests/agent_runtime/../test_infrastructure_task.py"])
        self.assertEqual(traversal.exception.safe_diagnostic_code, "source_path_invalid")

    def test_selects_issue_intake_registry_only_for_its_unique_candidate_paths(self):
        self.assertEqual(
            select_candidate_test_registry(["tools/agent_runtime/infrastructure_issue_intake.py"]),
            "infra-issue-intake-v1",
        )
        self.assertEqual(
            select_candidate_test_registry(["tests/agent_runtime/test_infrastructure_issue_intake.py"]),
            "infra-issue-intake-v1",
        )
        self.assertEqual(
            select_candidate_test_registry([
                "tests/agent_runtime/test_infrastructure_issue_intake.py",
                "tools/agent_runtime/infrastructure_issue_intake.py",
            ]),
            "infra-issue-intake-v1",
        )

    def test_issue_intake_registry_rejects_mixed_unknown_duplicate_and_traversal_paths(self):
        with self.assertRaises(HostBoundaryError) as mixed:
            select_candidate_test_registry([
                "tools/agent_runtime/infrastructure_issue_intake.py",
                "tools/agent_runtime/infrastructure_task.py",
            ])
        self.assertEqual(mixed.exception.safe_diagnostic_code, "candidate_test_registry_mixed")
        with self.assertRaises(HostBoundaryError) as duplicate:
            select_candidate_test_registry([
                "tools/agent_runtime/infrastructure_issue_intake.py",
                "tools/agent_runtime/infrastructure_issue_intake.py",
            ])
        self.assertEqual(duplicate.exception.safe_diagnostic_code, "candidate_snapshot_duplicate_path")
        with self.assertRaises(HostBoundaryError) as traversal:
            select_candidate_test_registry([
                "tests/agent_runtime/../test_infrastructure_issue_intake.py",
            ])
        self.assertEqual(traversal.exception.safe_diagnostic_code, "source_path_invalid")
        with self.assertRaises(HostBoundaryError) as unknown:
            select_candidate_test_registry(["tests/agent_runtime/test_unregistered_issue_intake.py"])
        self.assertEqual(unknown.exception.safe_diagnostic_code, "candidate_test_registry_unknown")

    def test_runs_task_manifest_registry_with_exact_fixed_command_and_source_closure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_sha = self._source(root)
            content = "import unittest\nclass ManifestTests(unittest.TestCase):\n    def test_manifest(self): self.assertTrue(True)\n"
            raw = content.encode("utf-8")
            candidate = [{
                "path": "tests/agent_runtime/test_infrastructure_task.py",
                "content": content, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            }]
            manifest = [{"path": candidate[0]["path"], "size": len(raw), "sha256": candidate[0]["sha256"]}]
            snapshot_digest = hashlib.sha256(canonical(manifest)).hexdigest()
            captured = {}
            def fake_runner(command, **kwargs):
                captured["command"] = command
                return subprocess.CompletedProcess(command, 0, stdout=b"Ran 8 tests\nOK\n", stderr=b"")
            result = run_candidate_test_suite(
                root, source_sha, candidate, snapshot_digest,
                image=PINNED_PYTHON_IMAGE, runner=fake_runner,
            )
            self.assertEqual(result["test_registry_id"], "infra-task-manifest-v1")
            self.assertEqual(captured["command"][-5:], [
                "python3", "-m", "unittest", "tests.agent_runtime.test_infrastructure_task", "-v",
            ])
            self.assertEqual(result["test_command"], [
                "python3", "-m", "unittest", "tests.agent_runtime.test_infrastructure_task", "-v",
            ])
            self.assertEqual(len(result["source_closure"]), 2)
            self.assertEqual(result["source_closure_sha256"], hashlib.sha256(canonical(result["source_closure"])).hexdigest())
            self.assertEqual(result["test_command_sha256"], hashlib.sha256(canonical(result["test_command"])).hexdigest())

    def test_rejects_unpinned_candidate_test_dependency_before_docker(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_sha = self._source(root)
            content = "VALUE = 2\n"
            raw = content.encode("utf-8")
            candidate = [{
                "path": "tools/agent_runtime/infrastructure_reviewer_contract.py",
                "content": content, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            }]
            manifest = [{"path": candidate[0]["path"], "size": len(raw), "sha256": candidate[0]["sha256"]}]
            snapshot_digest = hashlib.sha256(canonical(manifest)).hexdigest()
            with patch(
                "tools.ci.infrastructure_developer_host._REVIEWER_RUNTIME_BLOBS",
                {"tools/agent_runtime/infrastructure_reviewer_contract.py": "0" * 40},
            ):
                with self.assertRaises(HostBoundaryError) as caught:
                    run_candidate_test_suite(
                        root, source_sha, candidate, snapshot_digest,
                        registry_id="infra-reviewer-contract-v1",
                        image=PINNED_PYTHON_IMAGE,
                        runner=lambda *args, **kwargs: self.fail("Docker must not start"),
                    )
            self.assertEqual(caught.exception.safe_diagnostic_code, "candidate_test_dependency_pin_mismatch")

    def test_rejects_unknown_registry_and_uncovered_candidate_path_before_docker(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_sha = self._source(root)
            content = "VALUE = 2\n"
            raw = content.encode("utf-8")
            candidate = [{
                "path": "tests/agent_runtime/test_unregistered_task.py",
                "content": content, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            }]
            digest = hashlib.sha256(canonical([{
                "path": candidate[0]["path"], "size": len(raw), "sha256": candidate[0]["sha256"],
            }])).hexdigest()
            called = []
            with self.assertRaises(HostBoundaryError) as unknown:
                run_candidate_test_suite(
                    root, source_sha, candidate, digest,
                    registry_id="model-selected-command",
                    image=PINNED_PYTHON_IMAGE, runner=lambda *a, **k: called.append(True),
                )
            self.assertEqual(unknown.exception.safe_diagnostic_code, "candidate_test_registry_unknown")
            self.assertEqual(called, [])
            with self.assertRaises(HostBoundaryError) as uncovered:
                run_candidate_test_suite(
                    root, source_sha, candidate, digest,
                    registry_id="infra-reviewer-contract-v1",
                    image=PINNED_PYTHON_IMAGE, runner=lambda *a, **k: called.append(True),
                )
            self.assertEqual(uncovered.exception.safe_diagnostic_code, "candidate_test_registry_unknown")
            self.assertEqual(called, [])

    @unittest.skipUnless(os.environ.get("HUMSHRI_DOCKER_INTEGRATION") == "1", "requires pinned Docker integration mode")
    def test_executes_candidate_test_in_real_pinned_networkless_container(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_sha = self._source(root)
            content = (
                "import unittest\n"
                "class CandidateSmokeTests(unittest.TestCase):\n"
                "    def test_candidate_tree_is_executable(self):\n"
                "        self.assertEqual(6 * 7, 42)\n"
            )
            raw = content.encode("utf-8")
            candidate = [{
                "path": "tests/agent_runtime/test_infrastructure_reviewer_contract.py",
                "content": content, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            }]
            digest = hashlib.sha256(canonical([{
                "path": candidate[0]["path"], "size": len(raw), "sha256": candidate[0]["sha256"],
            }])).hexdigest()
            result = run_candidate_test_suite(
                root, source_sha, candidate, digest,
                registry_id="infra-reviewer-contract-v1",
                image=PINNED_PYTHON_IMAGE,
            )
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(result["tests_run"], 1)
            self.assertEqual(result["candidate_snapshot_sha256"], digest)
            self.assertEqual(result["network_disabled"], True)
            self.assertEqual(result["candidate_mount_read_only"], True)

    def test_rejects_failed_candidate_test_without_returning_private_logs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_sha = self._source(root)
            content = "VALUE = 2\n"
            raw = content.encode("utf-8")
            candidate = [{
                "path": "tests/agent_runtime/test_infrastructure_reviewer_contract.py",
                "content": content, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            }]
            digest = hashlib.sha256(canonical([{
                "path": candidate[0]["path"], "size": len(raw), "sha256": candidate[0]["sha256"],
            }])).hexdigest()
            with self.assertRaises(HostBoundaryError) as failed:
                run_candidate_test_suite(
                    root, source_sha, candidate, digest,
                    registry_id="infra-reviewer-contract-v1",
                    image=PINNED_PYTHON_IMAGE,
                    runner=lambda command, **kwargs: subprocess.CompletedProcess(
                        command, 1, stdout=b"SECRET-PRIVATE-TEST-OUTPUT", stderr=b"traceback",
                    ),
                )
            self.assertEqual(failed.exception.safe_diagnostic_code, "candidate_tests_failed")
            self.assertNotIn("SECRET-PRIVATE", str(failed.exception))


class SandboxCommandTests(unittest.TestCase):
    def test_runs_private_worker_with_hardened_networkless_read_only_container(self):
        with tempfile.TemporaryDirectory() as source:
            captured = {}

            def fake_runner(command, **kwargs):
                captured["command"] = command
                captured["kwargs"] = kwargs
                return subprocess.CompletedProcess(command, 0, stdout=b'{"ok":true,"result":{"phase":"request"}}\n', stderr=b"private stderr")

            result = run_sandbox_phase(source, {"schema_version": 1}, image=IMAGE, runner=fake_runner)
            command = captured["command"]
            joined = " ".join(command)
            self.assertEqual(result, {"ok": True, "result": {"phase": "request"}})
            self.assertIn("--interactive", command)
            self.assertIn("--network", command)
            self.assertEqual(command[command.index("--network") + 1], "none")
            for required in ("--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                             "--pids-limit=64", "--memory=512m", "--cpus=1", "--user=65532:65532"):
                self.assertIn(required, command)
            self.assertIn("readonly", joined)
            self.assertIn("noexec,nosuid,nodev", joined)
            self.assertIn("tools.agent_runtime.infrastructure_developer_sandbox", joined)
            self.assertEqual(captured["kwargs"]["timeout"], 60)
            self.assertTrue(captured["kwargs"]["capture_output"])
            self.assertFalse(captured["kwargs"]["check"])
            self.assertNotIn("env", captured["kwargs"])
            for forbidden in ("CLOUDFLARE_API_TOKEN", "GITHUB_TOKEN", "GITHUB_ENV",
                              "GITHUB_OUTPUT", "docker.sock", "--env-file"):
                self.assertNotIn(forbidden, joined)

    def test_rejects_mutable_container_image_before_invoking_docker(self):
        with tempfile.TemporaryDirectory() as source:
            called = []
            with self.assertRaises(HostBoundaryError):
                run_sandbox_phase(source, {}, image="python:3.12-slim",
                                  runner=lambda *a, **k: called.append(True))
            self.assertEqual(called, [])

    def test_rejects_oversized_input_before_invoking_docker(self):
        with tempfile.TemporaryDirectory() as source:
            called = []
            with self.assertRaises(HostBoundaryError):
                run_sandbox_phase(source, {"payload": "x" * (1024 * 1024)},
                                  image=IMAGE, runner=lambda *a, **k: called.append(True))
            self.assertEqual(called, [])

    def test_rejects_duplicate_json_keys_and_extra_stdout(self):
        with tempfile.TemporaryDirectory() as source:
            for stdout in (
                b'{"ok":true,"ok":false,"result":{}}\n',
                b'{"ok":true,"result":{}}\nextra\n',
                b'{"ok":true,"result":{}}',
            ):
                with self.subTest(stdout=stdout):
                    with self.assertRaises(HostBoundaryError):
                        run_sandbox_phase(
                            source, {}, image=IMAGE,
                            runner=lambda command, **kwargs: subprocess.CompletedProcess(command, 0, stdout, b""),
                        )

    def test_unexpected_nonzero_exit_handler_error_is_sanitized(self):
        class BrokenCompleted:
            returncode = 1
            @property
            def stdout(self):
                raise RuntimeError("private worker output")
            @property
            def stderr(self):
                return b"private stderr"

        with tempfile.TemporaryDirectory() as source:
            with self.assertRaises(HostBoundaryError) as caught:
                run_sandbox_phase(
                    source, {}, image=IMAGE,
                    runner=lambda command, **kwargs: BrokenCompleted(),
                )
        self.assertEqual(caught.exception.safe_diagnostic_code, "sandbox_failure_handler_error")
        self.assertNotIn("private worker output", str(caught.exception))
        self.assertNotIn("private stderr", str(caught.exception))

    def test_sandbox_failure_and_timeout_are_sanitized(self):
        with tempfile.TemporaryDirectory() as source:
            with self.assertRaises(HostBoundaryError) as failed:
                run_sandbox_phase(
                    source, {}, image=IMAGE,
                    runner=lambda command, **kwargs: subprocess.CompletedProcess(command, 17, b"private patch", b"secret trace"),
                )
            self.assertEqual(failed.exception.safe_diagnostic_code, "sandbox_process_failed")
            with self.assertRaises(HostBoundaryError) as worker_failed:
                run_sandbox_phase(
                    source, {}, image=IMAGE,
                    runner=lambda command, **kwargs: subprocess.CompletedProcess(
                        command, 1,
                        b'{"ok":false,"diagnostic_code":"infra_developer_context_invalid"}\n',
                        b"private traceback",
                    ),
                )
            self.assertEqual(worker_failed.exception.safe_diagnostic_code, "infra_developer_context_invalid")
            self.assertNotIn("private", str(worker_failed.exception))
            with self.assertRaises(HostBoundaryError) as timed_out:
                def timeout(*args, **kwargs):
                    raise subprocess.TimeoutExpired(args[0], kwargs["timeout"], output=b"private patch")
                run_sandbox_phase(source, {}, image=IMAGE, runner=timeout)
            self.assertEqual(timed_out.exception.safe_diagnostic_code, "sandbox_timeout")




class PinnedSourceSnapshotTests(unittest.TestCase):
    def _git(self, root, *args):
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True, check=True, timeout=10,
        ).stdout.decode("utf-8").strip()

    def test_reads_only_committed_planner_paths_not_dirty_worktree_or_git_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tools/agent_runtime").mkdir(parents=True)
            (root / "tests/agent_runtime").mkdir(parents=True)
            (root / "tools/agent_runtime/read.py").write_text("PINNED = 1\n", encoding="utf-8")
            (root / "tests/agent_runtime/write.py").write_text("VALUE = 1\n", encoding="utf-8")
            self._git(root, "init", "-b", "main")
            self._git(root, "config", "user.email", "ci@example.invalid")
            self._git(root, "config", "user.name", "CI")
            self._git(root, "add", "tools/agent_runtime/read.py", "tests/agent_runtime/write.py")
            self._git(root, "commit", "-m", "fixture")
            source_sha = self._git(root, "rev-parse", "HEAD")
            (root / "tools/agent_runtime/read.py").write_text("MUTATED = 2\n", encoding="utf-8")
            (root / ".env").write_text("SHOULD_NOT_BE_READ\n", encoding="utf-8")
            task = {
                "domain": "infrastructure", "repository": "RelictSNG/Humshri-GPT",
                "issue_number": 41, "state": "open", "labels": ["documentation", "github_actions"],
                "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/41",
                "updated_at": "2026-12-31T00:00:00Z",
                "title": "[INFRA-PLANNER] Synthetic Git tree test", "body": "Synthetic.",
                "source_sha": source_sha, "scope_paths": ["tests/agent_runtime/write.py"],
                "source_paths": ["tools/agent_runtime/read.py"],
                "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            }
            identity = {
                "domain": "infrastructure", "repository": task["repository"], "issue_number": 41,
                "updated_at": task["updated_at"], "source_sha": source_sha,
                "scope_paths": sorted(task["scope_paths"]), "source_paths": sorted(task["source_paths"]), "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            }
            plan = {
                "domain": "infrastructure", "issue_number": 41, "decision": "READY",
                "source_sha": source_sha, "scope_paths": ["tests/agent_runtime/write.py"],
                "source_paths": ["tools/agent_runtime/read.py"],
                "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
                "task_fingerprint": digest(identity), "summary": "Synthetic Git tree test.",
                "block_reason_code": "none",
            }
            rows = _checkout_snapshot(root, source_sha, task, plan)
            self.assertEqual([row["path"] for row in rows], [
                "tests/agent_runtime/write.py", "tools/agent_runtime/read.py",
            ])
            read_row = next(row for row in rows if row["path"].endswith("read.py"))
            self.assertEqual(read_row["content"], "PINNED = 1\n")
            self.assertEqual(read_row["commit_sha"], source_sha)
            self.assertNotIn(".env", [row["path"] for row in rows])

    def test_rejects_oversized_git_blob_before_reading_its_contents(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tools/agent_runtime").mkdir(parents=True)
            (root / "tests/agent_runtime").mkdir(parents=True)
            (root / "tools/agent_runtime/read.py").write_text("PINNED = 1\n", encoding="utf-8")
            (root / "tests/agent_runtime/write.py").write_text("VALUE = 1\n", encoding="utf-8")
            large_path = root / "tests/agent_runtime/large.py"
            large_path.write_bytes(b"x" * (128 * 1024 + 1))
            self._git(root, "init", "-b", "main")
            self._git(root, "config", "user.email", "ci@example.invalid")
            self._git(root, "config", "user.name", "CI")
            self._git(root, "add", ".")
            self._git(root, "commit", "-m", "oversized blob fixture")
            source_sha = self._git(root, "rev-parse", "HEAD")
            large_blob_sha = self._git(root, "rev-parse", f"{source_sha}:tests/agent_runtime/large.py")
            task = {
                "domain": "infrastructure", "repository": "RelictSNG/Humshri-GPT",
                "issue_number": 42, "state": "open", "labels": ["documentation", "github_actions"],
                "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/42",
                "updated_at": "2026-12-31T00:00:00Z",
                "title": "[INFRA-PLANNER] Oversized Git blob test", "body": "Synthetic.",
                "source_sha": source_sha, "scope_paths": ["tests/agent_runtime/write.py"],
                "source_paths": ["tests/agent_runtime/large.py"],
                "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            }
            identity = {
                "domain": "infrastructure", "repository": task["repository"], "issue_number": 42,
                "updated_at": task["updated_at"], "source_sha": source_sha,
                "scope_paths": sorted(task["scope_paths"]), "source_paths": sorted(task["source_paths"]), "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            }
            plan = {
                "domain": "infrastructure", "issue_number": 42, "decision": "READY",
                "source_sha": source_sha, "scope_paths": task["scope_paths"],
                "source_paths": task["source_paths"], "task_fingerprint": digest(identity),
                "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
                "summary": "Reject oversized source before reading its blob.",
                "block_reason_code": "none",
            }
            with patch("tools.ci.infrastructure_developer_host.subprocess.run", wraps=subprocess.run) as run:
                with self.assertRaises(HostBoundaryError) as caught:
                    _checkout_snapshot(root, source_sha, task, plan)
            self.assertEqual(caught.exception.safe_diagnostic_code, "source_blob_too_large")
            commands = [call.args[0] for call in run.call_args_list]
            self.assertTrue(any(command[3:5] == ["cat-file", "-s"] for command in commands))
            self.assertFalse(any(
                command[3:5] == ["cat-file", "blob"] and command[5] == large_blob_sha
                for command in commands
            ))


    def test_rejects_checkout_head_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tools/agent_runtime").mkdir(parents=True)
            (root / "tests/agent_runtime").mkdir(parents=True)
            (root / "tools/agent_runtime/read.py").write_text("PINNED = 1\n", encoding="utf-8")
            (root / "tests/agent_runtime/write.py").write_text("VALUE = 1\n", encoding="utf-8")
            self._git(root, "init", "-b", "main")
            self._git(root, "config", "user.email", "ci@example.invalid")
            self._git(root, "config", "user.name", "CI")
            self._git(root, "add", ".")
            self._git(root, "commit", "-m", "fixture")
            source_sha = self._git(root, "rev-parse", "HEAD")
            task = {
                "domain": "infrastructure", "repository": "RelictSNG/Humshri-GPT",
                "issue_number": 41, "state": "open", "labels": ["documentation", "github_actions"],
                "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/41",
                "updated_at": "2026-12-31T00:00:00Z",
                "title": "[INFRA-PLANNER] Synthetic Git tree test", "body": "Synthetic.",
                "source_sha": source_sha, "scope_paths": ["tests/agent_runtime/write.py"],
                "source_paths": ["tools/agent_runtime/read.py"],
                "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            }
            identity = {
                "domain": "infrastructure", "repository": task["repository"], "issue_number": 41,
                "updated_at": task["updated_at"], "source_sha": source_sha,
                "scope_paths": sorted(task["scope_paths"]), "source_paths": sorted(task["source_paths"]), "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            }
            plan = {
                "domain": "infrastructure", "issue_number": 41, "decision": "READY",
                "source_sha": source_sha, "scope_paths": ["tests/agent_runtime/write.py"],
                "source_paths": ["tools/agent_runtime/read.py"],
                "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
                "task_fingerprint": digest(identity), "summary": "Synthetic Git tree test.",
                "block_reason_code": "none",
            }
            with self.assertRaises(HostBoundaryError) as caught:
                _checkout_snapshot(root, "0" * 40, task, plan)
            self.assertEqual(caught.exception.safe_diagnostic_code, "source_commit_mismatch")


    def test_rejects_symlink_tree_entries(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tools/agent_runtime").mkdir(parents=True)
            (root / "tests/agent_runtime").mkdir(parents=True)
            (root / "tools/agent_runtime/read.py").write_text("PINNED = 1\n", encoding="utf-8")
            (root / "tests/agent_runtime/write.py").write_text("VALUE = 1\n", encoding="utf-8")
            os.symlink("read.py", root / "tools/agent_runtime/link.py")
            self._git(root, "init", "-b", "main")
            self._git(root, "config", "user.email", "ci@example.invalid")
            self._git(root, "config", "user.name", "CI")
            self._git(root, "add", ".")
            self._git(root, "commit", "-m", "fixture")
            source_sha = self._git(root, "rev-parse", "HEAD")
            task = {
                "domain": "infrastructure", "repository": "RelictSNG/Humshri-GPT",
                "issue_number": 41, "state": "open", "labels": ["documentation", "github_actions"],
                "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/41",
                "updated_at": "2026-12-31T00:00:00Z",
                "title": "[INFRA-PLANNER] Synthetic symlink test", "body": "Synthetic.",
                "source_sha": source_sha, "scope_paths": ["tests/agent_runtime/write.py"],
                "source_paths": ["tools/agent_runtime/link.py"],
                "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            }
            identity = {
                "domain": "infrastructure", "repository": task["repository"], "issue_number": 41,
                "updated_at": task["updated_at"], "source_sha": source_sha,
                "scope_paths": sorted(task["scope_paths"]), "source_paths": sorted(task["source_paths"]), "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            }
            plan = {
                "domain": "infrastructure", "issue_number": 41, "decision": "READY",
                "source_sha": source_sha, "scope_paths": task["scope_paths"],
                "source_paths": task["source_paths"], "task_fingerprint": digest(identity),
                "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
                "summary": "Synthetic symlink test.", "block_reason_code": "none",
            }
            with self.assertRaises(HostBoundaryError) as caught:
                _checkout_snapshot(root, source_sha, task, plan)
            self.assertEqual(caught.exception.safe_diagnostic_code, "source_git_object_invalid")


class DockerIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("HUMSHRI_DOCKER_INTEGRATION") == "1", "Docker integration is enabled only for the host-boundary PR")
    def test_real_container_has_no_network_or_writable_source_or_host_secrets(self):
        with tempfile.TemporaryDirectory() as source:
            # Docker runs as UID 65532; TemporaryDirectory defaults to 0700.
            os.chmod(source, 0o755)
            package = Path(source) / "tools" / "agent_runtime"
            package.mkdir(parents=True)
            os.chmod(Path(source) / "tools", 0o755)
            os.chmod(package, 0o755)
            (Path(source) / "tools" / "__init__.py").write_text("", encoding="utf-8")
            (Path(source) / "tools" / "agent_runtime" / "__init__.py").write_text("", encoding="utf-8")
            worker = r'''
import json
import os
import socket
import sys
stage = "module_startup"
def diagnostic_hook(exc_type, exc_value, traceback):
    sys.stderr.write("HUMSHRI_SANDBOX_DIAGNOSTIC=" + stage + "\n")
sys.excepthook = diagnostic_hook
stage = "network_probe"
network_blocked = True
try:
    connection = socket.create_connection(("1.1.1.1", 443), timeout=1)
    connection.close()
    network_blocked = False
except OSError:
    pass
stage = "readonly_probe"
source_readonly = False
try:
    with open("/workspace/source-write-probe", "w", encoding="utf-8") as stream:
        stream.write("unexpected")
except OSError:
    source_readonly = True
stage = "tmpfs_probe"
with open("/tmp/sandbox-write-probe", "w", encoding="utf-8") as stream:
    stream.write("tmpfs")
stage = "environment_probe"
secret_env_absent = not any(
    key.startswith(("GITHUB_", "HUMSHRI_", "CLOUDFLARE_"))
    for key in os.environ
)
stage = "unknown"
payload = json.load(sys.stdin)
print(json.dumps({
    "ok": True,
    "result": {
        "phase": payload["phase"],
        "network_blocked": network_blocked,
        "source_readonly": source_readonly,
        "tmpfs_writable": os.path.exists("/tmp/sandbox-write-probe"),
        "secret_env_absent": secret_env_absent,
    },
}, separators=(",", ":")))
'''
            sitecustomize = "import sys" + chr(10) + "sys.excepthook = lambda *args: sys.stderr.write('HUMSHRI_SANDBOX_DIAGNOSTIC=module_startup' + chr(10))" + chr(10)
            (Path(source) / "sitecustomize.py").write_text(sitecustomize, encoding="utf-8")
            os.chmod(Path(source) / "sitecustomize.py", 0o644)
            worker_path = package / "infrastructure_developer_sandbox.py"
            worker_path.write_text(worker, encoding="utf-8")
            os.chmod(worker_path, 0o644)
            result = run_sandbox_phase(
                source, {"schema_version": 1, "phase": "request"},
                image=PINNED_PYTHON_IMAGE,
            )
            outcome = result["result"]
            self.assertTrue(outcome["network_blocked"])
            self.assertTrue(outcome["source_readonly"])
            self.assertTrue(outcome["tmpfs_writable"])
            self.assertTrue(outcome["secret_env_absent"])
            self.assertFalse((Path(source) / "source-write-probe").exists())


class ExactIssueRevalidationAdapterTests(unittest.TestCase):
    def _inputs(self):
        task, plan, _, _ = ReviewerEnvelopeBuilderTests()._inputs()
        return task, plan

    def test_binds_private_validator_to_original_task_and_accepts_exact_refetch(self):
        task, plan = self._inputs()
        paths = []
        def fetch(path):
            paths.append(path)
            return {"status": 200}
        def private_revalidate(fetch_response, original_task):
            self.assertIs(fetch_response, fetch)
            self.assertIs(original_task, task)
            response = fetch_response(f"/repos/{original_task['repository']}/issues/{original_task['issue_number']}")
            self.assertEqual(response["status"], 200)
            return dict(task)
        callback = make_exact_issue_revalidator(fetch, private_revalidate)
        self.assertTrue(callback(task, plan))
        self.assertEqual(paths, ["/repos/RelictSNG/Humshri-GPT/issues/293"])

    def test_rejects_any_refetched_identity_or_manifest_change(self):
        task, plan = self._inputs()
        for field, value in (
            ("labels", ["documentation"]),
            ("updated_at", "2026-12-31T17:00:00Z"),
            ("title", "[INFRA-PLANNER] changed"),
            ("body", "changed body"),
            ("source_sha", "f" * 40),
            ("scope_paths", ["tools/agent_runtime/other.py"]),
        ):
            def private_revalidate(_fetch, original_task, field=field, value=value):
                refreshed = {key: item for key, item in original_task.items() if key != "domain"}
                refreshed[field] = value
                return refreshed
            callback = make_exact_issue_revalidator(lambda _: None, private_revalidate)
            with self.subTest(field=field):
                self.assertFalse(callback(task, plan))

    def test_environment_factory_removes_token_before_returning_revalidator(self):
        task, plan = self._inputs()
        environment = {"HUMSHRI_ISSUE_READ_TOKEN": "ghp_" + "x" * 36}
        paths = []
        def private_revalidate(fetch_response, original_task):
            response = fetch_response(f"/repos/{original_task['repository']}/issues/{original_task['issue_number']}")
            paths.append(response["url"])
            return dict(original_task)
        expected_url = "https://api.github.com/repos/RelictSNG/Humshri-GPT/issues/293"
        # Exercise the real token-popping adapter without any external network.
        with patch("tools.ci.github_issue_read_adapter.urllib.request.build_opener") as build_opener:
            client = build_opener.return_value
            response = client.open.return_value
            response.status = 200
            response.geturl.return_value = expected_url
            response.headers = {}
            response.read.return_value = b"{}"
            callback = make_environment_issue_revalidator(environment, private_revalidate)
            self.assertNotIn("HUMSHRI_ISSUE_READ_TOKEN", environment)
            self.assertTrue(callback(task, plan))
            client.open.assert_called_once()
            request = client.open.call_args.args[0]
            self.assertEqual(request.full_url, expected_url)
            self.assertEqual(request.get_method(), "GET")
            response.close.assert_called_once()
        self.assertEqual(paths, [expected_url])

    def test_exact_revalidator_accepts_private_validator_domain_marker(self):
        task, plan = self._inputs()
        callback = make_exact_issue_revalidator(
            lambda _path: None,
            lambda _fetch, original_task: dict(original_task),
        )
        self.assertTrue(callback(task, plan))

    def test_exact_revalidator_rejects_wrong_private_domain_marker(self):
        task, plan = self._inputs()
        def wrong_domain(_fetch, original_task):
            refreshed = dict(original_task)
            refreshed["domain"] = "application"
            return refreshed
        callback = make_exact_issue_revalidator(lambda _path: None, wrong_domain)
        self.assertFalse(callback(task, plan))

    def test_propagates_private_validator_transport_or_contract_failure(self):
        task, plan = self._inputs()
        def fail(_fetch, _task):
            raise RuntimeError("private response details must not escape")
        callback = make_exact_issue_revalidator(lambda _: None, fail)
        with self.assertRaises(RuntimeError):
            callback(task, plan)


class ProposalPipelineTests(unittest.TestCase):
    def setUp(self):
        self.task = {
            "domain": "infrastructure", "repository": "RelictSNG/Humshri-GPT",
            "issue_number": 999, "state": "open", "labels": ["documentation", "github_actions"],
            "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/999",
            "updated_at": "2026-12-31T00:00:00Z",
            "title": "[INFRA-PLANNER] Synthetic host boundary test",
            "body": "Synthetic-only contract test.", "source_sha": "1" * 40,
            "scope_paths": ["tools/agent_runtime/example.py"],
            "source_paths": ["tools/agent_runtime/readme.py"],
            "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
        }
        identity = {
            "domain": "infrastructure", "repository": self.task["repository"],
            "issue_number": self.task["issue_number"], "updated_at": self.task["updated_at"],
            "source_sha": self.task["source_sha"],
            "scope_paths": sorted(self.task["scope_paths"]),
            "source_paths": sorted(self.task["source_paths"]), "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
        }
        self.plan = {
            "domain": "infrastructure", "issue_number": 999, "decision": "READY",
            "source_sha": "1" * 40, "task_fingerprint": digest(identity),
            "scope_paths": ["tools/agent_runtime/example.py"],
            "source_paths": ["tools/agent_runtime/readme.py"],
            "schema_version": 1, "acceptance_criteria": [], "external_gate_ids": [],
            "summary": "Synthetic-only test plan.", "block_reason_code": "none",
        }
        self.files = [{"path": "tools/agent_runtime/example.py", "content": "private source"}]

    def _sandbox(self, events):
        calls = {"count": 0}
        def sandbox(envelope):
            calls["count"] += 1
            if envelope["phase"] == "request":
                events.append("sandbox-request")
                return request_result(self.task, self.plan)
            if envelope["phase"] == "response":
                events.append("sandbox-response")
                return proposal_result(self.task, self.plan)
            events.append("sandbox-candidate")
            return candidate_result(self.task, self.plan)
        return sandbox

    def _v2_task_plan(self, criteria=None, gates=None):
        task = dict(self.task)
        task.update({
            "schema_version": 2,
            "acceptance_criteria": criteria if criteria is not None else ["All tests pass", "No network access"],
            "external_gate_ids": gates if gates is not None else ["physical_device"],
        })
        identity = {
            "domain": "infrastructure", "repository": task["repository"],
            "issue_number": task["issue_number"], "updated_at": task["updated_at"],
            "source_sha": task["source_sha"],
            "scope_paths": sorted(task["scope_paths"]),
            "source_paths": sorted(task["source_paths"]),
            "schema_version": task["schema_version"],
            "acceptance_criteria": task["acceptance_criteria"],
            "external_gate_ids": task["external_gate_ids"],
        }
        plan = dict(self.plan)
        plan.update({
            "schema_version": 2,
            "acceptance_criteria": list(task["acceptance_criteria"]),
            "external_gate_ids": list(task["external_gate_ids"]),
            "task_fingerprint": hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest(),
        })
        return task, plan

    def test_manifest_v2_criteria_and_external_gates_are_accepted_and_bound(self):
        task, plan = self._v2_task_plan()
        _validate_host_task_plan(task, plan)
        changed = dict(plan)
        changed["acceptance_criteria"] = ["model substituted this"]
        with self.assertRaises(HostBoundaryError) as caught:
            _validate_host_task_plan(task, changed)
        self.assertEqual(caught.exception.safe_diagnostic_code, "host_manifest_plan_mismatch")

    def test_host_rejects_boolean_version_in_plan_request_and_proposal(self):
        changed = dict(self.plan)
        changed["schema_version"] = True
        with self.assertRaises(HostBoundaryError):
            _validate_host_task_plan(self.task, changed)

        request_wrapped = request_result(self.task, self.plan)
        request = request_wrapped["result"]["request"]
        request["task_manifest_version"] = True
        request["request_sha256"] = digest({key: value for key, value in request.items() if key != "request_sha256"})
        request_wrapped["result"]["request_sha256"] = request["request_sha256"]
        with self.assertRaises(HostBoundaryError):
            _validate_request(request_wrapped, self.task, self.plan)

        proposal_wrapped = proposal_result(self.task, self.plan)
        proposal = proposal_wrapped["result"]["proposal"]
        proposal["task_manifest_version"] = True
        proposal_wrapped["result"]["proposal_sha256"] = digest(proposal)
        with self.assertRaises(HostBoundaryError):
            _validate_proposal(proposal_wrapped, self.task, self.plan)

    def test_manifest_v2_fingerprint_matches_private_ascii_escaping_for_unicode(self):
        task, plan = self._v2_task_plan(criteria=["Критерии выполнены", "Prüfung bestanden"])
        _validate_host_task_plan(task, plan)

    def test_manifest_v2_rejects_noncanonical_unicode_and_boolean_version(self):
        for criteria, version in ((["line\nfeed"], 2), (["lone\ud800surrogate"], 2), (["valid"], True)):
            task, plan = self._v2_task_plan(criteria=["valid"])
            task["schema_version"] = version
            task["acceptance_criteria"] = criteria
            plan["schema_version"] = version
            plan["acceptance_criteria"] = criteria
            with self.subTest(criteria=repr(criteria), version=version):
                with self.assertRaises(HostBoundaryError) as caught:
                    _validate_host_task_plan(task, plan)
                self.assertEqual(caught.exception.safe_diagnostic_code, "host_manifest_invalid")

    def test_calls_inference_once_revalidates_and_stores_only_after_proposal_validation(self):
        events = []
        stored = []
        def revalidate(task, plan):
            events.append("revalidate")
            return True
        def infer(request):
            events.append("infer")
            self.assertEqual(request["request_sha256"], request_result(self.task, self.plan)["result"]["request_sha256"])
            return {"schema_version": 1, "request_sha256": request["request_sha256"], "tool_calls": [{"name": "submit_edits"}]}
        def store(proposal):
            events.append("store")
            stored.append(proposal)
            return {"receipt_id": "private-receipt-1"}
        def reviewer_gate(task, plan, proposal, candidate_rows):
            events.append("reviewer-gate")
            return {
                "status": "candidate_review_approved", "reviewer_envelope_sha256": "a" * 64,
                "review_sha256": "b" * 64, "criterion_coverage": [],
                "candidate_tests_run": 21,
            }
        result = run_proposal_pipeline(
            self.task, self.plan, self.files, sandbox=self._sandbox(events),
            infer=infer, revalidate=revalidate, store=store, reviewer_gate=reviewer_gate,
        )
        self.assertEqual(events, ["revalidate", "sandbox-request", "revalidate", "infer", "revalidate",
                                  "sandbox-response", "sandbox-candidate", "revalidate", "reviewer-gate",
                                  "revalidate", "store"])
        self.assertEqual(len(stored), 1)
        self.assertEqual(result["status"], "stored")
        self.assertEqual(result["receipt_id"], "private-receipt-1")
        self.assertEqual(result["proposal_sha256"], digest(stored[0]))
        self.assertTrue(result["candidate_review_approved"])
        self.assertFalse(result["task_acceptance_complete"])
        self.assertNotIn("patch", result)

    def test_draft_publisher_runs_after_review_and_prevents_sink(self):
        events = []
        def reviewer_gate(task, plan, proposal, candidate_rows):
            events.append("reviewer")
            return {
                "status": "candidate_review_approved", "reviewer_envelope_sha256": "a" * 64,
                "review_sha256": "b" * 64, "criterion_coverage": [],
                "candidate_tests_run": 21,
                "reviewer_input_envelope": {"candidate_snapshot_sha256": "c" * 64},
                "reviewer_result": {"phase": "reviewer-result"},
                "test_evidence": {"exit_code": 0},
            }
        def publish(task, plan, proposal, receipt):
            events.append("attest-publish")
            self.assertEqual(receipt["reviewer_result"]["phase"], "reviewer-result")
            return {
                "title": "Infrastructure: synthetic", "body": "Draft only",
                "draft": True, "auto_merge": False,
                "task_acceptance_complete": False, "attestation_sha256": "d" * 64,
            }
        result = run_proposal_pipeline(
            self.task, self.plan, self.files, sandbox=self._sandbox(events),
            infer=lambda request: {
                "schema_version": 1, "request_sha256": request["request_sha256"],
                "tool_calls": [{"name": "submit_edits"}],
            },
            revalidate=lambda *_: True,
            store=lambda proposal: events.append("store"),
            reviewer_gate=reviewer_gate, draft_publisher=publish,
        )
        self.assertEqual(result["status"], "draft_ready")
        self.assertTrue(result["publication"]["draft"])
        self.assertFalse(result["publication"]["auto_merge"])
        self.assertNotIn("store", events)
        self.assertEqual(events[-1], "attest-publish")

    def test_invalid_draft_metadata_fails_closed_without_private_sink(self):
        events = []
        def reviewer_gate(task, plan, proposal, candidate_rows):
            return {
                "status": "candidate_review_approved", "reviewer_envelope_sha256": "a" * 64,
                "review_sha256": "b" * 64, "criterion_coverage": [],
                "candidate_tests_run": 21,
                "reviewer_input_envelope": {}, "reviewer_result": {}, "test_evidence": {},
            }
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=self._sandbox(events),
                infer=lambda request: {
                    "schema_version": 1, "request_sha256": request["request_sha256"],
                    "tool_calls": [{"name": "submit_edits"}],
                },
                revalidate=lambda *_: True,
                store=lambda proposal: events.append("store"),
                reviewer_gate=reviewer_gate,
                draft_publisher=lambda *_: {
                    "title": "not draft", "body": "unsafe",
                    "draft": False, "auto_merge": True,
                    "task_acceptance_complete": True, "attestation_sha256": "c" * 64,
                },
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "draft_publisher_result_invalid")
        self.assertNotIn("store", events)

    def test_missing_reviewer_gate_fails_closed_before_private_sink(self):
        events = []
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=self._sandbox(events),
                infer=lambda request: {
                    "schema_version": 1, "request_sha256": request["request_sha256"],
                    "tool_calls": [{"name": "submit_edits"}],
                },
                revalidate=lambda *_: True,
                store=lambda proposal: events.append("store"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "reviewer_adapter_missing")
        self.assertNotIn("store", events)
        self.assertEqual(events[-1], "sandbox-candidate")

    def test_plan_cannot_expand_task_scope_before_sandbox_or_private_source_access(self):
        events = []
        expanded = dict(self.plan)
        expanded["scope_paths"] = ["tools/agent_runtime/not-authorized.py"]
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, expanded, self.files, sandbox=self._sandbox(events),
                infer=lambda request: events.append("infer"),
                revalidate=lambda *_: True, store=lambda proposal: events.append("store"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "host_task_scope_invalid")
        self.assertEqual(events, [])

    def test_stale_task_fingerprint_is_rejected_before_sandbox(self):
        events = []
        stale = dict(self.plan)
        stale["task_fingerprint"] = "0" * 64
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, stale, self.files, sandbox=self._sandbox(events),
                infer=lambda request: events.append("infer"),
                revalidate=lambda *_: True, store=lambda proposal: events.append("store"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "host_task_fingerprint_mismatch")
        self.assertEqual(events, [])

    def test_stale_before_inference_prevents_inference_and_sink(self):
        events = []
        def revalidate(task, plan):
            events.append("revalidate")
            return False
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=self._sandbox(events),
                infer=lambda request: events.append("infer"),
                revalidate=revalidate, store=lambda proposal: events.append("store"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "task_stale")
        self.assertEqual(events, ["revalidate"])

    def test_stale_after_inference_prevents_sink(self):
        events = []
        checks = iter([True, True, False])
        def revalidate(task, plan):
            events.append("revalidate")
            return next(checks)
        with self.assertRaises(HostBoundaryError):
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=self._sandbox(events),
                infer=lambda request: events.append("infer") or {
                    "schema_version": 1,
                    "request_sha256": request["request_sha256"],
                    "tool_calls": [{"name": "submit_edits"}],
                },
                revalidate=revalidate, store=lambda proposal: events.append("store"),
            )
        self.assertNotIn("store", events)

    def test_stale_before_reviewer_prevents_reviewer_and_publisher(self):
        events = []
        checks = iter([True, True, True, False])
        def revalidate(*_):
            events.append("revalidate")
            return next(checks)
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=self._sandbox(events),
                infer=lambda request: {
                    "schema_version": 1, "request_sha256": request["request_sha256"],
                    "tool_calls": [{"name": "submit_edits"}],
                },
                revalidate=revalidate, store=lambda proposal: events.append("store"),
                reviewer_gate=lambda *_: events.append("reviewer"),
                draft_publisher=lambda *_: events.append("publisher"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "task_stale")
        self.assertNotIn("reviewer", events)
        self.assertNotIn("publisher", events)
        self.assertNotIn("store", events)

    def test_stale_before_attestor_and_draft_publisher_prevents_publication(self):
        events = []
        checks = iter([True, True, True, True, False])
        def revalidate(*_):
            events.append("revalidate")
            return next(checks)
        def reviewer_gate(*_):
            events.append("reviewer")
            return {
                "status": "candidate_review_approved", "reviewer_envelope_sha256": "a" * 64,
                "review_sha256": "b" * 64, "criterion_coverage": [],
                "candidate_tests_run": 21,
                "reviewer_input_envelope": {"candidate_snapshot_sha256": "c" * 64},
                "reviewer_result": {"phase": "reviewer-result"}, "test_evidence": {"exit_code": 0},
            }
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=self._sandbox(events),
                infer=lambda request: {
                    "schema_version": 1, "request_sha256": request["request_sha256"],
                    "tool_calls": [{"name": "submit_edits"}],
                },
                revalidate=revalidate, store=lambda proposal: events.append("store"),
                reviewer_gate=reviewer_gate,
                draft_publisher=lambda *_: events.append("publisher"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "task_stale")
        self.assertIn("reviewer", events)
        self.assertNotIn("publisher", events)
        self.assertNotIn("store", events)

    def test_inference_failure_is_not_retried_and_never_stores(self):
        events = []
        def infer(request):
            events.append("infer")
            raise RuntimeError("sensitive provider response")
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=self._sandbox(events),
                infer=infer, revalidate=lambda *_: True,
                store=lambda proposal: events.append("store"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "inference_failed")
        self.assertEqual(events.count("infer"), 1)
        self.assertNotIn("store", events)

    def test_candidate_snapshot_digest_mismatch_never_reaches_sink(self):
        events = []
        def sandbox(envelope):
            if envelope["phase"] == "request":
                return request_result(self.task, self.plan)
            result = proposal_result(self.task, self.plan)
            proposal = result["result"]["proposal"]
            proposal["candidate_snapshot_sha256"] = "0" * 64
            result["result"]["proposal_sha256"] = digest(proposal)
            return result
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=sandbox,
                infer=lambda request: {"schema_version": 1, "request_sha256": request["request_sha256"], "tool_calls": [{"name": "submit_edits"}]},
                revalidate=lambda *_: True,
                store=lambda proposal: events.append("store"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "sandbox_proposal_identity_invalid")
        self.assertEqual(events, [])

    def test_candidate_snapshot_manifest_cannot_expand_write_scope(self):
        events = []
        def sandbox(envelope):
            if envelope["phase"] == "request":
                return request_result(self.task, self.plan)
            result = proposal_result(self.task, self.plan)
            proposal = result["result"]["proposal"]
            row = {"path": "tools/agent_runtime/outside.py", "size": 20, "sha256": "9" * 64}
            proposal["validation"]["files"] = [row["path"]]
            proposal["validation"]["preflight"]["files"] = [row]
            proposal["candidate_snapshot_sha256"] = digest([row])
            result["result"]["proposal_sha256"] = digest(proposal)
            return result
        with self.assertRaises(HostBoundaryError) as caught:
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=sandbox,
                infer=lambda request: {"schema_version": 1, "request_sha256": request["request_sha256"], "tool_calls": [{"name": "submit_edits"}]},
                revalidate=lambda *_: True,
                store=lambda proposal: events.append("store"),
            )
        self.assertEqual(caught.exception.safe_diagnostic_code, "sandbox_candidate_manifest_invalid")
        self.assertEqual(events, [])

    def test_invalid_proposal_digest_never_reaches_sink(self):
        events = []
        def sandbox(envelope):
            if envelope["phase"] == "request":
                events.append("sandbox-request")
                return request_result(self.task, self.plan)
            result = proposal_result(self.task, self.plan)
            result["result"]["proposal_sha256"] = "0" * 64
            events.append("sandbox-response")
            return result
        with self.assertRaises(HostBoundaryError):
            run_proposal_pipeline(
                self.task, self.plan, self.files, sandbox=sandbox,
                infer=lambda request: {"schema_version": 1, "request_sha256": request["request_sha256"], "tool_calls": [{"name": "submit_edits"}]},
                revalidate=lambda *_: True,
                store=lambda proposal: events.append("store"),
            )
        self.assertNotIn("store", events)


if __name__ == "__main__":
    unittest.main()
