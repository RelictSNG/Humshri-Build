import tempfile
import unittest
from pathlib import Path

from tools.ci.gradle_failure_diagnostics import classify, summarize


class GradleFailureDiagnosticsTests(unittest.TestCase):
    def test_allowlisted_categories(self):
        cases = {
            "Could not resolve all files for configuration ':app:debugRuntimeClasspath'": "dependency_resolution",
            "No cached version of org.example:missing:1.0 available for offline mode": "offline_dependency_missing",
            "SDK location not found. Define a valid SDK location": "android_sdk_configuration",
            "e: file:///private/project/Secret.kt: unresolved reference: SECRET_VALUE": "kotlin_compilation_failure",
            "There were failing tests. See the report": "unit_test_failure",
            "No matching toolchains found for requested specification": "java_toolchain_configuration",
            "Execution failed for task ':app:testDebugUnitTest'": "gradle_task_failure",
            "some arbitrary private source text": "gradle_failure_unclassified",
        }
        for log_text, expected in cases.items():
            with self.subTest(expected=expected):
                self.assertEqual(classify(log_text), expected)

    def test_summary_never_echoes_raw_log_or_source(self):
        secret = "PRIVATE_SOURCE_SENTINEL api_key=do-not-print"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            path.write_text("e: file:///private/" + secret, encoding="utf-8")
            output = summarize(path)
        self.assertIn("category=kotlin_compilation_failure", output)
        self.assertIn("raw_log=withheld", output)
        self.assertNotIn(secret, output)
        self.assertNotIn("do-not-print", output)

    def test_large_logs_are_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            path.write_bytes(b"x" * (2 * 1024 * 1024 + 10))
            output = summarize(path)
        self.assertIn("inspected_log_bytes=2097152", output)
        self.assertIn("gradle_failure_unclassified", output)


if __name__ == "__main__":
    unittest.main()
