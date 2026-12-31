import copy
import unittest

from tools.project_schema_fingerprint import (
    ProjectSchemaFingerprintError,
    build_project_schema_fingerprint,
)


def project():
    names = ["Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"]
    return {
        "id": "PVT_kwHOAAA",
        "title": "Humshri Development",
        "closed": False,
        "public": False,
        "fields": {
            "nodes": [
                {
                    "__typename": "ProjectV2SingleSelectField",
                    "id": "PVTSSF_lifecycle",
                    "name": "Lifecycle",
                    "options": [
                        {"id": "opt_" + str(index), "name": name}
                        for index, name in enumerate(names)
                    ],
                }
            ]
        },
    }


class ProjectSchemaFingerprintTests(unittest.TestCase):
    def test_fingerprint_is_deterministic_and_option_order_independent(self):
        value = project()
        expected = build_project_schema_fingerprint(value)
        value["fields"]["nodes"][0]["options"].reverse()
        self.assertEqual(build_project_schema_fingerprint(value), expected)

    def test_project_identity_changes_fingerprint(self):
        value = project()
        first = build_project_schema_fingerprint(value)
        value["id"] = "PVT_kwHOAAB"
        self.assertNotEqual(build_project_schema_fingerprint(value), first)

    def test_lifecycle_field_id_changes_fingerprint(self):
        value = project()
        first = build_project_schema_fingerprint(value)
        value["fields"]["nodes"][0]["id"] = "PVTSSF_other"
        self.assertNotEqual(build_project_schema_fingerprint(value), first)

    def test_lifecycle_option_id_changes_fingerprint(self):
        value = project()
        first = build_project_schema_fingerprint(value)
        value["fields"]["nodes"][0]["options"][0]["id"] = "opt_changed"
        self.assertNotEqual(build_project_schema_fingerprint(value), first)

    def test_missing_lifecycle_option_fails_closed(self):
        value = project()
        value["fields"]["nodes"][0]["options"].pop()
        with self.assertRaisesRegex(ProjectSchemaFingerprintError, "option_set_mismatch"):
            build_project_schema_fingerprint(value)

    def test_duplicate_lifecycle_field_fails_closed(self):
        value = project()
        value["fields"]["nodes"].append(copy.deepcopy(value["fields"]["nodes"][0]))
        with self.assertRaisesRegex(ProjectSchemaFingerprintError, "not_unique"):
            build_project_schema_fingerprint(value)

    def test_public_or_closed_project_fails_closed(self):
        for field, invalid in (("public", True), ("closed", True)):
            value = project()
            value[field] = invalid
            with self.assertRaises(ProjectSchemaFingerprintError):
                build_project_schema_fingerprint(value)

    def test_input_is_not_mutated(self):
        value = project()
        before = copy.deepcopy(value)
        build_project_schema_fingerprint(value)
        self.assertEqual(value, before)


if __name__ == "__main__":
    unittest.main()
