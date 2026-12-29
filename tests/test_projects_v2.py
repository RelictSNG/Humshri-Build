"""Contract tests for the trusted-host Projects v2 adapter."""
from __future__ import annotations

import io
import json
import unittest
from unittest.mock import patch

from tools.projects_v2 import GitHubProjectsError, ProjectsV2Client, parse_source_issue_pointer


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit=-1):
        return self.payload


def response(data):
    return FakeResponse({"data": data})


class ProjectsV2Tests(unittest.TestCase):
    def setUp(self):
        self.client = ProjectsV2Client("test-token")

    def test_missing_token_fails_closed(self):
        with self.assertRaises(GitHubProjectsError) as caught:
            ProjectsV2Client("")
        self.assertEqual(caught.exception.code, "token_missing")

    def test_graphql_error_is_sanitized(self):
        with patch("urllib.request.urlopen", return_value=FakeResponse({
            "errors": [{"message": "sensitive server detail", "extensions": {"code": "FORBIDDEN"}}]
        })):
            with self.assertRaises(GitHubProjectsError) as caught:
                self.client.execute("query { viewer { login } }")
        self.assertEqual(caught.exception.code, "forbidden")
        self.assertNotIn("sensitive", str(caught.exception))

    def test_project_schema_discovery(self):
        payload = response({"user": {"projectV2": {
            "id": "PVT_kwDOAAAAAA", "title": "Humshri Planner", "public": False,
            "fields": {"nodes": []},
        }}})
        with patch("urllib.request.urlopen", return_value=payload):
            project = self.client.get_project("user", "RelictSNG", 7)
        self.assertEqual(project["title"], "Humshri Planner")
        self.assertFalse(project["public"])

    def test_existing_issue_is_not_added_twice(self):
        payload = response({"node": {"items": {
            "nodes": [{"id": "PVTI_1234", "content": {"__typename": "Issue", "id": "I_kwDO1234"}}],
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        with patch("urllib.request.urlopen", return_value=payload) as mocked:
            item_id, created = self.client.add_issue("PVT_kwDOAAAAAA", "I_kwDO1234")
        self.assertEqual(item_id, "PVTI_1234")
        self.assertFalse(created)
        self.assertEqual(mocked.call_count, 1)

    def test_add_issue_mutates_only_when_missing(self):
        empty = response({"node": {"items": {
            "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        added = response({"addProjectV2ItemById": {"item": {"id": "PVTI_5678"}}})
        with patch("urllib.request.urlopen", side_effect=[empty, added]) as mocked:
            item_id, created = self.client.add_issue("PVT_kwDOAAAAAA", "I_kwDO5678")
        self.assertEqual(item_id, "PVTI_5678")
        self.assertTrue(created)
        self.assertEqual(mocked.call_count, 2)

    def test_select_option_must_exist_in_live_schema(self):
        schema = {"id": "PVT_kwDOAAAAAA", "fields": {"nodes": [{
            "__typename": "ProjectV2SingleSelectField",
            "id": "PVTSSF_1234",
            "options": [{"id": "opt_ready", "name": "Ready"}],
        }]}}
        current = response({"node": {"fieldValues": {"nodes": []}}})
        updated = response({"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": "PVTI_1234"}}})
        with patch("urllib.request.urlopen", side_effect=[current, updated]) as mocked:
            changed = self.client.set_single_select(
                "PVT_kwDOAAAAAA", "PVTI_1234", "PVTSSF_1234", "opt_ready",
                project_schema=schema,
            )
        self.assertTrue(changed)
        self.assertEqual(mocked.call_count, 2)
        with self.assertRaises(GitHubProjectsError) as caught:
            self.client.set_single_select(
                "PVT_kwDOAAAAAA", "PVTI_1234", "PVTSSF_1234", "invented",
                project_schema=schema,
            )
        self.assertEqual(caught.exception.code, "single_select_option_not_in_schema")

    def test_same_single_select_value_is_a_noop(self):
        schema = {"id": "PVT_kwDOAAAAAA", "fields": {"nodes": [{
            "__typename": "ProjectV2SingleSelectField",
            "id": "PVTSSF_1234",
            "options": [{"id": "opt_ready", "name": "Ready"}],
        }]}}
        current = response({"node": {"fieldValues": {"nodes": [{
            "optionId": "opt_ready", "field": {"id": "PVTSSF_1234"},
        }]}}})
        with patch("urllib.request.urlopen", return_value=current) as mocked:
            changed = self.client.set_single_select(
                "PVT_kwDOAAAAAA", "PVTI_1234", "PVTSSF_1234", "opt_ready",
                project_schema=schema,
            )
        self.assertFalse(changed)
        self.assertEqual(mocked.call_count, 1)


    def test_single_select_refuses_missing_item_before_mutation(self):
        schema = {"id": "PVT_kwDOAAAAAA", "fields": {"nodes": [{
            "__typename": "ProjectV2SingleSelectField",
            "id": "PVTSSF_1234",
            "options": [{"id": "opt_ready", "name": "Ready"}],
        }]}}
        missing = response({"node": None})
        with patch("urllib.request.urlopen", return_value=missing) as mocked:
            with self.assertRaises(GitHubProjectsError) as caught:
                self.client.set_single_select(
                    "PVT_kwDOAAAAAA", "PVTI_1234", "PVTSSF_1234", "opt_ready",
                    project_schema=schema,
                )
        self.assertEqual(caught.exception.code, "project_item_not_found_or_unavailable")
        self.assertEqual(mocked.call_count, 1)

    def test_pagination_requires_cursor(self):
        first = response({"node": {"items": {
            "nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": "cursor-1"},
        }}})
        second = response({"node": {"items": {
            "nodes": [{"id": "PVTI_9999", "content": {"id": "I_kwDO9999"}}],
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        with patch("urllib.request.urlopen", side_effect=[first, second]) as mocked:
            item = self.client.find_issue_item("PVT_kwDOAAAAAA", "I_kwDO9999")
        self.assertEqual(item["id"], "PVTI_9999")
        self.assertEqual(mocked.call_count, 2)


    def test_source_issue_pointer_is_strict_and_versioned(self):
        valid = "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#47\n"
        self.assertEqual(parse_source_issue_pointer(valid), "RelictSNG/Humshri-GPT#47")
        self.assertIsNone(parse_source_issue_pointer(
            "humshri_dispatch_schema=2\nsource_issue=RelictSNG/Humshri-GPT#47"
        ))
        self.assertIsNone(parse_source_issue_pointer(
            "humshri_dispatch_schema=1\nsource_issue=octocat/other#47"
        ))
        self.assertIsNone(parse_source_issue_pointer(
            "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#47\nsource_issue=RelictSNG/Humshri-GPT#48"
        ))
        self.assertIsNone(parse_source_issue_pointer(
            "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#47\nextra=not-allowed"
        ))
        self.assertIsNone(parse_source_issue_pointer("x" * 4097))

    def test_draft_projection_is_idempotent_when_present(self):
        body = "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#47\n"
        payload = response({"node": {"items": {
            "nodes": [{"id": "PVTI_DRAFT1", "content": {
                "__typename": "DraftIssue", "title": "Session recovery", "body": body,
            }, "fieldValues": {"nodes": []}}],
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        with patch("urllib.request.urlopen", return_value=payload) as mocked:
            item_id, created = self.client.add_draft_projection(
                "PVT_kwDOAAAAAA", "Session recovery", "RelictSNG/Humshri-GPT#47"
            )
        self.assertEqual(item_id, "PVTI_DRAFT1")
        self.assertFalse(created)
        self.assertEqual(mocked.call_count, 1)

    def test_draft_projection_creates_only_after_absence_check(self):
        empty = response({"node": {"items": {
            "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        added = response({"addProjectV2DraftIssue": {"projectItem": {"id": "PVTI_DRAFT2"}}})
        with patch("urllib.request.urlopen", side_effect=[empty, added]) as mocked:
            item_id, created = self.client.add_draft_projection(
                "PVT_kwDOAAAAAA", "Session recovery", "RelictSNG/Humshri-GPT#47",
            )
        self.assertEqual(item_id, "PVTI_DRAFT2")
        self.assertTrue(created)
        self.assertEqual(mocked.call_count, 2)
        payload = json.loads(mocked.call_args_list[1].args[0].data)
        self.assertIn("addProjectV2DraftIssue", payload["query"])
        self.assertEqual(
            payload["variables"]["body"],
            "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#47\n",
        )

    def test_delete_draft_projection_verifies_identity_and_read_after_write(self):
        body = "humshri_dispatch_schema=1\\nsource_issue=RelictSNG/Humshri-GPT#47\\n"
        existing = response({"node": {"items": {
            "nodes": [{"id": "PVTI_DRAFT1", "content": {
                "__typename": "DraftIssue", "body": body,
            }}],
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        deleted = response({"deleteProjectV2Item": {"deletedItemId": "PVTI_DRAFT1"}})
        empty = response({"node": {"items": {
            "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        with patch("urllib.request.urlopen", side_effect=[existing, deleted, empty]) as mocked:
            result = self.client.delete_draft_projection(
                "PVT_kwDOAAAAAA", "RelictSNG/Humshri-GPT#47", "PVTI_DRAFT1",
            )
        self.assertTrue(result)
        self.assertEqual(mocked.call_count, 3)
        payload = json.loads(mocked.call_args_list[1].args[0].data)
        self.assertIn("deleteProjectV2Item", payload["query"])
        self.assertEqual(payload["variables"], {
            "projectId": "PVT_kwDOAAAAAA", "itemId": "PVTI_DRAFT1",
        })

    def test_delete_draft_projection_refuses_item_id_mismatch(self):
        body = "humshri_dispatch_schema=1\\nsource_issue=RelictSNG/Humshri-GPT#47\\n"
        existing = response({"node": {"items": {
            "nodes": [{"id": "PVTI_DRAFT1", "content": {
                "__typename": "DraftIssue", "body": body,
            }}],
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        with patch("urllib.request.urlopen", return_value=existing) as mocked:
            with self.assertRaises(GitHubProjectsError) as caught:
                self.client.delete_draft_projection(
                    "PVT_kwDOAAAAAA", "RelictSNG/Humshri-GPT#47", "PVTI_OTHER",
                )
        self.assertEqual(caught.exception.code, "draft_projection_item_id_mismatch")
        self.assertEqual(mocked.call_count, 1)

    def test_delete_draft_projection_recovers_ambiguous_mutation_by_reconciliation(self):
        body = "humshri_dispatch_schema=1\\nsource_issue=RelictSNG/Humshri-GPT#47\\n"
        existing = response({"node": {"items": {
            "nodes": [{"id": "PVTI_DRAFT1", "content": {
                "__typename": "DraftIssue", "body": body,
            }}],
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        ambiguous = FakeResponse({"errors": [{"message": "ambiguous", "extensions": {"code": "INTERNAL"}}]})
        empty = response({"node": {"items": {
            "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        with patch("urllib.request.urlopen", side_effect=[existing, ambiguous, empty]) as mocked:
            result = self.client.delete_draft_projection(
                "PVT_kwDOAAAAAA", "RelictSNG/Humshri-GPT#47", "PVTI_DRAFT1",
            )
        self.assertTrue(result)
        self.assertEqual(mocked.call_count, 3)

    def test_delete_draft_projection_is_noop_when_pointer_is_absent(self):
        empty = response({"node": {"items": {
            "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        with patch("urllib.request.urlopen", return_value=empty) as mocked:
            result = self.client.delete_draft_projection(
                "PVT_kwDOAAAAAA", "RelictSNG/Humshri-GPT#47", "PVTI_DRAFT1",
            )
        self.assertFalse(result)
        self.assertEqual(mocked.call_count, 1)

    def test_duplicate_draft_projections_fail_closed(self):
        body = "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#47\n"
        payload = response({"node": {"items": {
            "nodes": [
                {"id": "PVTI_DRAFT1", "content": {"__typename": "DraftIssue", "body": body}},
                {"id": "PVTI_DRAFT2", "content": {"__typename": "DraftIssue", "body": body}},
            ],
            "pageInfo": {"hasNextPage": False, "endCursor": None},
        }}})
        with patch("urllib.request.urlopen", return_value=payload):
            with self.assertRaises(GitHubProjectsError) as caught:
                self.client.find_draft_projection("PVT_kwDOAAAAAA", "RelictSNG/Humshri-GPT#47")
        self.assertEqual(caught.exception.code, "duplicate_project_projection")

    def test_draft_projection_rejects_non_allowlisted_issue(self):
        with self.assertRaises(GitHubProjectsError) as caught:
            self.client.add_draft_projection(
                "PVT_kwDOAAAAAA", "Unsafe", "other/private#47"
            )
        self.assertEqual(caught.exception.code, "source_issue_pointer_invalid")



if __name__ == "__main__":
    unittest.main()
