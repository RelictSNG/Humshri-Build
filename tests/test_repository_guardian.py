import unittest
from datetime import datetime, timezone

from tools.repository_guardian import (
    AuditError,
    evaluate_snapshot,
    extract_status_private_sha,
    extract_sync_shas,
)

PRIVATE = "a" * 40
PUBLIC = "b" * 40
BASELINE = "c" * 40
NOW = datetime(2026, 12, 27, 0, 0, tzinfo=timezone.utc)


def clean_snapshot():
    return {
        "private_main": PRIVATE,
        "public_main": PUBLIC,
        "baseline_head": BASELINE,
        "pipeline_request": {
            "source_sha": PRIVATE,
            "application_baseline_sha": BASELINE,
        },
        "validation_request": {
            "expected_sha": PRIVATE,
            "application_baseline_sha": BASELINE,
        },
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
        "agent_status": f"- Private `main`: `{PRIVATE}`",
        "private_open_prs": 3,
    }


class RepositoryGuardianTests(unittest.TestCase):
    def test_extract_sync_shas_from_single_line(self):
        readme = (
            f"**Current synchronization target (2026-12-27):** "
            f"private main at `{PRIVATE}`; application baseline remains `{BASELINE}`."
        )
        self.assertEqual(extract_sync_shas(readme), (PRIVATE, BASELINE))

    def test_extract_latest_private_main_from_status(self):
        status = (
            f"Historical private main: `{'d' * 40}`\n"
            f"Current private main: `{PRIVATE}`"
        )
        self.assertEqual(extract_status_private_sha(status), PRIVATE)

    def test_clean_snapshot_has_no_findings(self):
        snapshot = clean_snapshot()
        findings = evaluate_snapshot(**snapshot, now=NOW)
        self.assertEqual(findings, [])

    def test_detects_cross_repository_and_project_state_drift(self):
        snapshot = clean_snapshot()
        snapshot["pipeline_request"]["source_sha"] = "d" * 40
        snapshot["validation_request"]["application_baseline_sha"] = "e" * 40
        snapshot["project_state"]["repository"]["mainHead"] = "f" * 40
        snapshot["project_state"]["publicBuild"]["mainHead"] = "d" * 40
        snapshot["project_state"]["developmentBaseline"]["currentHeadCommit"] = "e" * 40
        snapshot["project_state"]["openPullRequestsObservedCount"] = 9
        snapshot["public_readme"] = "No synchronization target here."
        snapshot["agent_status"] = "No current SHA here."
        codes = {
            item["code"]
            for item in evaluate_snapshot(**snapshot, now=NOW)
        }
        self.assertIn("PIPELINE_SOURCE_PIN_DRIFT", codes)
        self.assertIn("VALIDATION_BASELINE_PIN_DRIFT", codes)
        self.assertIn("PROJECT_STATE_PRIVATE_MAIN_DRIFT", codes)
        self.assertIn("PROJECT_STATE_PUBLIC_MAIN_DRIFT", codes)
        self.assertIn("PROJECT_STATE_BASELINE_DRIFT", codes)
        self.assertIn("PROJECT_STATE_OPEN_PR_COUNT_DRIFT", codes)
        self.assertIn("PUBLIC_README_SYNC_PIN_MISSING", codes)
        self.assertIn("AGENT_STATUS_SOURCE_PIN_MISSING", codes)

    def test_expired_snapshot_is_reported(self):
        snapshot = clean_snapshot()
        snapshot["project_state"]["observedAt"] = "2026-12-25T00:00:00Z"
        codes = {
            item["code"]
            for item in evaluate_snapshot(**snapshot, now=NOW)
        }
        self.assertIn("PROJECT_STATE_SNAPSHOT_EXPIRED", codes)

    def test_malformed_live_ref_fails_closed(self):
        snapshot = clean_snapshot()
        snapshot["private_main"] = "not-a-sha"
        with self.assertRaises(AuditError):
            evaluate_snapshot(**snapshot, now=NOW)


if __name__ == "__main__":
    unittest.main()
