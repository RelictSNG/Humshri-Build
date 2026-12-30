import json
import unittest
from unittest.mock import patch
from datetime import datetime, timezone

from tools.repository_guardian import (
    AuditError,
    evaluate_snapshot,
    extract_sync_shas,
    run_audit,
    _validation_attestation,
)

PRIVATE = "a" * 40
PUBLIC = "b" * 40
BASELINE = "c" * 40
NOW = datetime(2026, 12, 27, 0, 0, tzinfo=timezone.utc)


def clean_snapshot():
    return {
        "private_main": "d" * 40,
        "public_main": PUBLIC,
        "baseline_head": BASELINE,
        "pipeline_request": {"source_sha": PRIVATE, "application_baseline_sha": BASELINE},
        "validation_request": {"expected_sha": PRIVATE, "application_baseline_sha": BASELINE},
        "project_state": {
            "observedAt": "2026-12-26T12:00:00Z",
            "repository": {"mainHead": PRIVATE},
            "publicBuild": {"mainHead": PUBLIC},
            "developmentBaseline": {"currentHeadCommit": BASELINE},
            "openPullRequestsObservedCount": 3,
        },
        "public_readme": (
            f"**Current synchronization target (2026-12-27):** "
            f"private main at `{PRIVATE}`; application baseline remains `{BASELINE}`."
        ),
        "private_open_prs": 3,
        "private_source_relation": "ahead",
        "validation_attestation": None,
        "private_source_changed_paths": [
            "PROJECT_MEMORY/AGENT_AUTONOMY_STATUS.md",
            "PROJECT_MEMORY/NEXT_SESSION.md",
            "PROJECT_MEMORY/PLANNER_POST_READ_STRUCTURED_REPAIR_2026-12-28.md",
        ],
    }


class RepositoryGuardianTests(unittest.TestCase):
    def test_extract_sync_shas_from_single_line(self):
        readme = (
            f"**Current synchronization target (2026-12-27):** "
            f"private main at `{PRIVATE}`; application baseline remains `{BASELINE}`."
        )
        self.assertEqual(extract_sync_shas(readme), (PRIVATE, BASELINE))

    def test_clean_snapshot_has_no_findings(self):
        self.assertEqual(evaluate_snapshot(**clean_snapshot(), now=NOW), [])

    def test_detects_mismatched_execution_pins_and_missing_readme(self):
        snapshot = clean_snapshot()
        snapshot["pipeline_request"]["source_sha"] = "d" * 40
        snapshot["validation_request"]["application_baseline_sha"] = "e" * 40
        snapshot["public_readme"] = "No synchronization target here."
        codes = {item["code"] for item in evaluate_snapshot(**snapshot, now=NOW)}
        for code in (
            "VALIDATION_BASELINE_PIN_DRIFT",
            "SOURCE_VALIDATION_PIN_MISMATCH",
            "PUBLIC_README_SYNC_PIN_MISSING",
        ):
            self.assertIn(code, codes)

    def test_documentation_only_commits_after_approved_source_are_accepted(self):
        snapshot = clean_snapshot()
        self.assertEqual(evaluate_snapshot(**snapshot, now=NOW), [])

    def test_executable_change_after_approved_source_is_drift(self):
        snapshot = clean_snapshot()
        snapshot["private_source_changed_paths"] = ["tools/agent_runtime/run_issue_planner.py", "PROJECT_MEMORY/NEXT_SESSION.md"]
        codes = {item["code"] for item in evaluate_snapshot(**snapshot, now=NOW)}
        self.assertIn("PRIVATE_SOURCE_EXECUTION_DRIFT", codes)

    def test_exact_fresh_attestation_allows_only_the_validated_private_runtime_paths(self):
        snapshot = clean_snapshot()
        snapshot["private_main"] = "d" * 40
        snapshot["validation_request"] = {
            "source_ref": "main",
            "expected_sha": "d" * 40,
            "application_baseline_sha": BASELINE,
        }
        snapshot["private_source_changed_paths"] = [
            ".github/workflows/offline-agent-runtime-tests.yml",
            "tests/agent_runtime/test_run_infrastructure_planner.py",
            "tools/agent_runtime/run_infrastructure_planner.py",
            "tests/agent_runtime/test_run_issue_lease_renew.py",
            "tools/agent_runtime/run_issue_lease_renew.py",
        ]
        snapshot["validation_attestation"] = {
            "valid": True,
            "fresh": True,
            "private_source_sha": "d" * 40,
            "application_baseline_sha": BASELINE,
        }
        codes = {item["code"] for item in evaluate_snapshot(**snapshot, now=NOW)}
        self.assertNotIn("PRIVATE_SOURCE_EXECUTION_DRIFT", codes)

    def test_infra_allowlist_fails_closed_without_exact_attestation_or_baseline(self):
        for attestation in (
            None,
            {"valid": True, "fresh": False, "private_source_sha": "d" * 40, "application_baseline_sha": BASELINE},
            {"valid": True, "fresh": True, "private_source_sha": "e" * 40, "application_baseline_sha": BASELINE},
            {"valid": True, "fresh": True, "private_source_sha": "d" * 40, "application_baseline_sha": "e" * 40},
        ):
            snapshot = clean_snapshot()
            snapshot["private_main"] = "d" * 40
            snapshot["validation_request"] = {
                "source_ref": "main",
                "expected_sha": "d" * 40,
                "application_baseline_sha": BASELINE,
            }
            for path in (
                "tools/agent_runtime/run_infrastructure_planner.py",
                "tests/agent_runtime/test_run_issue_lease_renew.py",
                "tools/agent_runtime/run_issue_lease_renew.py",
            ):
                with self.subTest(path=path, attestation=attestation):
                    snapshot["private_source_changed_paths"] = [path]
                    snapshot["validation_attestation"] = attestation
                    codes = {item["code"] for item in evaluate_snapshot(**snapshot, now=NOW)}
                    self.assertIn("PRIVATE_SOURCE_EXECUTION_DRIFT", codes)

    def test_exact_attestation_does_not_allow_unlisted_application_or_workflow_paths(self):
        snapshot = clean_snapshot()
        snapshot["private_main"] = "d" * 40
        snapshot["validation_request"] = {
            "source_ref": "main",
            "expected_sha": "d" * 40,
            "application_baseline_sha": BASELINE,
        }
        snapshot["validation_attestation"] = {
            "valid": True,
            "fresh": True,
            "private_source_sha": "d" * 40,
            "application_baseline_sha": BASELINE,
        }
        for path in ("app/src/main/java/Browser.kt", ".github/workflows/public-agent-pipeline.yml"):
            with self.subTest(path=path):
                snapshot["private_source_changed_paths"] = [path]
                codes = {item["code"] for item in evaluate_snapshot(**snapshot, now=NOW)}
                self.assertIn("PRIVATE_SOURCE_EXECUTION_DRIFT", codes)

    def test_approved_source_must_be_ancestor_of_live_main(self):
        snapshot = clean_snapshot()
        snapshot["private_source_relation"] = "diverged"
        codes = {item["code"] for item in evaluate_snapshot(**snapshot, now=NOW)}
        self.assertIn("APPROVED_SOURCE_NOT_ANCESTOR", codes)

    def test_malformed_approved_source_pin_fails_closed(self):
        snapshot = clean_snapshot()
        snapshot["pipeline_request"]["source_sha"] = "not-a-sha"
        codes = {item["code"] for item in evaluate_snapshot(**snapshot, now=NOW)}
        self.assertIn("PIPELINE_SOURCE_PIN_INVALID", codes)

    def test_point_in_time_snapshot_refs_and_pr_count_are_not_live_drift(self):
        snapshot = clean_snapshot()
        snapshot["project_state"]["repository"]["mainHead"] = "f" * 40
        snapshot["project_state"]["publicBuild"]["mainHead"] = "d" * 40
        snapshot["project_state"]["developmentBaseline"]["currentHeadCommit"] = "e" * 40
        snapshot["project_state"]["openPullRequestsObservedCount"] = 999
        codes = {item["code"] for item in evaluate_snapshot(**snapshot, now=NOW)}
        self.assertFalse(any(code.startswith("PROJECT_STATE_") for code in codes))

    def test_expired_snapshot_is_warning_not_audit_failure(self):
        snapshot = clean_snapshot()
        snapshot["project_state"]["observedAt"] = "2026-12-25T00:00:00Z"
        findings = evaluate_snapshot(**snapshot, now=NOW)
        expired = next(item for item in findings if item["code"] == "PROJECT_STATE_SNAPSHOT_EXPIRED")
        self.assertEqual(expired["severity"], "warning")

    def test_malformed_live_ref_fails_closed(self):
        snapshot = clean_snapshot()
        snapshot["private_main"] = "not-a-sha"
        with self.assertRaises(AuditError):
            evaluate_snapshot(**snapshot, now=NOW)


    def test_run_audit_reads_files_from_captured_commit_shas(self):
        private_main = "d" * 40
        refs = iter([private_main, PUBLIC, BASELINE, private_main, PUBLIC, BASELINE])
        pipeline = json.dumps({"source_sha": PRIVATE, "application_baseline_sha": BASELINE})
        validation = json.dumps({"source_ref": "main", "expected_sha": PRIVATE, "application_baseline_sha": BASELINE})
        project_state = json.dumps({"observedAt": "2026-12-26T12:00:00Z"})
        read_calls = []

        def read_file(repository, path, ref, token):
            read_calls.append((repository, path, ref))
            if path.endswith("public-agent-pipeline-request.json"):
                return pipeline
            if path.endswith("control-plane-validation-request.json"):
                return validation
            if path.endswith("PROJECT_STATE.json"):
                return project_state
            return f"**Current synchronization target:** private main at `{PRIVATE}`; application baseline remains `{BASELINE}`."

        with patch("tools.repository_guardian.os.environ", {"GITHUB_TOKEN": "public", "HUMSHRI_SOURCE_READ_TOKEN": "private"}), \
             patch("tools.repository_guardian._ref_sha", side_effect=lambda *args: next(refs)), \
             patch("tools.repository_guardian._read_file", side_effect=read_file), \
             patch("tools.repository_guardian._open_pr_count", return_value=3), \
             patch("tools.repository_guardian._private_source_delta", return_value=("ahead", [])), \
             patch("tools.repository_guardian._validation_attestation", return_value=None) as attest:
            report = run_audit()

        self.assertEqual([item[2] for item in read_calls], [PUBLIC, PUBLIC, private_main, PUBLIC])
        attest.assert_called_once_with(json.loads(validation), "public", PUBLIC)
        self.assertEqual(report["snapshot"]["private_main"], private_main)
        self.assertEqual(report["snapshot"]["final_refs"]["public_main"], PUBLIC)
        self.assertNotEqual(report["result"], "snapshot_superseded")

    def test_run_audit_rejects_snapshot_when_any_ref_moves(self):
        private_main = "d" * 40
        moved_private = "e" * 40
        refs = iter([private_main, PUBLIC, BASELINE, moved_private, PUBLIC, BASELINE])
        pipeline = json.dumps({"source_sha": PRIVATE, "application_baseline_sha": BASELINE})
        validation = json.dumps({"source_ref": "main", "expected_sha": PRIVATE, "application_baseline_sha": BASELINE})
        project_state = json.dumps({"observedAt": "2026-12-26T12:00:00Z"})

        def read_file(repository, path, ref, token):
            if path.endswith("public-agent-pipeline-request.json"):
                return pipeline
            if path.endswith("control-plane-validation-request.json"):
                return validation
            if path.endswith("PROJECT_STATE.json"):
                return project_state
            return f"**Current synchronization target:** private main at `{PRIVATE}`; application baseline remains `{BASELINE}`."

        with patch("tools.repository_guardian.os.environ", {"GITHUB_TOKEN": "public", "HUMSHRI_SOURCE_READ_TOKEN": "private"}), \
             patch("tools.repository_guardian._ref_sha", side_effect=lambda *args: next(refs)), \
             patch("tools.repository_guardian._read_file", side_effect=read_file), \
             patch("tools.repository_guardian._open_pr_count", return_value=3), \
             patch("tools.repository_guardian._private_source_delta", return_value=("ahead", [])), \
             patch("tools.repository_guardian._validation_attestation", return_value=None):
            report = run_audit()

        self.assertEqual(report["result"], "snapshot_superseded")
        self.assertIn("SNAPSHOT_SUPERSEDED", {item["code"] for item in report["findings"]})
        self.assertEqual(report["snapshot"]["final_refs"]["private_main"], moved_private)


    def test_validation_attestation_rejects_run_from_another_public_snapshot(self):
        other_public = "f" * 40
        candidate = {
            "path": ".github/workflows/private-control-plane-validation.yml",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "head_branch": "main",
            "head_sha": other_public,
            "repository": {"full_name": "RelictSNG/Humshri-Build"},
            "id": 123,
            "run_number": 7,
            "created_at": "2026-12-27T00:00:00Z",
        }
        request = {
            "source_ref": "main",
            "expected_sha": PRIVATE,
            "application_baseline_sha": BASELINE,
        }
        with patch("tools.repository_guardian._api_json", return_value=({"workflow_runs": [candidate]}, {})) as api:
            result = _validation_attestation(request, "token", PUBLIC, now=NOW)

        self.assertEqual(result, {"valid": False})
        self.assertIn("head_sha=" + PUBLIC, api.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
