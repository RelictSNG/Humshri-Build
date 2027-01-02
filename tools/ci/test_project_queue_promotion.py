import unittest
from unittest.mock import patch

from tools.project_dispatcher_preflight import EXPECTED_PRIVATE_SOURCE_SHA
from tools.project_queue_promotion import promote_selected_issue
from tools.projects_v2 import GitHubProjectsError


def snapshot(issue=45):
    return {
        "schema_version": 1,
        "source_commit_sha": EXPECTED_PRIVATE_SOURCE_SHA,
        "baseline_ref": "ci/humshri-0045-baseline",
        "baseline_commit_sha": "b" * 40,
        "registry_path": "PROJECT_MEMORY/PATCH_BACKLOG.md",
        "registry_blob_sha": "c" * 40,
        "eligible_task_count": 1,
        "eligible_tasks": [{
            "task_id": "HUM-045", "issue_number": issue, "priority": "P0",
            "target_build": "next", "manifest_sha256": "d" * 64,
            "manifest_source_file_count": 5, "manifest_candidate_write_path_count": 7,
            "requires_physical_device": True, "issue_title_sha256": "e" * 64,
            "issue_updated_at_sha256": "f" * 64, "dependency_count": 0,
            "dependencies_satisfied": True, "write_path_hashes": ["1" * 64],
            "worker_lane": "lane-123456789abc",
        }],
    }


class FakeClient:
    def __init__(self, status="Backlog", duplicate=False, missing=False):
        self.status = status
        self.duplicate = duplicate
        self.missing = missing
        self.created = False
        self.mutations = 0

    def get_project(self, *_):
        return {
            "id": "PVT_project", "title": "Humshri Development",
            "closed": False, "public": False, "viewerCanUpdate": True,
            "fields": {"nodes": [{
                "__typename": "ProjectV2SingleSelectField", "id": "PVT_field",
                "name": "Lifecycle", "options": [
                    {"id": "opt-ready", "name": "Ready"},
                    {"id": "opt-backlog", "name": "Backlog"},
                ],
            }]},
        }

    def list_project_items(self, _):
        if self.missing:
            return []
        count = 2 if self.duplicate else 1
        return [{
            "id": "PVTI_item" + str(i),
            "content": {"__typename": "DraftIssue",
                        "body": "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#45"},
            "fieldValues": {"nodes": [{
                "name": self.status, "field": {"name": "Lifecycle"},
            }]},
        } for i in range(count)]

    def add_draft_projection(self, _project_id, _title, _pointer):
        self.missing = False
        self.created = True
        self.status = None
        return ("PVTI_created", True)

    def set_single_select(self, *_args, **_kwargs):
        self.mutations += 1
        self.status = "Ready"


class PromotionTests(unittest.TestCase):
    @patch("tools.project_queue_promotion.ProjectsV2Client")
    @patch("tools.project_queue_promotion.read_canonical_issue_state", return_value={"state": "open"})
    def test_promotes_only_unique_open_registry_eligible_backlog_card(self, _issue, client_cls):
        client = FakeClient()
        client_cls.return_value = client
        result = promote_selected_issue("projects-token", "source-token", snapshot(), 45)
        self.assertEqual(result, "promoted")
        self.assertEqual(client.mutations, 1)
        self.assertEqual(client.status, "Ready")

    @patch("tools.project_queue_promotion.ProjectsV2Client")
    @patch("tools.project_queue_promotion.read_canonical_issue_state", return_value={"state": "open"})
    def test_missing_canonical_projection_is_created_then_promoted(self, _issue, client_cls):
        client = FakeClient(missing=True)
        client_cls.return_value = client
        result = promote_selected_issue("p", "s", snapshot(), 45)
        self.assertEqual(result, "promoted")
        self.assertTrue(client.created)
        self.assertEqual(client.mutations, 1)
        self.assertEqual(client.status, "Ready")

    @patch("tools.project_queue_promotion.ProjectsV2Client")
    @patch("tools.project_queue_promotion.read_canonical_issue_state", return_value={"state": "open"})
    def test_unique_eligible_card_with_unset_lifecycle_is_promoted(self, _issue, client_cls):
        client = FakeClient(status=None)
        client_cls.return_value = client
        self.assertEqual(promote_selected_issue("p", "s", snapshot(), 45), "promoted")
        self.assertEqual(client.mutations, 1)
        self.assertEqual(client.status, "Ready")

    @patch("tools.project_queue_promotion.ProjectsV2Client")
    @patch("tools.project_queue_promotion.read_canonical_issue_state", return_value={"state": "open"})
    def test_already_ready_is_idempotent(self, _issue, client_cls):
        client = FakeClient(status="Ready")
        client_cls.return_value = client
        self.assertEqual(promote_selected_issue("p", "s", snapshot(), 45), "already_ready")
        self.assertEqual(client.mutations, 0)

    @patch("tools.project_queue_promotion.ProjectsV2Client")
    @patch("tools.project_queue_promotion.read_canonical_issue_state", return_value={"state": "open"})
    def test_duplicate_cards_fail_closed(self, _issue, client_cls):
        client = FakeClient(duplicate=True)
        client_cls.return_value = client
        with self.assertRaises(GitHubProjectsError):
            promote_selected_issue("p", "s", snapshot(), 45)
        self.assertEqual(client.mutations, 0)

    @patch("tools.project_queue_promotion.ProjectsV2Client")
    @patch("tools.project_queue_promotion.read_canonical_issue_state", return_value={"state": "closed"})
    def test_closed_source_issue_never_mutates_project(self, _issue, client_cls):
        client = FakeClient()
        client_cls.return_value = client
        with self.assertRaises(GitHubProjectsError):
            promote_selected_issue("p", "s", snapshot(), 45)
        client_cls.assert_not_called()

    @patch("tools.project_queue_promotion.ProjectsV2Client")
    @patch("tools.project_queue_promotion.read_canonical_issue_state", return_value={"state": "open"})
    def test_unregistered_issue_never_mutates_project(self, _issue, client_cls):
        client = FakeClient()
        client_cls.return_value = client
        with self.assertRaises(GitHubProjectsError):
            promote_selected_issue("p", "s", snapshot(), 46)
        client_cls.assert_not_called()

    @patch("tools.project_queue_promotion.ProjectsV2Client")
    @patch("tools.project_queue_promotion.read_canonical_issue_state", return_value={"state": "open"})
    def test_non_backlog_state_fails_closed(self, _issue, client_cls):
        client = FakeClient(status="In Progress")
        client_cls.return_value = client
        with self.assertRaises(GitHubProjectsError):
            promote_selected_issue("p", "s", snapshot(), 45)
        self.assertEqual(client.mutations, 0)


if __name__ == "__main__":
    unittest.main()
