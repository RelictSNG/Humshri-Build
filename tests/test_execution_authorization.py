"""Offline tests for the separate, fail-closed execution grant contract."""
from __future__ import annotations

import unittest

from tools.execution_authorization import evaluate_execution_authorization


def task():
    return {
        "schema_version": 1,
        "repository": "RelictSNG/Humshri-GPT",
        "task_id": "HUM-047",
        "issue_number": 47,
        "manifest_sha256": "c" * 64,
        "source_commit_sha": "a" * 40,
        "baseline_commit_sha": "b" * 40,
        "source_read_paths": ["app/src/main/AndroidManifest.xml"],
        "candidate_write_paths": ["tools/example.py"],
        "read_dependencies_satisfied": True,
        "issue_open": True,
        "stale": False,
        "superseded": False,
        "physical_device_policy_known": True,
        "requires_physical_device": True,
    }


def grant():
    return {
        "schema_version": 1,
        "authorization_id": "grant_20261229_0001",
        "task_id": "HUM-047",
        "issue_number": 47,
        "manifest_sha256": "c" * 64,
        "source_commit_sha": "a" * 40,
        "baseline_commit_sha": "b" * 40,
        "stage": "developer",
        "issued_at": 100,
        "expires_at": 200,
        "consumed": False,
        "execute": True,
        "global_execute_enabled": True,
        "zero_cost_confirmed": True,
        "one_shot_enabled": True,
        "stage_enabled": True,
        "human_approved": True,
        "lease_available": True,
        "allowed_read_paths": ["app/src/main/AndroidManifest.xml"],
        "allowed_write_paths": ["tools/example.py"],
    }


class ExecutionAuthorizationTests(unittest.TestCase):
    def evaluate(self, task_proof=None, auth_grant=None):
        return evaluate_execution_authorization(
            task_proof if task_proof is not None else task(),
            auth_grant if auth_grant is not None else grant(),
            now=150,
        )

    def test_explicit_fully_bound_grant_is_valid_but_still_requires_lease_and_consumption(self):
        result = self.evaluate()
        self.assertTrue(result["grant_valid"])
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(result["reason"], "explicit_grant_valid")
        self.assertTrue(result["physical_device_test_required"])
        self.assertTrue(result["lease_acquisition_permitted"])
        self.assertTrue(result["grant_consumption_required_after_lease"])

    def test_closed_production_gates_block_even_with_ready_like_task_proof(self):
        for key in ("execute", "global_execute_enabled", "zero_cost_confirmed",
                    "one_shot_enabled", "stage_enabled", "human_approved", "lease_available"):
            candidate = grant()
            candidate[key] = False
            with self.subTest(gate=key):
                self.assertEqual(self.evaluate(auth_grant=candidate)["reason"], "execution_gate_closed")

    def test_consumed_expired_or_future_grant_is_rejected(self):
        candidate = grant()
        candidate["consumed"] = True
        self.assertEqual(self.evaluate(auth_grant=candidate)["reason"], "grant_already_consumed")
        candidate = grant()
        candidate["expires_at"] = 150
        self.assertEqual(self.evaluate(auth_grant=candidate)["reason"], "grant_expired_or_not_yet_valid")
        candidate = grant()
        candidate["issued_at"] = 151
        self.assertEqual(self.evaluate(auth_grant=candidate)["reason"], "grant_expired_or_not_yet_valid")

    def test_grant_must_bind_exact_task_manifest_source_and_baseline(self):
        for key in ("task_id", "issue_number", "manifest_sha256",
                    "source_commit_sha", "baseline_commit_sha"):
            candidate = grant()
            candidate[key] = (
                48 if key == "issue_number" else
                "OTHER-1" if key == "task_id" else
                "d" * 64 if key == "manifest_sha256" else
                "d" * 40
            )
            with self.subTest(binding=key):
                self.assertEqual(self.evaluate(auth_grant=candidate)["reason"], "grant_task_binding_mismatch")

    def test_read_and_write_scopes_must_be_subsets_of_grant(self):
        candidate = grant()
        candidate["allowed_write_paths"] = ["tools/other.py"]
        self.assertEqual(self.evaluate(auth_grant=candidate)["reason"], "write_scope_exceeds_grant")
        candidate = grant()
        candidate["allowed_read_paths"] = ["docs/other.md"]
        self.assertEqual(self.evaluate(auth_grant=candidate)["reason"], "read_scope_exceeds_grant")

    def test_closed_stale_superseded_or_dependency_blocked_task_is_rejected(self):
        for key, value, reason in (
            ("issue_open", False, "source_issue_not_open"),
            ("stale", True, "task_stale_or_superseded"),
            ("superseded", True, "task_stale_or_superseded"),
            ("read_dependencies_satisfied", False, "dependencies_unsatisfied"),
        ):
            candidate = task()
            candidate[key] = value
            with self.subTest(proof=key):
                self.assertEqual(self.evaluate(task_proof=candidate)["reason"], reason)

    def test_unknown_physical_device_policy_blocks_and_required_test_is_preserved(self):
        candidate = task()
        candidate["physical_device_policy_known"] = False
        self.assertEqual(self.evaluate(task_proof=candidate)["reason"], "physical_device_policy_unknown")
        self.assertTrue(self.evaluate()["physical_device_test_required"])

    def test_path_traversal_and_wildcards_are_rejected(self):
        for bad_path in ("../outside.py", "/absolute.py", "tools/*", "tools/../outside.py", r"tools\\outside.py"):
            candidate = task()
            candidate["candidate_write_paths"] = [bad_path]
            with self.subTest(path=bad_path):
                self.assertEqual(self.evaluate(task_proof=candidate)["reason"], "task_path_scope_invalid")

    def test_project_lifecycle_is_not_an_authorization_input(self):
        proof = task()
        proof["lifecycle"] = "Ready"
        self.assertEqual(self.evaluate(task_proof=proof)["reason"], "task_proof_schema_invalid")

    def test_invalid_shapes_and_non_integer_schema_versions_fail_closed(self):
        self.assertEqual(
            evaluate_execution_authorization(task(), {}, now=150)["reason"],
            "authorization_grant_schema_invalid",
        )
        candidate = task()
        candidate["schema_version"] = True
        self.assertEqual(self.evaluate(task_proof=candidate)["reason"], "schema_version_unsupported")


if __name__ == "__main__":
    unittest.main()
