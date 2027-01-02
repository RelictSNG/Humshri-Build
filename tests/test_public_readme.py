"""Keep the public landing page concise without changing synchronization pins."""
import json
from pathlib import Path
import re
import unittest

from tools.repository_guardian import extract_sync_shas


ROOT = Path(__file__).resolve().parents[1]


class PublicReadmeTest(unittest.TestCase):
    def test_guest_content_and_machine_pins(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        rendered = re.sub(r"<!--.*?-->", "", readme, flags=re.DOTALL)
        self.assertLess(len(rendered.splitlines()), 45)
        for internal in ("Run workflow", "Current synchronization target",
                         "Humshri-GPT", "HUM-047", "numbered-scalar",
                         "APK SHA-256", "POCO X4 GT"):
            self.assertNotIn(internal, rendered)
        for useful in ("Android 8.0", "GeckoView", "SECURITY.md",
                       "THIRD_PARTY_NOTICES.md", "SOURCE_REVISION.txt"):
            self.assertIn(useful, rendered)
        request = json.loads(
            (ROOT / "tools/ci/public-agent-pipeline-request.json").read_text()
        )
        self.assertEqual(
            extract_sync_shas(readme),
            (request["source_sha"], request["application_baseline_sha"]),
        )

    def test_source_export_does_not_rewrite_guest_readme(self):
        script = (ROOT / "tools/sync_private_source.py").read_text()
        self.assertNotIn("readme_path.write_text", script)
        self.assertIn('(destination / "SOURCE_REVISION.txt").write_text(', script)
