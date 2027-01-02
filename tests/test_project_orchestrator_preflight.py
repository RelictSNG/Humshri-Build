"""Offline tests for private-data-safe Project scheduler integration."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.project_dispatcher_preflight import DispatcherPreflightError, EXPECTED_PRIVATE_SOURCE_SHA
from tools.project_orchestrator_preflight import build_orchestrator_report
def registry_snapshot():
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
            "issue_number": 47,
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


def project_report(*, candidates=1, manifest_validated=1, issue_numbers=(47,)):
    observations = []
    for issue_number in issue_numbers:
        observations.append({
            "issue_number": issue_number,
            "canonical_issue_node_id_sha256": f"{issue_number:064x}",
            "project_item_id_sha256": f"{issue_number + 100:064x}",
            "issue_freshness_sha256": f"{issue_number + 200:064x}",
            "lifecycle": "Ready",
        })
    return {
        "result": "read_only_preflight_complete",
        "project_private": True,
        "lifecycle_schema": "valid",
        "execution_authorized": False,
        "project_schema_fingerprint": "5" * 64,
        "ledger_observations": observations,
        "registry_eligible_task_count": len(issue_numbers),
        "ready_registry_candidate_count": candidates,
        "ready_manifest_validated_count": manifest_validated,
        "ready_registry_blocked_count": 0,
        "ready_manifest_blocked_count": 0,
        "duplicate_project_pointer_count": 0,
        "malformed_draft_count": 0,
        "missing_lifecycle_count": 0,
        "invalid_lifecycle_count": 0,
        "source_issue_unavailable_count": 0,
        "lifecycle_conflict_count": 0,
    }


def ledger_report(*, issue_numbers=(47,)):
    entries = []
    for issue_number in issue_numbers:
        entries.append({
            "canonical_issue_node_id_sha256": f"{issue_number:064x}",
            "project_item_id_sha256": f"{issue_number + 100:064x}",
            "idempotency_key": f"{issue_number + 300:064x}",
            "issue_freshness_sha256": f"{issue_number + 200:064x}",
            "last_lifecycle": "Ready",
            "outcome": "unchanged",
        })
    return {
        "result": "private_project_ledger_attestation_complete",
        "schema_version": 1,
        "schema_fingerprint": "5" * 64,
        "entry_count": len(entries),
        "entries": entries,
        "execution_authorized": False,
    }


class ProjectOrchestratorPreflightTests(unittest.TestCase):
    def test_direct_cli_execution_resolves_local_module_imports(self):
        with tempfile.TemporaryDirectory() as directory:
            registry_path = Path(directory) / "registry.json"
            project_path = Path(directory) / "project.json"
            ledger_path = Path(directory) / "ledger.json"
            registry_path.write_text(json.dumps(registry_snapshot()), encoding="utf-8")
            project_path.write_text(json.dumps(project_report()), encoding="utf-8")
            ledger_path.write_text(json.dumps(ledger_report()), encoding="utf-8")
            environment = os.environ.copy()
            environment.pop("PYTHONPATH", None)
            environment["HUMSHRI_REGISTRY_SNAPSHOT_PATH"] = str(registry_path)
            environment["HUMSHRI_PROJECT_PREFLIGHT_REPORT_PATH"] = str(project_path)
            environment["HUMSHRI_PROJECT_LEDGER_ATTESTATION_PATH"] = str(ledger_path)
            script = Path(__file__).resolve().parents[1] / "tools" / "project_orchestrator_preflight.py"
            result = subprocess.run(
                [sys.executable, str(script)],
                cwd=directory,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn('"result":"read_only_schedule_complete"', result.stdout)
            self.assertNotIn("ModuleNotFoundError", result.stderr)

    def test_package_module_cli_execution_resolves_local_module_imports(self):
        with tempfile.TemporaryDirectory() as directory:
            registry_path = Path(directory) / "registry.json"
            project_path = Path(directory) / "project.json"
            ledger_path = Path(directory) / "ledger.json"
            registry_path.write_text(json.dumps(registry_snapshot()), encoding="utf-8")
            project_path.write_text(json.dumps(project_report()), encoding="utf-8")
            ledger_path.write_text(json.dumps(ledger_report()), encoding="utf-8")
            environment = os.environ.copy()
            environment.pop("PYTHONPATH", None)
            environment["HUMSHRI_REGISTRY_SNAPSHOT_PATH"] = str(registry_path)
            environment["HUMSHRI_PROJECT_PREFLIGHT_REPORT_PATH"] = str(project_path)
            environment["HUMSHRI_PROJECT_LEDGER_ATTESTATION_PATH"] = str(ledger_path)
            repository_root = Path(__file__).resolve().parents[1]
            result = subprocess.run(
                [sys.executable, "-m", "tools.project_orchestrator_preflight"],
                cwd=repository_root,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn('"result":"read_only_schedule_complete"', result.stdout)
            self.assertNotIn("ModuleNotFoundError", result.stderr)

    def test_ready_project_candidate_is_scheduled_but_not_authorized(self):
        report = build_orchestrator_report(registry_snapshot(), project_report(), ledger_report())
        self.assertEqual(report["wave_sizes"], [1])
        self.assertEqual(report["scheduled_count"], 1)
        self.assertEqual(report["physical_device_acceptance_required_count"], 1)
        self.assertEqual(report["blocked_count"], 0)
        self.assertTrue(report["project_gate_open"])
        self.assertFalse(report["execution_authorized"])
        self.assertNotIn("HUM-047", str(report))
        self.assertNotIn("47", str(report))

    def test_non_ready_project_card_blocks_registry_ready_task(self):
        report = build_orchestrator_report(
            registry_snapshot(), project_report(candidates=0, manifest_validated=0), ledger_report()
        )
        self.assertEqual(report["scheduled_count"], 0)
        self.assertEqual(report["blocked_count"], 1)
        self.assertEqual(report["blocked_reason_counts"], {"required_gate_closed": 1})
        self.assertFalse(report["project_gate_open"])
        self.assertFalse(report["execution_authorized"])

    def test_duplicate_or_conflicting_project_state_closes_gate(self):
        state = project_report()
        state["duplicate_project_pointer_count"] = 1
        report = build_orchestrator_report(registry_snapshot(), state, ledger_report())
        self.assertFalse(report["project_gate_open"])
        self.assertEqual(report["blocked_reason_counts"], {"required_gate_closed": 1})

    def test_shared_write_fingerprint_serializes_different_worker_lanes(self):
        registry = registry_snapshot()
        second = copy.deepcopy(registry["eligible_tasks"][0])
        second["task_id"] = "HUM-049"
        second["issue_number"] = 49
        second["priority"] = "P1"
        second["worker_lane"] = "lane-abcdef012345"
        registry["eligible_tasks"].append(second)
        registry["eligible_task_count"] = 2
        state = project_report(issue_numbers=(47, 49))
        state["registry_eligible_task_count"] = 2
        state["ready_registry_candidate_count"] = 2
        state["ready_manifest_validated_count"] = 2
        report = build_orchestrator_report(registry, state, ledger_report(issue_numbers=(47, 49)))
        self.assertEqual(report["wave_sizes"], [1, 1])
        self.assertEqual(report["scheduled_count"], 2)

    def test_independent_paths_and_worker_lanes_share_one_wave(self):
        registry = registry_snapshot()
        second = copy.deepcopy(registry["eligible_tasks"][0])
        second["task_id"] = "HUM-049"
        second["issue_number"] = 49
        second["priority"] = "P1"
        second["write_path_hashes"] = ["f" * 64]
        second["worker_lane"] = "lane-abcdef012345"
        registry["eligible_tasks"].append(second)
        registry["eligible_task_count"] = 2
        state = project_report(issue_numbers=(47, 49))
        state["registry_eligible_task_count"] = 2
        state["ready_registry_candidate_count"] = 2
        state["ready_manifest_validated_count"] = 2
        report = build_orchestrator_report(registry, state, ledger_report(issue_numbers=(47, 49)))
        self.assertEqual(report["wave_sizes"], [2])
        self.assertEqual(report["scheduled_count"], 2)

    def test_stale_issue_freshness_blocks_scheduling(self):
        ledger = ledger_report()
        ledger["entries"][0]["issue_freshness_sha256"] = "9" * 64
        report = build_orchestrator_report(registry_snapshot(), project_report(), ledger)
        self.assertFalse(report["ledger_gate_open"])
        self.assertEqual(report["ledger_match_count"], 0)
        self.assertEqual(report["ledger_blocked_count"], 1)
        self.assertEqual(report["scheduled_count"], 0)

    def test_project_item_identity_remap_blocks_scheduling(self):
        ledger = ledger_report()
        ledger["entries"][0]["project_item_id_sha256"] = "8" * 64
        report = build_orchestrator_report(registry_snapshot(), project_report(), ledger)
        self.assertFalse(report["ledger_gate_open"])
        self.assertEqual(report["scheduled_count"], 0)

    def test_missing_ledger_entry_blocks_scheduling(self):
        ledger = ledger_report()
        ledger["entries"] = []
        ledger["entry_count"] = 0
        report = build_orchestrator_report(registry_snapshot(), project_report(), ledger)
        self.assertFalse(report["ledger_gate_open"])
        self.assertEqual(report["ledger_blocked_count"], 1)
        self.assertEqual(report["scheduled_count"], 0)

    def test_orphan_ledger_entry_blocks_scheduling(self):
        ledger = ledger_report()
        extra = dict(ledger["entries"][0])
        extra["canonical_issue_node_id_sha256"] = "7" * 64
        extra["project_item_id_sha256"] = "8" * 64
        ledger["entries"].append(extra)
        ledger["entry_count"] = 2
        report = build_orchestrator_report(registry_snapshot(), project_report(), ledger)
        self.assertFalse(report["ledger_gate_open"])
        self.assertEqual(report["ledger_observation_match_count"], 1)
        self.assertEqual(report["scheduled_count"], 0)

    def test_duplicate_project_item_fingerprint_is_rejected(self):
        state = project_report(issue_numbers=(47, 49))
        state["ledger_observations"][1]["project_item_id_sha256"] = state["ledger_observations"][0]["project_item_id_sha256"]
        registry = registry_snapshot()
        second = copy.deepcopy(registry["eligible_tasks"][0])
        second["task_id"] = "HUM-049"
        second["issue_number"] = 49
        registry["eligible_tasks"].append(second)
        registry["eligible_task_count"] = 2
        state["registry_eligible_task_count"] = 2
        state["ready_registry_candidate_count"] = 2
        state["ready_manifest_validated_count"] = 2
        with self.assertRaises(DispatcherPreflightError):
            build_orchestrator_report(registry, state, ledger_report(issue_numbers=(47, 49)))

    def test_schema_drift_in_ledger_attestation_fails_closed(self):
        ledger = ledger_report()
        ledger["schema_fingerprint"] = "6" * 64
        with self.assertRaises(DispatcherPreflightError):
            build_orchestrator_report(registry_snapshot(), project_report(), ledger)

    def test_blocked_ledger_outcome_never_schedules(self):
        ledger = ledger_report()
        ledger["entries"][0]["outcome"] = "blocked"
        report = build_orchestrator_report(registry_snapshot(), project_report(), ledger)
        self.assertFalse(report["ledger_gate_open"])
        self.assertEqual(report["scheduled_count"], 0)

    def test_untrusted_or_incomplete_project_report_fails_closed(self):
        state = project_report()
        state["project_private"] = False
        with self.assertRaises(DispatcherPreflightError):
            build_orchestrator_report(registry_snapshot(), state, ledger_report())

    def test_invalid_fingerprint_fails_closed(self):
        registry = registry_snapshot()
        registry["eligible_tasks"][0]["write_path_hashes"] = ["not-a-digest"]
        with self.assertRaises(DispatcherPreflightError):
            build_orchestrator_report(registry, project_report(), ledger_report())


if __name__ == "__main__":
    unittest.main()
