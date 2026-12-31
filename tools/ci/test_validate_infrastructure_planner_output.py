from __future__ import annotations

import base64
import json
import tempfile
import unittest
from pathlib import Path

from tools.ci.validate_infrastructure_planner_output import validate_and_write


SOURCE_SHA = "987caaaae78805a94d65329c0020fe331c5e04be"
REQUEST_ID = "infra-planner-live-task-388-20261231"


def request(enabled: bool = True) -> dict:
    return {
        "request_id": REQUEST_ID,
        "enabled": enabled,
        "zero_cost_confirmed": True,
        "source_sha": SOURCE_SHA,
    }


def plan() -> dict:
    return {
        "schema_version": 2,
        "domain": "infrastructure",
        "issue_number": 388,
        "source_sha": SOURCE_SHA,
        "decision": "READY",
        "scope_paths": [
            "tools/agent_runtime/infrastructure_issue_intake.py",
            "tests/agent_runtime/test_infrastructure_issue_intake.py",
        ],
        "source_paths": [
            "tools/agent_runtime/infrastructure_task.py",
            "tools/agent_runtime/infrastructure_planner.py",
        ],
        "task_fingerprint": "a" * 64,
        "acceptance_criteria": [
            "Exact issue identity is revalidated.",
            "Stale issue manifests fail closed.",
        ],
        "external_gate_ids": [],
        "summary": "Plan a read-only infrastructure issue revalidation guard.",
        "block_reason_code": "none",
    }


class PlannerOutputValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.plan_out = self.root / "plan.out"
        self.request_path = self.root / "request.json"
        self.result_path = self.root / "plan-result.json"
        self.summary_path = self.root / "summary.md"
        self.request_path.write_text(json.dumps(request()), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def write_plan(self, value: dict | str, *, envelope_issue: str = "388",
                   envelope_source: str = SOURCE_SHA, envelope_decision: str = "READY"):
        if isinstance(value, str):
            raw = value.encode("utf-8")
        else:
            raw = json.dumps(value, separators=(",", ":")).encode("utf-8")
        encoded = base64.b64encode(raw).decode("ascii")
        self.plan_out.write_text(
            "decision=" + envelope_decision + "\n"
            + "issue_number=" + envelope_issue + "\n"
            + "source_sha=" + envelope_source + "\n"
            + "plan_json_b64=" + encoded + "\n",
            encoding="utf-8",
        )

    def run_validation(self, *, prior_job_status="success", run_planner=True):
        return validate_and_write(
            self.plan_out, self.request_path, self.result_path, self.summary_path,
            run_planner=run_planner, prior_job_status=prior_job_status,
        )

    def test_accepts_valid_manifest_v2_and_writes_sanitized_result(self):
        self.write_plan(plan())
        self.assertEqual(self.run_validation(), 0)
        result = json.loads(self.result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["issue_number"], 388)
        self.assertEqual(result["external_gate_ids"], [])
        self.assertIn("read-only infrastructure", self.summary_path.read_text(encoding="utf-8"))

    def test_rejects_legacy_v1_shape(self):
        legacy = plan()
        for key in ("schema_version", "acceptance_criteria", "external_gate_ids"):
            legacy.pop(key)
        self.write_plan(legacy)
        self.assertEqual(self.run_validation(), 1)
        result = json.loads(self.result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["diagnostic_code"], "planner_output_fields_invalid")

    def test_rejects_source_sha_mismatch(self):
        value = plan()
        value["source_sha"] = "1" * 40
        self.write_plan(value, envelope_source="1" * 40)
        self.assertEqual(self.run_validation(), 1)
        self.assertEqual(
            json.loads(self.result_path.read_text(encoding="utf-8"))["diagnostic_code"],
            "planner_source_pin_mismatch",
        )

    def test_rejects_path_escape(self):
        value = plan()
        value["scope_paths"] = ["../../app/src/main/AndroidManifest.xml"]
        self.write_plan(value)
        self.assertEqual(self.run_validation(), 1)
        self.assertEqual(
            json.loads(self.result_path.read_text(encoding="utf-8"))["diagnostic_code"],
            "planner_path_outside_allowlist",
        )

    def test_rejects_duplicate_json_keys(self):
        raw = json.dumps(plan(), separators=(",", ":"))
        raw = raw[:-1] + ',"domain":"application"}'
        self.write_plan(raw)
        self.assertEqual(self.run_validation(), 1)
        self.assertEqual(
            json.loads(self.result_path.read_text(encoding="utf-8"))["diagnostic_code"],
            "planner_json_duplicate_key",
        )

    def test_disabled_request_writes_skip_status_without_inference(self):
        self.request_path.write_text(json.dumps(request(enabled=False)), encoding="utf-8")
        self.assertEqual(self.run_validation(run_planner=False), 0)
        result = json.loads(self.result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["diagnostic_code"], "planner_request_disabled")

    def test_missing_output_after_prior_planner_failure_writes_blocked_artifact(self):
        self.assertEqual(self.run_validation(prior_job_status="failure"), 0)
        result = json.loads(self.result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["diagnostic_code"], "planner_output_missing")

    def test_missing_output_after_successful_planner_step_is_failure(self):
        self.assertEqual(self.run_validation(prior_job_status="success"), 1)
        result = json.loads(self.result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["diagnostic_code"], "planner_output_missing")


if __name__ == "__main__":
    unittest.main()
