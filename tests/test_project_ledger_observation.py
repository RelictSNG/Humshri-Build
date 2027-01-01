import hashlib
import json
import unittest
from unittest.mock import patch

from tools.project_schema_fingerprint import build_project_schema_fingerprint
from tools.ci.reconcile_private_project_ledger import collect_observation


def project():
    names = ["Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"]
    return {
        "id": "PVT_kwHOAAA",
        "title": "Humshri Development",
        "closed": False,
        "public": False,
        "fields": {"nodes": [{
            "__typename": "ProjectV2SingleSelectField",
            "id": "PVTSSF_lifecycle",
            "name": "Lifecycle",
            "options": [
                {"id": "opt_" + str(index), "name": name}
                for index, name in enumerate(names)
            ],
        }]},
    }


def item(*, status="Ready", issue_number=47, item_id="PVTI_item"):
    options = {name: "opt_" + str(index) for index, name in enumerate(
        ["Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"]
    )}
    return {
        "id": item_id,
        "content": {
            "__typename": "DraftIssue",
            "body": "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#" + str(issue_number),
        },
        "fieldValues": {"nodes": [{
            "__typename": "ProjectV2ItemFieldSingleSelectValue",
            "name": status,
            "optionId": options[status],
            "field": {"id": "PVTSSF_lifecycle", "name": "Lifecycle"},
        }]},
    }


ISSUE = {
    "number": 47,
    "node_id": "I_kwDOExample",
    "state": "open",
    "title": "Task title",
    "updated_at": "2027-01-01T00:00:00Z",
}


def empty_ledger(fingerprint):
    return {
        "schema_version": 1,
        "repository": "RelictSNG/Humshri-GPT",
        "project_number": 1,
        "schema_fingerprint": fingerprint,
        "entries": [],
    }


class ProjectLedgerObservationTests(unittest.TestCase):
    def setUp(self):
        self.project = project()
        self.fingerprint = build_project_schema_fingerprint(self.project)
        self.ledger = empty_ledger(self.fingerprint)

    @patch("tools.ci.reconcile_private_project_ledger.read_issue", return_value=ISSUE)
    def test_builds_digest_only_observation_for_ready_card(self, read_issue):
        entry = collect_observation(self.project, [item()], "source-token", self.fingerprint, self.ledger)
        self.assertEqual(entry["canonical_issue_node_id"], ISSUE["node_id"])
        self.assertEqual(entry["project_item_id"], "PVTI_item")
        self.assertEqual(entry["last_lifecycle"], "Ready")
        self.assertEqual(entry["outcome"], "observed")
        self.assertRegex(entry["issue_freshness_sha256"], r"^[0-9a-f]{64}$")
        payload = {
            "canonical_issue_node_id": ISSUE["node_id"],
            "project_item_id": "PVTI_item",
            "operation": "project_lifecycle_observation_v1",
            "lifecycle": "Ready",
            "schema_fingerprint": self.fingerprint,
        }
        expected_key = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.assertEqual(entry["idempotency_key"], expected_key)
        self.assertEqual(read_issue.call_count, 1)

    @patch("tools.ci.reconcile_private_project_ledger.read_issue", return_value=ISSUE)
    def test_marks_identical_repeated_observation_unchanged(self, _read_issue):
        first = collect_observation(self.project, [item()], "source-token", self.fingerprint, self.ledger)
        previous = {**self.ledger, "entries": [first]}
        second = collect_observation(self.project, [item()], "source-token", self.fingerprint, previous)
        self.assertEqual(second["outcome"], "unchanged")
        self.assertEqual(second["idempotency_key"], first["idempotency_key"])

    @patch("tools.ci.reconcile_private_project_ledger.read_issue", return_value=ISSUE)
    def test_rejects_duplicate_canonical_pointer(self, _read_issue):
        with self.assertRaisesRegex(RuntimeError, "duplicate_pointer"):
            collect_observation(
                self.project, [item(item_id="PVTI_a"), item(item_id="PVTI_b")],
                "source-token", self.fingerprint, self.ledger,
            )

    @patch("tools.ci.reconcile_private_project_ledger.read_issue", return_value={**ISSUE, "state": "closed"})
    def test_rejects_closed_issue_with_ready_lifecycle(self, _read_issue):
        with self.assertRaisesRegex(RuntimeError, "lifecycle_issue_state_conflict"):
            collect_observation(self.project, [item()], "source-token", self.fingerprint, self.ledger)

    @patch("tools.ci.reconcile_private_project_ledger.read_issue", return_value=ISSUE)
    def test_rejects_invalid_lifecycle_option_identity(self, _read_issue):
        invalid = item()
        invalid["fieldValues"]["nodes"][0]["optionId"] = "wrong-option"
        with self.assertRaisesRegex(RuntimeError, "lifecycle_value_invalid"):
            collect_observation(self.project, [invalid], "source-token", self.fingerprint, self.ledger)

    @patch("tools.ci.reconcile_private_project_ledger.read_issue", return_value=ISSUE)
    def test_rejects_project_item_count_outside_one_card_bound(self, _read_issue):
        with self.assertRaisesRegex(RuntimeError, "observation_count_out_of_bounds"):
            collect_observation(
                self.project, [item(issue_number=47), item(issue_number=48, item_id="PVTI_other")],
                "source-token", self.fingerprint, self.ledger,
            )


if __name__ == "__main__":
    unittest.main()
