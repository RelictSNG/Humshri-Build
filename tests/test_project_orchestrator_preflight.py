"""Offline tests for private-data-safe Project scheduler integration."""
from __future__ import annotations

import copy
import unittest

from tools.project_orchestrator_preflight import build_orchestrator_report
from tests.test_project_dispatcher_preflight import registry_snapshot


def project_report(*, candidates=1, manifest_validated=1):
    return {
        "registry_eligible_task_count": 1,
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


class ProjectOrchestratorPreflightTests(unittest.TestCase):
    def test_ready_project_candidate_is_scheduled_but_not_authorized(self):
        report = build_orchestrator_report(registry_snapshot(), project_report())
        self.assertEqual(report["wave_sizes"], [1])
        self.assertEqual(report["scheduled_count"], 1)
        self.assertEqual(report["blocked_count"], 0)
        self.assertTrue(report["project_gate_open"])
        self.assertFalse(report["execution_authorized"])
        self.assertNotIn("HUM-047", str(report))
        self.assertNotIn("47", str(report))

    def test_non_ready_project_card_blocks_registry_ready_task(self):
        report = build_orchestrator_report(
            registry_snapshot(), project_report(candidates=0, manifest_validated=0)
        )
        self.assertEqual(report["scheduled_count"], 0)
        self.assertEqual(report["blocked_count"], 1)
        self.assertEqual(report["blocked_reason_counts"], {"required_gate_closed": 1})
        self.assertFalse(report["project_gate_open"])
        self.assertFalse(report["execution_authorized"])

    def test_duplicate_or_conflicting_project_state_closes_gate(self):
        state = project_report()
        state["duplicate_project_pointer_count"] = 1
        report = build_orchestrator_report(registry_snapshot(), state)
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
        state = project_report()
        state["registry_eligible_task_count"] = 2
        state["ready_registry_candidate_count"] = 2
        state["ready_manifest_validated_count"] = 2
        report = build_orchestrator_report(registry, state)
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
        state = project_report()
        state["registry_eligible_task_count"] = 2
        state["ready_registry_candidate_count"] = 2
        state["ready_manifest_validated_count"] = 2
        report = build_orchestrator_report(registry, state)
        self.assertEqual(report["wave_sizes"], [2])
        self.assertEqual(report["scheduled_count"], 2)

    def test_invalid_fingerprint_fails_closed(self):
        registry = registry_snapshot()
        registry["eligible_tasks"][0]["write_path_hashes"] = ["not-a-digest"]
        with self.assertRaises(ValueError):
            build_orchestrator_report(registry, project_report())


if __name__ == "__main__":
    unittest.main()
