import unittest

from tools.project_lifecycle_reconcile import (
    KNOWN_BASELINE_SHA, KNOWN_DRAFT_PR, KNOWN_DRAFT_PR_UPDATED_AT,
    KNOWN_DRAFT_PR_STATE, KNOWN_DRAFT_PR_IS_DRAFT,
    LifecycleReconcileError, reconcile_known_validating_card,
)


class FakeProjectClient:
    def __init__(self, status="Ready", duplicate=False):
        self.status = status
        self.duplicate = duplicate
        self.mutations = 0
        self.project = {
            "id": "PVT_project", "title": "Humshri Development",
            "closed": False, "public": False, "viewerCanUpdate": True,
            "fields": {"nodes": [{
                "__typename": "ProjectV2SingleSelectField",
                "id": "PVT_lifecycle", "name": "Lifecycle",
                "options": [{"id": "opt-testing", "name": "Testing"}],
            }]},
        }
        self.item = {
            "id": "PVTI_47",
            "content": {
                "__typename": "DraftIssue",
                "body": "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#47",
            },
            "fieldValues": {"nodes": [{
                "name": status, "field": {"name": "Lifecycle"},
            }]},
        }

    def get_project(self, *_args):
        return self.project

    def list_project_items(self, *_args):
        return [self.item, dict(self.item, id="PVTI_duplicate")] if self.duplicate else [self.item]

    def set_single_select(self, *_args, **_kwargs):
        self.mutations += 1
        self.status = "Testing"
        self.item["fieldValues"]["nodes"][0]["name"] = "Testing"


def snapshot():
    return {
        "baseline_ref": "ci/humshri-0045-baseline",
        "baseline_commit_sha": KNOWN_BASELINE_SHA,
    }


class KnownValidatingLifecycleTests(unittest.TestCase):
    def reconcile(self, client, issue=None, registry=None):
        return reconcile_known_validating_card(
            "projects-token", "source-token",
            snapshot() if registry is None else registry,
            client=client,
            issue_reader=lambda: {"state": "open"} if issue is None else issue,
        )

    def test_ready_card_for_known_validating_task_moves_to_testing(self):
        client = FakeProjectClient(status="Ready")
        self.assertEqual(self.reconcile(client), "demoted_ready_to_testing")
        self.assertEqual(client.status, "Testing")
        self.assertEqual(client.item["fieldValues"]["nodes"][0]["name"], "Testing")
        self.assertEqual(client.mutations, 1)

    def test_testing_card_is_idempotent(self):
        client = FakeProjectClient(status="Testing")
        self.assertEqual(self.reconcile(client), "already_testing")
        self.assertEqual(client.mutations, 0)

    def test_other_non_ready_status_is_preserved(self):
        client = FakeProjectClient(status="In Progress")
        self.assertEqual(self.reconcile(client), "already_non_ready")
        self.assertEqual(client.mutations, 0)

    def test_duplicate_project_card_fails_closed(self):
        client = FakeProjectClient(status="Ready", duplicate=True)
        with self.assertRaisesRegex(LifecycleReconcileError, "not_unique"):
            self.reconcile(client)
        self.assertEqual(client.mutations, 0)

    def test_closed_issue_fails_closed(self):
        client = FakeProjectClient(status="Ready")
        with self.assertRaisesRegex(LifecycleReconcileError, "issue_not_open"):
            self.reconcile(client, issue={"state": "closed"})
        self.assertEqual(client.mutations, 0)

    def test_verified_draft_pr_attestation_is_pinned(self):
        self.assertEqual(KNOWN_DRAFT_PR, 362)
        self.assertEqual(KNOWN_DRAFT_PR_STATE, "open")
        self.assertIs(KNOWN_DRAFT_PR_IS_DRAFT, True)
        self.assertEqual(KNOWN_DRAFT_PR_UPDATED_AT, "2027-01-01T17:07:47Z")

    def test_baseline_change_fails_closed(self):
        client = FakeProjectClient(status="Ready")
        with self.assertRaisesRegex(LifecycleReconcileError, "baseline_changed"):
            self.reconcile(client, registry={"baseline_ref": "ci/humshri-0045-baseline", "baseline_commit_sha": "0" * 40})
        self.assertEqual(client.mutations, 0)


if __name__ == "__main__":
    unittest.main()
