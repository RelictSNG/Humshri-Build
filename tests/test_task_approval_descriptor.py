"""Offline adversarial tests for task-bound approval descriptors."""
from __future__ import annotations

import unittest

from tools.task_approval_descriptor import (
    DescriptorError, build_approval_descriptor, descriptor_digest,
    verify_approval_descriptor,
)


def proof():
    return {
        "repository": "RelictSNG/Humshri-GPT",
        "task_id": "HUM-047",
        "issue_number": 47,
        "issue_updated_at": "2026-12-29T12:00:00Z",
        "priority": "P1",
        "target_build": "next",
        "registry_blob_sha": "a" * 40,
        "manifest_sha256": "b" * 64,
        "source_commit_sha": "c" * 40,
        "baseline_ref": "ci/humshri-0045-baseline",
        "baseline_commit_sha": "d" * 40,
        "source_read_paths": ["app/src/main/AndroidManifest.xml", "app/src/main/java/A.kt"],
        "candidate_write_paths": ["tools/example.py"],
        "requires_physical_device": True,
    }


def descriptor():
    return build_approval_descriptor(
        workflow_run_id="52570000000", workflow_run_attempt=1,
        workflow_commit_sha="e" * 40, task_proof=proof(),
    )


class TaskApprovalDescriptorTests(unittest.TestCase):
    def verify(self, value=None, digest=None, **overrides):
        item = descriptor() if value is None else value
        params = {
            "expected_digest": descriptor_digest(item) if digest is None else digest,
            "workflow_run_id": "52570000000",
            "workflow_run_attempt": 1,
            "workflow_commit_sha": "e" * 40,
            "expected_baseline_sha": "d" * 40,
            "expected_issue_updated_at": "2026-12-29T12:00:00Z",
        }
        params.update(overrides)
        return verify_approval_descriptor(item, **params)

    def test_descriptor_contains_only_task_identity_and_scope_digests(self):
        item = descriptor()
        self.assertEqual(item["issue_number"], 47)
        self.assertEqual(item["task_id"], "HUM-047")
        self.assertEqual(item["source_path_count"], 2)
        self.assertEqual(item["candidate_write_path_count"], 1)
        self.assertNotIn("source_read_paths", item)
        self.assertNotIn("candidate_write_paths", item)
        self.assertNotIn("issue_body", item)
        self.assertNotIn("prompt", item)

    def test_valid_descriptor_is_not_execution_or_human_approval(self):
        result = self.verify()
        self.assertTrue(result["descriptor_valid"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["human_approval_proven"])
        self.assertTrue(result["task_revalidation_required"])

    def test_issue_freshness_marker_changes_the_canonical_digest(self):
        original = descriptor()
        changed_proof = {
            "repository": "RelictSNG/Humshri-GPT",
            "task_id": "HUM-047",
            "issue_number": 47,
            "issue_updated_at": "2026-12-29T12:00:01Z",
            "priority": "P1",
            "target_build": "next",
            "registry_blob_sha": "a" * 40,
            "manifest_sha256": "b" * 64,
            "source_commit_sha": "c" * 40,
            "baseline_ref": "ci/humshri-0045-baseline",
            "baseline_commit_sha": "d" * 40,
            "source_read_paths": ["app/src/main/AndroidManifest.xml", "app/src/main/java/A.kt"],
            "candidate_write_paths": ["tools/example.py"],
            "requires_physical_device": True,
        }
        changed = build_approval_descriptor(
            workflow_run_id="52570000000", workflow_run_attempt=1,
            workflow_commit_sha="e" * 40, task_proof=changed_proof,
        )
        self.assertNotEqual(descriptor_digest(original), descriptor_digest(changed))

    def test_tampering_and_artifact_substitution_fail(self):
        item = descriptor()
        original_digest = descriptor_digest(item)
        item["issue_number"] = 48
        with self.assertRaisesRegex(DescriptorError, "descriptor_digest_mismatch"):
            self.verify(item, digest=original_digest)
        with self.assertRaisesRegex(DescriptorError, "descriptor_digest_mismatch"):
            self.verify(descriptor(), digest="f" * 64)

    def test_descriptor_is_bound_to_exact_workflow_attempt_and_source(self):
        cases = (
            {"workflow_run_id": "52570000001"},
            {"workflow_run_attempt": 2},
            {"workflow_commit_sha": "f" * 40},
            {"expected_baseline_sha": "f" * 40},
            {"expected_issue_updated_at": "2026-12-29T12:00:01Z"},
        )
        for overrides in cases:
            with self.subTest(binding=overrides):
                with self.assertRaisesRegex(DescriptorError, "descriptor_"):
                    self.verify(**overrides)

    def test_task_manifest_and_source_identity_are_validated(self):
        for key, value in (
            ("manifest_sha256", "not-a-digest"),
            ("registry_blob_sha", "z" * 40),
            ("source_commit_sha", "short"),
            ("baseline_ref", "main"),
            ("priority", ["P1"]),
            ("issue_updated_at", "2026-12-29T12:00:00"),
            ("requires_physical_device", 1),
        ):
            candidate = proof()
            candidate[key] = value
            with self.subTest(field=key):
                with self.assertRaises(DescriptorError):
                    build_approval_descriptor(
                        workflow_run_id="52570000000", workflow_run_attempt=1,
                        workflow_commit_sha="e" * 40, task_proof=candidate,
                    )

    def test_unsafe_or_duplicate_paths_are_rejected_before_hashing(self):
        for path in ("../escape.py", "/root.py", "tools/*", "tools/../escape.py", r"tools\\escape.py"):
            candidate = proof()
            candidate["candidate_write_paths"] = [path]
            with self.subTest(path=path):
                with self.assertRaisesRegex(DescriptorError, "path_scope_invalid"):
                    build_approval_descriptor(
                        workflow_run_id="52570000000", workflow_run_attempt=1,
                        workflow_commit_sha="e" * 40, task_proof=candidate,
                    )
        candidate = proof()
        candidate["source_read_paths"] = ["same.py", "same.py"]
        with self.assertRaisesRegex(DescriptorError, "path_scope_invalid"):
            build_approval_descriptor(
                workflow_run_id="52570000000", workflow_run_attempt=1,
                workflow_commit_sha="e" * 40, task_proof=candidate,
            )

    def test_exact_schema_and_types_fail_closed(self):
        item = descriptor()
        item["extra"] = "ignored?"
        with self.assertRaisesRegex(DescriptorError, "descriptor_schema_invalid"):
            descriptor_digest(item)
        candidate = proof()
        candidate["issue_number"] = True
        with self.assertRaisesRegex(DescriptorError, "issue_number_invalid"):
            build_approval_descriptor(
                workflow_run_id="52570000000", workflow_run_attempt=1,
                workflow_commit_sha="e" * 40, task_proof=candidate,
            )


if __name__ == "__main__":
    unittest.main()
