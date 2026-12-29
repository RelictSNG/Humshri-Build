"""Contract tests for the deterministic engineering scheduler."""
import unittest

from tools.engineering_orchestrator import OrchestratorError, build_schedule


def task(task_id, *, repository="RelictSNG/Humshri-Build", worker=None, paths=None,
         deps=None, gates=None, priority="P2", status="ready"):
    return {
        "task_id": task_id, "repository": repository, "status": status, "priority": priority,
        "depends_on": deps or [], "write_paths": paths or [],
        "worker": worker or task_id.lower(), "required_gates": gates or [],
    }


class EngineeringOrchestratorTests(unittest.TestCase):
    def test_independent_tasks_run_in_parallel(self):
        result = build_schedule([task("HUM-A01"), task("HUM-A02"), task("HUM-A03")], gates={}, max_parallel=3)
        self.assertEqual(result["waves"], [["HUM-A01", "HUM-A02", "HUM-A03"]])
        self.assertFalse(result["execution_authorized"])

    def test_overlapping_write_paths_are_serialized_within_repository(self):
        result = build_schedule([
            task("HUM-A01", paths=["tools/shared.py"], priority="P0"),
            task("HUM-A02", paths=["tools/shared.py"], priority="P1"),
            task("HUM-A03", paths=["tests/other.py"]),
        ], gates={}, max_parallel=3)
        self.assertEqual(result["waves"], [["HUM-A01", "HUM-A03"], ["HUM-A02"]])

    def test_same_path_in_different_repositories_can_run_in_parallel(self):
        result = build_schedule([
            task("HUM-A01", repository="RelictSNG/Humshri-GPT", paths=["tools/shared.py"]),
            task("HUM-A02", repository="RelictSNG/Humshri-Build", paths=["tools/shared.py"]),
        ], gates={}, max_parallel=2)
        self.assertEqual(result["waves"], [["HUM-A01", "HUM-A02"]])

    def test_same_worker_is_not_scheduled_twice_in_one_wave(self):
        result = build_schedule([
            task("HUM-A01", worker="developer"), task("HUM-A02", worker="developer"),
        ], gates={})
        self.assertEqual(result["waves"], [["HUM-A01"], ["HUM-A02"]])

    def test_dependencies_form_sequential_waves(self):
        result = build_schedule([
            task("HUM-A01"), task("HUM-A02", deps=["HUM-A01"]),
            task("HUM-A03", deps=["HUM-A02"]),
        ], gates={})
        self.assertEqual(result["waves"], [["HUM-A01"], ["HUM-A02"], ["HUM-A03"]])

    def test_closed_gate_blocks_task_without_authorizing_others(self):
        result = build_schedule([
            task("HUM-A01", gates=["production"]), task("HUM-A02"),
        ], gates={"production": False})
        self.assertEqual(result["waves"], [["HUM-A02"]])
        self.assertEqual(result["blocked"], [{"task_id": "HUM-A01", "reason": "required_gate_closed"}])

    def test_in_progress_dependency_blocks_dependent_task(self):
        result = build_schedule([
            task("HUM-A01", status="in_progress"), task("HUM-A02", deps=["HUM-A01"]),
        ], gates={})
        self.assertEqual(result["waves"], [])
        blocked = {item["task_id"]: item["reason"] for item in result["blocked"]}
        self.assertEqual(blocked["HUM-A02"], "dependency_blocked")

    def test_dependency_cycle_rejected(self):
        with self.assertRaisesRegex(OrchestratorError, "cycle"):
            build_schedule([task("HUM-A01", deps=["HUM-A02"]), task("HUM-A02", deps=["HUM-A01"])], gates={})

    def test_unknown_dependency_rejected(self):
        with self.assertRaisesRegex(OrchestratorError, "unknown"):
            build_schedule([task("HUM-A01", deps=["HUM-A99"])], gates={})

    def test_noncanonical_write_path_rejected(self):
        with self.assertRaises(OrchestratorError):
            build_schedule([task("HUM-A01", paths=["../secrets.txt"])], gates={})

    def test_invalid_task_schema_rejected(self):
        item = task("HUM-A01")
        item["extra"] = "not allowed"
        with self.assertRaisesRegex(OrchestratorError, "schema"):
            build_schedule([item], gates={})

    def test_unknown_repository_rejected(self):
        with self.assertRaisesRegex(OrchestratorError, "allowlisted"):
            build_schedule([task("HUM-A01", repository="attacker/other")], gates={})

    def test_deterministic_priority_order(self):
        result = build_schedule([
            task("HUM-A03", priority="P2"), task("HUM-A02", priority="P0"),
            task("HUM-A01", priority="P1"),
        ], gates={}, max_parallel=3)
        self.assertEqual(result["waves"], [["HUM-A02", "HUM-A01", "HUM-A03"]])

    def test_capacity_is_bounded(self):
        with self.assertRaisesRegex(OrchestratorError, "max_parallel"):
            build_schedule([], gates={}, max_parallel=17)


if __name__ == "__main__":
    unittest.main()
