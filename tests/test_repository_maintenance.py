"""Prevent previously archived visitor content and one-shot workflows resurfacing."""
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
RETIRED = {
    "queue-v2-offline-tests.yml": "queue-v2-test-request.json",
    "private-pr336-offline-validation.yml": "private-pr336-validation-request.json",
    "private-hum-047-lease-v2-validation.yml": "private-hum-047-lease-v2-validation-request.json",
    "infrastructure-reviewer-offline-tests.yml": "infrastructure-reviewer-test-request.json",
}


class RepositoryMaintenanceTests(unittest.TestCase):
    def test_archived_one_shots_are_not_executable(self):
        for workflow, request in RETIRED.items():
            with self.subTest(workflow=workflow):
                self.assertFalse((ROOT / ".github/workflows" / workflow).exists())
                self.assertFalse((ROOT / "tools/ci" / request).exists())
                archive = ROOT / "docs/archive/retired-validation"
                self.assertTrue((archive / "workflows" / workflow).is_file())
                self.assertIs(json.loads((archive / "requests" / request).read_text())["enabled"], False)

    def test_public_readme_and_notices_match_snapshot(self):
        gradle = (ROOT / "app/build.gradle.kts").read_text()
        readme = (ROOT / "README.md").read_text()
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()
        if "geckoview-beta-arm64-v8a" in gradle:
            self.assertIn("arm64-v8a", readme)
        if not re.search(r'implementation\("com\.posthog:posthog-android:', gradle):
            self.assertNotIn("| PostHog Android SDK |", notices)

    def test_old_build_requests_are_archived(self):
        self.assertFalse(list(ROOT.glob("BUILD_REQUEST_*.md")))
        self.assertGreaterEqual(len(list((ROOT / "docs/archive/build-requests").glob("BUILD_REQUEST_*.md"))), 5)
