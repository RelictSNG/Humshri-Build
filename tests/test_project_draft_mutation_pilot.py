from __future__ import annotations

import unittest

from tools.project_draft_mutation_pilot import (
    PILOT_TITLE_PREFIX,
    SOURCE_ISSUE,
    run_cleanup,
    run_pilot,
)
from tools.projects_v2 import GitHubProjectsError


class FakeClient:
    def __init__(self, *, can_update=True, add_mode="normal", visibility_delay=0, stale_after_delete_reads=0):
        self.project = {
            "id": "PVT_kwDOAAAAAA",
            "title": "Humshri Development",
            "closed": False,
            "public": False,
            "viewerCanUpdate": can_update,
        }
        self.item = None
        self.add_mode = add_mode
        self.visibility_delay = visibility_delay
        self.pending_visibility_reads = 0
        self.stale_after_delete_reads = stale_after_delete_reads
        self.stale_reads_remaining = 0
        self.stale_item = None
        self.calls = []

    def get_project(self, owner_type, owner_login, number):
        self.calls.append("get_project")
        return self.project

    def list_project_items(self, project_id):
        self.calls.append("list")
        if project_id != "PVT_kwDOAAAAAA":
            raise AssertionError("unexpected project")
        if self.item is not None and self.pending_visibility_reads:
            self.pending_visibility_reads -= 1
            return []
        if self.item is None and self.stale_item is not None and self.stale_reads_remaining:
            self.stale_reads_remaining -= 1
            return [self.stale_item]
        if self.stale_reads_remaining == 0:
            self.stale_item = None
        return [self.item] if self.item is not None else []

    def add_draft_projection(self, project_id, title, source_issue):
        self.calls.append("add")
        self.assert_project_and_source(project_id, source_issue)
        self.item = {
            "id": "PVTI_SYNTHETIC1",
            "content": {
                "__typename": "DraftIssue",
                "title": title if self.add_mode != "wrong_title" else "Not this run",
                "body": "humshri_dispatch_schema=1\nsource_issue=" + SOURCE_ISSUE + "\n",
            },
        }
        self.pending_visibility_reads = self.visibility_delay
        if self.add_mode == "ambiguous":
            raise GitHubProjectsError("transport_error")
        return self.item["id"], True

    def execute(self, query, variables):
        self.calls.append("delete")
        if "deleteProjectV2Item" not in query:
            raise AssertionError("unexpected mutation")
        if variables != {"projectId": "PVT_kwDOAAAAAA", "itemId": "PVTI_SYNTHETIC1"}:
            raise AssertionError("unexpected mutation target")
        self.stale_item = self.item
        self.stale_reads_remaining = self.stale_after_delete_reads
        self.item = None
        return {"deleteProjectV2Item": {"deletedItemId": "PVTI_SYNTHETIC1"}}

    @staticmethod
    def assert_project_and_source(project_id, source_issue):
        if project_id != "PVT_kwDOAAAAAA" or source_issue != SOURCE_ISSUE:
            raise AssertionError("unexpected pilot target")


class ProjectDraftMutationPilotTests(unittest.TestCase):
    def test_create_verify_delete_cycle(self):
        client = FakeClient()
        result = run_pilot(client, run_id="12345", issue_is_absent=lambda: True)
        self.assertEqual(result["result"], "reversible_project_draft_pilot_passed")
        self.assertIsNone(client.item)
        self.assertEqual(client.calls, ["get_project", "list", "add", "list", "delete", "list"])

    def test_create_and_delete_wait_for_eventual_project_visibility(self):
        client = FakeClient(visibility_delay=1, stale_after_delete_reads=1)
        result = run_pilot(client, run_id="12345", issue_is_absent=lambda: True)
        self.assertEqual(result["result"], "reversible_project_draft_pilot_passed")
        self.assertIsNone(client.item)
        self.assertGreaterEqual(client.calls.count("list"), 5)

    def test_write_permission_is_required_before_any_mutation(self):
        client = FakeClient(can_update=False)
        with self.assertRaises(GitHubProjectsError) as caught:
            run_pilot(client, run_id="12345", issue_is_absent=lambda: True)
        self.assertEqual(caught.exception.code, "project_write_permission_missing")
        self.assertEqual(client.calls, ["get_project"])

    def test_reserved_issue_pointer_must_be_confirmed_absent(self):
        client = FakeClient()
        with self.assertRaises(GitHubProjectsError) as caught:
            run_pilot(client, run_id="12345", issue_is_absent=lambda: False)
        self.assertEqual(caught.exception.code, "sentinel_issue_is_not_absent")
        self.assertEqual(client.calls, ["get_project"])

    def test_ambiguous_add_is_reconciled_and_our_exact_item_is_cleaned(self):
        client = FakeClient(add_mode="ambiguous")
        with self.assertRaises(GitHubProjectsError) as caught:
            run_pilot(client, run_id="12345", issue_is_absent=lambda: True)
        self.assertEqual(caught.exception.code, "transport_error")
        self.assertIsNone(client.item)
        self.assertEqual(client.calls[-2:], ["delete", "list"])

    def test_cleanup_never_deletes_a_different_run_title(self):
        client = FakeClient(add_mode="wrong_title")
        with self.assertRaises(GitHubProjectsError) as caught:
            run_pilot(client, run_id="12345", issue_is_absent=lambda: True)
        self.assertEqual(caught.exception.code, "pilot_failed_cleanup_not_confirmed")
        self.assertEqual(client.item["content"]["title"], "Not this run")
        self.assertNotIn("delete", client.calls)

    def test_cleanup_mode_deletes_only_exact_run_title_and_pointer(self):
        client = FakeClient()
        client.item = {
            "id": "PVTI_SYNTHETIC1",
            "content": {
                "__typename": "DraftIssue",
                "title": PILOT_TITLE_PREFIX + "12345",
                "body": "humshri_dispatch_schema=1\nsource_issue=" + SOURCE_ISSUE + "\n",
            },
        }
        result = run_cleanup(client, run_id="12345")
        self.assertEqual(result["result"], "synthetic_project_draft_cleanup_confirmed")
        self.assertIsNone(client.item)
        self.assertEqual(client.calls, ["get_project", "list", "delete", "list"])

    def test_cleanup_mode_refuses_different_title(self):
        client = FakeClient(add_mode="wrong_title")
        client.item = {
            "id": "PVTI_SYNTHETIC1",
            "content": {
                "__typename": "DraftIssue",
                "title": "Not this run",
                "body": "humshri_dispatch_schema=1\nsource_issue=" + SOURCE_ISSUE + "\n",
            },
        }
        with self.assertRaises(GitHubProjectsError) as caught:
            run_cleanup(client, run_id="12345")
        self.assertEqual(caught.exception.code, "pilot_cleanup_target_not_unique")
        self.assertIsNotNone(client.item)
        self.assertNotIn("delete", client.calls)


if __name__ == "__main__":
    unittest.main()
