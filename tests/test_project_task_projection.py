"""Offline contract tests for canonical Project task projection."""
from __future__ import annotations
import unittest
from tools.project_task_projection import ProjectionError, run_projection
from tools.projects_v2 import parse_source_issue_pointer


def snapshot():
    return {"schema_version": 1, "baseline_ref": "ci/humshri-0045-baseline",
        "baseline_commit_sha": "a" * 40, "registry_path": "PROJECT_MEMORY/PATCH_BACKLOG.md",
        "registry_blob_sha": "b" * 40, "eligible_task_count": 1,
        "eligible_tasks": [{"task_id": "HUM-047", "issue_number": 47, "priority": "P0",
            "target_build": "next", "manifest_sha256": "c" * 64,
            "manifest_source_file_count": 5, "manifest_candidate_write_path_count": 4,
            "requires_physical_device": True, "dependency_count": 0,
            "dependencies_satisfied": True}]}


def project():
    return {"id": "PVT_project_123", "title": "Humshri Development", "closed": False,
        "public": False, "viewerCanUpdate": True, "fields": {"nodes": [{
            "__typename": "ProjectV2SingleSelectField", "name": "Lifecycle",
            "options": [{"name": name} for name in [
                "Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"]]}]}}


class FakeClient:
    def __init__(self):
        self.items, self.created = [], 0
    def get_project(self, *_args):
        return project()
    def list_project_items(self, _project_id):
        return list(self.items)
    def add_draft_projection(self, _project_id, title, pointer):
        self.created += 1
        item_id = f"item_{self.created}"
        self.items.append({"id": item_id, "content": {"__typename": "DraftIssue",
            "title": title, "body": "humshri_dispatch_schema=1\\nsource_issue=" + pointer + "\\n"},
            "fieldValues": {"nodes": []}})
        return item_id, True


def issue_reader(number):
    return {"state": "open", "node_id": f"ISSUE_node_{number}"}


class ProjectTaskProjectionTests(unittest.TestCase):
    def test_creates_minimal_pointer_card_without_lifecycle_or_execution(self):
        client = FakeClient()
        result = run_projection(client, registry_snapshot=snapshot(), issue_reader=issue_reader)
        self.assertEqual(result["created_card_count"], 1)
        self.assertEqual(result["lifecycle_values_written"], 0)
        self.assertFalse(result["execution_authorized"])
        content = client.items[0]["content"]
        self.assertEqual(content["title"], "Humshri task")
        self.assertEqual(parse_source_issue_pointer(content["body"]), "RelictSNG/Humshri-GPT#47")
        self.assertEqual(client.items[0]["fieldValues"]["nodes"], [])

    def test_idempotent_for_existing_pointer(self):
        client = FakeClient()
        run_projection(client, registry_snapshot=snapshot(), issue_reader=issue_reader)
        second = run_projection(client, registry_snapshot=snapshot(), issue_reader=issue_reader)
        self.assertEqual(second["created_card_count"], 0)
        self.assertEqual(second["existing_card_count"], 1)
        self.assertEqual(client.created, 1)

    def test_closed_issue_blocks_before_any_write(self):
        client = FakeClient()
        with self.assertRaises(ProjectionError):
            run_projection(client, registry_snapshot=snapshot(),
                issue_reader=lambda _number: {"state": "closed"})
        self.assertEqual(client.created, 0)

    def test_duplicate_pointers_fail_closed(self):
        client = FakeClient()
        item = {"id": "dup", "content": {"__typename": "DraftIssue",
            "title": "Humshri task",
            "body": "humshri_dispatch_schema=1\\nsource_issue=RelictSNG/Humshri-GPT#47\\n"}}
        client.items = [item, dict(item, id="dup2")]
        with self.assertRaises(ProjectionError) as caught:
            run_projection(client, registry_snapshot=snapshot(), issue_reader=issue_reader)
        self.assertEqual(caught.exception.code, "duplicate_project_projection")
        self.assertEqual(client.created, 0)

    def test_public_project_is_rejected(self):
        client = FakeClient()
        client.get_project = lambda *_args: dict(project(), public=True)
        with self.assertRaises(ProjectionError):
            run_projection(client, registry_snapshot=snapshot(), issue_reader=issue_reader)
        self.assertEqual(client.created, 0)


if __name__ == "__main__":
    unittest.main()
