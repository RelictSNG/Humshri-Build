from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.ci.infrastructure_draft_runner import (
    DraftRunnerError, _host_pipeline_diagnostic, _normalize_developer_tool_calls,
    make_pinned_git_fetcher, run_exact_task_draft,
)


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True,
        capture_output=True, text=True, timeout=10,
    ).stdout.strip()


class ProviderToolCallNormalizationTests(unittest.TestCase):
    def test_strips_transport_metadata_and_keeps_strict_runtime_fields(self):
        arguments = {"edits": [{"file_id": "write_01", "old_text": "old", "new_text": "new"}]}
        calls = [{
            "id": "call_123",
            "type": "function",
            "name": "submit_edits",
            "arguments": arguments,
        }]
        self.assertEqual(
            _normalize_developer_tool_calls(calls),
            [{"name": "submit_edits", "arguments": arguments}],
        )

    def test_non_mapping_call_is_preserved_for_private_validator_rejection(self):
        calls = [None, "invalid"]
        self.assertEqual(_normalize_developer_tool_calls(calls), calls)

    def test_non_sequence_tool_call_value_is_preserved(self):
        self.assertEqual(_normalize_developer_tool_calls("invalid"), "invalid")


class DraftRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        git(self.root, "init", "-q")
        git(self.root, "config", "user.email", "test@example.invalid")
        git(self.root, "config", "user.name", "Test")
        (self.root / "tools/agent_runtime").mkdir(parents=True)
        (self.root / "tools/agent_runtime/example.py").write_text("VALUE = 1\n", encoding="utf-8")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "fixture")
        self.source_sha = git(self.root, "rev-parse", "HEAD")
        self.task = {
            "repository": "RelictSNG/Humshri-GPT",
            "issue_number": 99901,
            "state": "open",
            "labels": ["documentation", "github_actions"],
            "source_url": "https://github.com/RelictSNG/Humshri-GPT/issues/99901",
            "updated_at": "2026-12-31T12:00:00Z",
            "title": "[INFRA-PLANNER] Add one-shot runner contract tests",
            "body": "Bounded test fixture.",
            "source_sha": self.source_sha,
            "scope_paths": ["tests/agent_runtime/test_example.py"],
            "source_paths": ["tools/agent_runtime/example.py"],
            "domain": "infrastructure",
            "schema_version": 2,
            "acceptance_criteria": ["Runner returns draft metadata only."],
            "external_gate_ids": ["physical_device_test"],
        }
        self.plan = {
            "domain": "infrastructure", "issue_number": 99901,
            "source_sha": self.source_sha, "decision": "READY",
            "scope_paths": ["tests/agent_runtime/test_example.py"],
            "source_paths": ["tools/agent_runtime/example.py"],
            "task_fingerprint": "a" * 64, "summary": "Add runner contract tests.",
            "block_reason_code": "none", "schema_version": 2,
            "acceptance_criteria": ["Runner returns draft metadata only."],
            "external_gate_ids": ["physical_device_test"],
        }

    def tearDown(self):
        self.temp.cleanup()

    def _invoke(self, *, host_override=None, task_override=None, revalidate_error=False):
        environment = {
            "HUMSHRI_ISSUE_READ_TOKEN": "ghp_" + "x" * 36,
            "CLOUDFLARE_ACCOUNT_ID": "a" * 32,
            "CLOUDFLARE_API_TOKEN": "cf-token-fixture",
        }
        events = []
        def fetcher(env):
            self.assertEqual(env, {"HUMSHRI_ISSUE_READ_TOKEN": "ghp_" + "x" * 36})
            env.pop("HUMSHRI_ISSUE_READ_TOKEN")
            return lambda path: {"status": 200, "url": "https://api.github.com" + path,
                                 "headers": {"Content-Type": "application/json"}, "body": b"{}"}
        def fetch_exact(fetch, number):
            events.append("fetch-exact")
            return dict(task_override or self.task)
        def revalidate_issue(fetch, task):
            events.append("revalidate-issue")
            if revalidate_error:
                raise ValueError("private issue changed")
            return dict(task)
        def plan_task(task, *, fetch_response, model):
            events.append("planner")
            self.assertEqual(fetch_response("/repos/RelictSNG/Humshri-GPT/git/commits/" + self.source_sha)["status"], 200)
            model.generate([{"role": "user", "content": "fixture"}])
            return dict(self.plan)
        class Model:
            def __init__(self, role):
                self.role = role
            def generate(self, messages, *args, **kwargs):
                events.append("model-" + self.role)
                if self.role == "@cf/zai-org/glm-4.7-flash":
                    return SimpleNamespace(tool_calls=({"name": "submit_edits", "arguments": {"edits": []}},), response="")
                return SimpleNamespace(tool_calls=(), response='{"verdict":"REJECT"}')
        def model_factory(values, model_id):
            events.append("construct-model")
            self.assertNotIn("HUMSHRI_ISSUE_READ_TOKEN", environment)
            self.assertNotIn("CLOUDFLARE_API_TOKEN", environment)
            self.assertEqual(set(values), {"CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"})
            return Model(model_id)
        def host_pipeline(task, plan, source_dir, source_sha, **kwargs):
            events.append("host-pipeline")
            kwargs["infer"]({
                "messages": [{"role": "user", "content": "fixture"}],
                "tools": [{"name": "submit_edits", "description": "d", "parameters": {"type": "object"}}],
                "tool_choice": "required", "request_sha256": "b" * 64,
            })
            kwargs["reviewer_infer"]({"fixture": True})
            return {
                "status": "draft_ready", "candidate_review_approved": True,
                "task_acceptance_complete": False, "candidate_tests_run": 24,
                "proposal_sha256": "c" * 64, "review_sha256": "d" * 64,
                "publication": {
                    "title": "Draft", "body": "physical_device_test remains pending",
                    "draft": True, "auto_merge": False, "task_acceptance_complete": False,
                    "attestation_sha256": "e" * 64,
                },
            }
        if host_override:
            host_pipeline = host_override
        with patch("tools.ci.github_issue_read_adapter.make_github_issue_fetcher", side_effect=fetcher), \
             patch("tools.ci.infrastructure_developer_host.make_exact_issue_revalidator",
                   return_value=lambda task, plan: True):
            result = run_exact_task_draft(
                issue_number=99901, source_sha=self.source_sha, environment=environment,
                source_dir=self.root, image="python:3.12-slim@sha256:" + "f" * 64,
                fetch_exact_issue=fetch_exact, revalidate_issue=revalidate_issue,
                plan_task=plan_task, host_pipeline=host_pipeline,
                model_factory=model_factory, workflow_run_id="123", workflow_run_attempt=1,
                job_id="456",
            )
        return result, events, environment

    def test_local_git_adapter_serves_only_exact_pinned_commit_tree_and_blob(self):
        fetch = make_pinned_git_fetcher(self.root, self.source_sha)
        commit_path = f"/repos/RelictSNG/Humshri-GPT/git/commits/{self.source_sha}"
        commit = fetch(commit_path)
        self.assertEqual(commit["status"], 200)
        tree_sha = __import__("json").loads(commit["body"])["tree"]["sha"]
        tree = fetch(f"/repos/RelictSNG/Humshri-GPT/git/trees/{tree_sha}?recursive=1")
        entries = __import__("json").loads(tree["body"])["tree"]
        row = next(item for item in entries if item["path"] == "tools/agent_runtime/example.py")
        blob = fetch(f"/repos/RelictSNG/Humshri-GPT/git/blobs/{row['sha']}")
        self.assertEqual(blob["status"], 200)
        with self.assertRaises(DraftRunnerError) as caught:
            fetch("/repos/RelictSNG/Humshri-GPT/issues/99901")
        self.assertEqual(caught.exception.diagnostic_code, "local_git_path_denied")
        with self.assertRaises(DraftRunnerError):
            make_pinned_git_fetcher(self.root, "0" * 40)

    def test_success_returns_bounded_draft_metadata_and_removes_credentials(self):
        result, events, environment = self._invoke()
        self.assertEqual(result["status"], "draft_ready")
        self.assertTrue(result["draft"])
        self.assertFalse(result["auto_merge"])
        self.assertFalse(result["task_acceptance_complete"])
        self.assertEqual(result["pending_external_gate_ids"], ["physical_device_test"])
        self.assertEqual(result["planner_inference_calls"], 1)
        self.assertEqual(result["developer_inference_calls"], 1)
        self.assertEqual(result["reviewer_inference_calls"], 1)
        self.assertEqual(environment, {})
        self.assertEqual(events.count("planner"), 1)
        self.assertEqual(events.count("host-pipeline"), 1)

    def test_wrong_exact_issue_or_source_pin_stops_before_model_construction(self):
        task = dict(self.task)
        task["source_sha"] = "0" * 40
        with self.assertRaises(DraftRunnerError) as caught:
            self._invoke(task_override=task)
        self.assertEqual(caught.exception.diagnostic_code, "task_identity_mismatch")

    def test_issue_is_revalidated_before_planner_inference(self):
        with self.assertRaises(DraftRunnerError) as caught:
            self._invoke(revalidate_error=True)
        self.assertEqual(caught.exception.diagnostic_code, "task_stale_before_planner")

    def test_developer_duplicate_inference_is_rejected(self):
        def host(task, plan, source_dir, source_sha, **kwargs):
            request = {
                "messages": [{"role": "user", "content": "x"}],
                "tools": [{"name": "submit_edits", "description": "d", "parameters": {"type": "object"}}],
                "tool_choice": "required", "request_sha256": "a" * 64,
            }
            kwargs["infer"](request)
            kwargs["infer"](request)
            return {}
        with self.assertRaises(DraftRunnerError) as caught:
            self._invoke(host_override=host)
        self.assertEqual(caught.exception.diagnostic_code, "host_developer_call_limit")

    def test_reviewer_duplicate_inference_is_rejected(self):
        def host(task, plan, source_dir, source_sha, **kwargs):
            kwargs["reviewer_infer"]({"fixture": True})
            kwargs["reviewer_infer"]({"fixture": True})
            return {}
        with self.assertRaises(DraftRunnerError) as caught:
            self._invoke(host_override=host)
        self.assertEqual(caught.exception.diagnostic_code, "host_reviewer_call_limit")

    def test_host_diagnostic_mapping_preserves_only_bounded_code_owned_enums(self):
        class SafeFailure(Exception):
            safe_diagnostic_code = "candidate_test_registry_unknown"

        class AdapterFailure(Exception):
            diagnostic_code = "sandbox_candidate_invalid"

        class UnsafeFailure(Exception):
            safe_diagnostic_code = "private response token=secret"

        self.assertEqual(
            _host_pipeline_diagnostic(SafeFailure("private candidate text")),
            "candidate_test_registry_unknown",
        )
        self.assertEqual(
            _host_pipeline_diagnostic(AdapterFailure("raw provider content")),
            "sandbox_candidate_invalid",
        )
        self.assertEqual(
            _host_pipeline_diagnostic(UnsafeFailure("must never appear")),
            "host_pipeline_rejected",
        )

    def test_long_private_worker_diagnostic_is_preserved_without_prefix(self):
        class SafeFailure(Exception):
            safe_diagnostic_code = "infra_developer_edit_arguments_missing_edits"
        code = _host_pipeline_diagnostic(SafeFailure("private response"))
        self.assertEqual(code, "infra_developer_edit_arguments_missing_edits")
        self.assertLessEqual(len(code), 48)
        self.assertNotIn("private response", code)

    def test_host_exception_types_are_exposed_without_messages(self):
        cases = (
            (KeyError("secret key"), "host_key_error"),
            (TypeError("secret value"), "host_type_error"),
            (ValueError("private content"), "host_value_error"),
            (TimeoutError("provider response"), "host_timeout_error"),
            (PermissionError("credential material"), "host_permission_error"),
            (RuntimeError("private candidate"), "host_runtime_error"),
        )
        for error, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(_host_pipeline_diagnostic(error), expected)
                self.assertNotIn(str(error), _host_pipeline_diagnostic(error))

    def test_no_physical_gate_is_rejected_before_planner(self):
        task = dict(self.task)
        task["external_gate_ids"] = []
        with self.assertRaises(DraftRunnerError) as caught:
            self._invoke(task_override=task)
        self.assertEqual(caught.exception.diagnostic_code, "task_identity_mismatch")


if __name__ == "__main__":
    unittest.main()
