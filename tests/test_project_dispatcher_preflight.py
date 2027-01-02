"""Offline contract tests for the read-only Project dispatcher preflight."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

from tools.project_dispatcher_preflight import (
    EXPECTED_PRIVATE_SOURCE_SHA,
    DispatcherPreflightError,
    build_preflight_report,
    validate_registry_snapshot,
)


def project(*, public=False):
    return {
        "id": "PVT_kwHOAAA",
        "title": "Humshri Development",
        "closed": False,
        "public": public,
        "fields": {"nodes": [{
            "__typename": "ProjectV2SingleSelectField",
            "id": "PVTSSF_LIFECYCLE",
            "name": "Lifecycle",
            "options": [{"id": f"o{i}", "name": name} for i, name in enumerate(
                ["Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"]
            )],
        }]},
    }


def draft_item(item_id, pointer, status="Ready"):
    return {
        "id": item_id,
        "content": {
            "__typename": "DraftIssue",
            "title": "not emitted",
            "body": "humshri_dispatch_schema=1\nsource_issue=" + pointer + "\n",
        },
        "fieldValues": {"nodes": [{
            "__typename": "ProjectV2ItemFieldSingleSelectValue",
            "name": status,
            "optionId": "o1",
            "field": {"id": "PVTSSF_LIFECYCLE", "name": "Lifecycle"},
        }]},
    }


def issue_observation(state="open", *, title_sha=None, updated_sha=None):
    return {
        "state": state,
        "issue_title_sha256": title_sha or "e" * 64,
        "issue_updated_at_sha256": updated_sha or "f" * 64,
        "canonical_issue_node_id_sha256": "1" * 64,
        "issue_freshness_sha256": "2" * 64,
    }


def registry_snapshot(issue_number=47):
    return {
        "schema_version": 1,
        "source_commit_sha": EXPECTED_PRIVATE_SOURCE_SHA,
        "baseline_ref": "ci/humshri-0045-baseline",
        "baseline_commit_sha": "a" * 40,
        "registry_path": "PROJECT_MEMORY/PATCH_BACKLOG.md",
        "registry_blob_sha": "b" * 40,
        "eligible_task_count": 1,
        "eligible_tasks": [{
            "task_id": "HUM-047",
            "issue_number": issue_number,
            "priority": "P0",
            "target_build": "next",
            "manifest_sha256": "c" * 64,
            "manifest_source_file_count": 5,
            "manifest_candidate_write_path_count": 4,
            "requires_physical_device": True,
            "issue_title_sha256": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
            "issue_updated_at_sha256": "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
            "dependency_count": 0,
            "dependencies_satisfied": True,
            "write_path_hashes": ["d" * 64, "e" * 64],
            "worker_lane": "lane-0123456789ab",
        }],
    }


class ProjectDispatcherPreflightTests(unittest.TestCase):
    def test_public_project_fails_closed_before_issue_reads(self):
        def forbidden_reader(_number):
            raise AssertionError("public project must be rejected before issue reads")

        with self.assertRaises(DispatcherPreflightError) as caught:
            build_preflight_report(project(public=True), [], forbidden_reader)
        self.assertEqual(caught.exception.code, "project_public_or_visibility_unknown")

    def test_ready_open_issue_is_only_a_candidate_not_authorized(self):
        report = build_preflight_report(
            project(),
            [draft_item("item-1", "RelictSNG/Humshri-GPT#47")],
            lambda number: "open" if number == 47 else "unavailable",
        )
        self.assertEqual(report["ready_open_issue_count"], 1)
        self.assertEqual(report["registry_manifest_gate"], "not_evaluated")
        self.assertEqual(report["task_manifest_gate"], "not_evaluated")
        self.assertEqual(report["ready_manifest_validated_count"], 0)
        self.assertFalse(report["execution_authorized"])
        self.assertRegex(report["project_schema_fingerprint"], r"^[0-9a-f]{64}$")

    def test_closed_and_unavailable_issues_are_not_candidates(self):
        report = build_preflight_report(
            project(),
            [
                draft_item("item-1", "RelictSNG/Humshri-GPT#47"),
                draft_item("item-2", "RelictSNG/Humshri-GPT#48"),
            ],
            lambda number: "closed" if number == 47 else "unavailable",
        )
        self.assertEqual(report["ready_closed_issue_count"], 1)
        self.assertEqual(report["ready_unavailable_issue_count"], 1)
        self.assertFalse(report["execution_authorized"])

    def test_malformed_and_non_ready_cards_are_counted_without_details(self):
        malformed = draft_item("item-1", "other/private#47")
        non_ready = draft_item("item-2", "RelictSNG/Humshri-GPT#48", "Backlog")
        report = build_preflight_report(
            project(), [malformed, non_ready], lambda _number: "open"
        )
        self.assertEqual(report["malformed_draft_count"], 1)
        self.assertEqual(report["non_ready_card_count"], 1)
        self.assertNotIn("item-1", str(report))
        self.assertNotIn("RelictSNG", str(report))

    def test_missing_lifecycle_value_fails_closed_for_that_card(self):
        item = draft_item("item-1", "RelictSNG/Humshri-GPT#47")
        item["fieldValues"]["nodes"] = []
        report = build_preflight_report(project(), [item], lambda _number: "open")
        self.assertEqual(report["missing_lifecycle_count"], 1)
        self.assertEqual(report["ready_card_count"], 0)

    def test_incomplete_lifecycle_schema_blocks_preflight(self):
        data = project()
        data["fields"]["nodes"][0]["options"] = [{"id": "x", "name": "Ready"}]
        with self.assertRaises(DispatcherPreflightError) as caught:
            build_preflight_report(data, [], lambda _number: "open")
        self.assertEqual(caught.exception.code, "lifecycle_options_incomplete")



    def test_ready_card_requires_registry_eligibility_and_open_issue(self):
        report = build_preflight_report(
            project(),
            [draft_item("item-1", "RelictSNG/Humshri-GPT#47")],
            lambda number: issue_observation(),
            registry_snapshot(),
        )
        self.assertEqual(report["registry_manifest_gate"], "registry_and_task_manifests_validated")
        self.assertEqual(report["ready_registry_candidate_count"], 1)
        self.assertEqual(report["ready_registry_blocked_count"], 0)
        self.assertEqual(report["task_manifest_gate"], "validated")
        self.assertEqual(report["ready_manifest_validated_count"], 1)
        self.assertEqual(report["ready_manifest_blocked_count"], 0)
        self.assertEqual(report["ready_issue_identity_validated_count"], 1)
        self.assertEqual(report["ready_issue_identity_blocked_count"], 0)
        self.assertEqual(len(report["ledger_observations"]), 1)
        self.assertRegex(report["ledger_observations"][0]["canonical_issue_node_id_sha256"], r"^[0-9a-f]{64}$")
        self.assertNotIn("item-1", str(report))
        self.assertFalse(report["execution_authorized"])

    def test_ready_card_with_stale_issue_freshness_is_blocked(self):
        report = build_preflight_report(
            project(),
            [draft_item("item-1", "RelictSNG/Humshri-GPT#47")],
            lambda _number: issue_observation(updated_sha="a" * 64),
            registry_snapshot(),
        )
        self.assertEqual(report["ready_registry_candidate_count"], 1)
        self.assertEqual(report["ready_issue_identity_validated_count"], 0)
        self.assertEqual(report["ready_issue_identity_blocked_count"], 1)
        self.assertEqual(report["ready_manifest_validated_count"], 0)
        self.assertEqual(report["ready_manifest_blocked_count"], 1)
        self.assertEqual(report["ready_registry_blocked_count"], 1)
        self.assertFalse(report["execution_authorized"])

    def test_ready_card_with_title_drift_is_blocked(self):
        report = build_preflight_report(
            project(),
            [draft_item("item-1", "RelictSNG/Humshri-GPT#47")],
            lambda _number: issue_observation(title_sha="a" * 64),
            registry_snapshot(),
        )
        self.assertEqual(report["ready_issue_identity_blocked_count"], 1)
        self.assertEqual(report["ready_manifest_validated_count"], 0)
        self.assertFalse(report["execution_authorized"])

    def test_ready_card_missing_from_registry_is_blocked(self):
        report = build_preflight_report(
            project(),
            [draft_item("item-1", "RelictSNG/Humshri-GPT#48")],
            lambda number: "open",
            registry_snapshot(),
        )
        self.assertEqual(report["ready_registry_candidate_count"], 0)
        self.assertEqual(report["ready_registry_blocked_count"], 1)

    def test_duplicate_ready_pointers_block_all_duplicate_cards(self):
        def forbidden_reader(_number):
            raise AssertionError("duplicate pointers must be rejected before Issue reads")
        report = build_preflight_report(
            project(),
            [
                draft_item("item-1", "RelictSNG/Humshri-GPT#47"),
                draft_item("item-2", "RelictSNG/Humshri-GPT#47"),
            ],
            forbidden_reader,
            registry_snapshot(),
        )
        self.assertEqual(report["duplicate_ready_pointer_count"], 2)
        self.assertEqual(report["ready_registry_blocked_count"], 2)
        self.assertEqual(report["ready_registry_candidate_count"], 0)

    def test_lifecycle_reconciliation_detects_open_done_and_closed_backlog(self):
        report = build_preflight_report(
            project(),
            [
                draft_item("item-1", "RelictSNG/Humshri-GPT#47", "Done"),
                draft_item("item-2", "RelictSNG/Humshri-GPT#48", "Backlog"),
                draft_item("item-3", "RelictSNG/Humshri-GPT#49", "Testing"),
            ],
            lambda number: {47: "open", 48: "closed", 49: "unavailable"}[number],
        )
        self.assertEqual(report["source_issue_open_count"], 1)
        self.assertEqual(report["source_issue_closed_count"], 1)
        self.assertEqual(report["source_issue_unavailable_count"], 1)
        self.assertEqual(report["open_issue_marked_done_count"], 1)
        self.assertEqual(report["closed_issue_not_done_count"], 1)
        self.assertEqual(report["lifecycle_conflict_count"], 2)
        self.assertEqual(report["lifecycle_mutations"], 0)
        self.assertFalse(report["execution_authorized"])

    def test_duplicate_pointer_detection_covers_non_ready_cards(self):
        calls = []
        report = build_preflight_report(
            project(),
            [
                draft_item("item-1", "RelictSNG/Humshri-GPT#47", "Backlog"),
                draft_item("item-2", "RelictSNG/Humshri-GPT#47", "Testing"),
            ],
            lambda number: calls.append(number) or "open",
        )
        self.assertEqual(report["duplicate_project_pointer_count"], 2)
        self.assertEqual(calls, [])
        self.assertEqual(report["source_issue_open_count"], 0)

    def test_lifecycle_distribution_is_reported_as_aggregate_counts(self):
        report = build_preflight_report(
            project(),
            [
                draft_item("item-1", "RelictSNG/Humshri-GPT#47", "Backlog"),
                draft_item("item-2", "RelictSNG/Humshri-GPT#48", "In Progress"),
                draft_item("item-3", "RelictSNG/Humshri-GPT#49", "Review"),
                draft_item("item-4", "RelictSNG/Humshri-GPT#50", "Testing"),
                draft_item("item-5", "RelictSNG/Humshri-GPT#51", "Done"),
                draft_item("item-6", "RelictSNG/Humshri-GPT#52", "Release"),
            ],
            lambda _number: "open",
        )
        self.assertEqual(report["backlog_card_count"], 1)
        self.assertEqual(report["in_progress_card_count"], 1)
        self.assertEqual(report["review_card_count"], 1)
        self.assertEqual(report["testing_card_count"], 1)
        self.assertEqual(report["done_card_count"], 1)
        self.assertEqual(report["release_card_count"], 1)

    def test_unknown_lifecycle_option_is_counted_and_never_mutated(self):
        item = draft_item("item-1", "RelictSNG/Humshri-GPT#47", "Backlog")
        item["fieldValues"]["nodes"][0]["name"] = "Unknown"
        report = build_preflight_report(project(), [item], lambda _number: "open")
        self.assertEqual(report["invalid_lifecycle_count"], 1)
        self.assertEqual(report["lifecycle_mutations"], 0)

    def test_validated_snapshot_is_idempotently_validatable(self):
        validated = validate_registry_snapshot(registry_snapshot())
        self.assertEqual(validate_registry_snapshot(validated), validated)

    def test_registry_snapshot_requires_exact_private_source_commit(self):
        invalid = registry_snapshot()
        invalid["source_commit_sha"] = "f" * 40
        with self.assertRaises(DispatcherPreflightError) as caught:
            validate_registry_snapshot(invalid)
        self.assertEqual(caught.exception.code, "registry_source_commit_sha_mismatch")

        invalid = registry_snapshot()
        del invalid["source_commit_sha"]
        with self.assertRaises(DispatcherPreflightError) as caught:
            validate_registry_snapshot(invalid)
        self.assertEqual(caught.exception.code, "registry_snapshot_schema_invalid")

    def test_invalid_registry_snapshot_fails_closed(self):
        invalid = registry_snapshot()
        invalid["baseline_commit_sha"] = "not-a-sha"
        with self.assertRaises(DispatcherPreflightError):
            validate_registry_snapshot(invalid)

    def test_manifest_proof_fields_are_required_and_bounded(self):
        invalid = registry_snapshot()
        invalid["eligible_tasks"][0]["manifest_sha256"] = "not-a-digest"
        with self.assertRaises(DispatcherPreflightError):
            validate_registry_snapshot(invalid)

        invalid = registry_snapshot()
        invalid["eligible_tasks"][0]["dependencies_satisfied"] = False
        with self.assertRaises(DispatcherPreflightError):
            validate_registry_snapshot(invalid)

        invalid = registry_snapshot()
        invalid["eligible_tasks"][0]["write_path_hashes"] = [{}]
        with self.assertRaises(DispatcherPreflightError):
            validate_registry_snapshot(invalid)

    def test_manifest_gate_does_not_authorize_execution_or_waive_device_test(self):
        report = build_preflight_report(
            project(),
            [draft_item("item-1", "RelictSNG/Humshri-GPT#47")],
            lambda _number: issue_observation(),
            registry_snapshot(),
        )
        self.assertEqual(report["ready_manifest_validated_count"], 1)
        self.assertFalse(report["execution_authorized"])

    def test_cli_loads_snapshot_before_reporting_missing_project_token(self):
        env = os.environ.copy()
        env.pop("HUMSHRI_PROJECTS_TOKEN", None)
        env.pop("HUMSHRI_SOURCE_READ_TOKEN", None)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as stream:
            json.dump(registry_snapshot(), stream)
            stream.flush()
            env["HUMSHRI_REGISTRY_SNAPSHOT_PATH"] = stream.name
            result = subprocess.run(
                [sys.executable, "tools/project_dispatcher_preflight.py"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
        self.assertEqual(result.returncode, 2)
        self.assertIn('"result": "blocked"', result.stdout)
        self.assertIn("token_missing", result.stdout)


if __name__ == "__main__":
    unittest.main()
