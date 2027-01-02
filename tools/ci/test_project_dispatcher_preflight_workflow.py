"""Regression for standalone scheduler preflight pin drift."""
import re
import unittest
from pathlib import Path


class DispatcherWorkflowPinTests(unittest.TestCase):
    def test_checkout_and_runtime_pin_derive_from_canonical_request(self):
        text = Path(".github/workflows/project-dispatcher-preflight.yml").read_text()
        self.assertIn('tools/ci/public-agent-pipeline-request.json', text)
        self.assertIn('validate_request(pipeline)', text)
        self.assertIn('pipeline["source_sha"] != EXPECTED_PRIVATE_SOURCE_SHA', text)
        self.assertIn('source_sha=" + pipeline["source_sha"]', text)
        self.assertIn('ref: ${{ steps.request.outputs.source_sha }}', text)
        self.assertIn('EXPECTED_PRIVATE_SOURCE_SHA: ${{ steps.request.outputs.source_sha }}', text)
        self.assertNotRegex(text, r'(?m)^\s+ref:\s+[0-9a-f]{40}\s*$')

if __name__=="__main__":unittest.main()
