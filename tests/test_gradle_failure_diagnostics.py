import tempfile
import unittest
from pathlib import Path

from tools.ci.gradle_failure_diagnostics import (
    classify,
    private_compiler_diagnostics,
    summarize,
)


class GradleFailureDiagnosticsTests(unittest.TestCase):
    def test_allowlisted_categories(self):
        cases = {
            "Could not resolve all files for configuration ':app:debugRuntimeClasspath'": "dependency_resolution",
            "No cached version of org.example:missing:1.0 available for offline mode": "offline_dependency_missing",
            "SDK location not found. Define a valid SDK location": "android_sdk_configuration",
            "e: file:///private/project/Secret.kt: unresolved reference: SECRET_VALUE": "kotlin_unresolved_reference",
            "e: file:///private/project/Secret.kt: type mismatch: inferred type is X": "kotlin_type_mismatch",
            "overload resolution ambiguity": "kotlin_overload_resolution",
            "none of the following functions can be called": "kotlin_overload_resolution",
            "overrides nothing": "kotlin_missing_override",
            "no value passed for parameter 'secret'": "kotlin_missing_argument",
            "not enough information to infer type variable": "kotlin_type_inference",
            "Compilation failed": "kotlin_compilation_failure",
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
            path.write_text("e: file:///private/" + secret + ": unresolved reference", encoding="utf-8")
            output = summarize(path)
        self.assertIn("category=kotlin_unresolved_reference", output)
        self.assertIn("raw_log=withheld", output)
        self.assertNotIn(secret, output)
        self.assertNotIn("do-not-print", output)

    def test_private_diagnostics_include_error_but_not_source_excerpt(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            path.write_text(
                "e: file:///work/project/app/src/main/java/Foo.kt: (12, 4): error: unresolved reference: missingSymbol\n"
                "    val secretValue = privateSourceSnippet\n"
                "    ^\n",
                encoding="utf-8",
            )
            output = private_compiler_diagnostics(path)
        self.assertEqual(len(output), 1)
        self.assertIn("app/src/main/java/Foo.kt", output[0])
        self.assertIn("unresolved reference: missingSymbol", output[0])
        self.assertNotIn("privateSourceSnippet", "\n".join(output))
        self.assertNotIn("/work/project/", output[0])

    def test_private_diagnostics_parse_hosted_runner_file_uri(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            path.write_text(
                "e: file:///home/runner/work/Humshri-GPT/Humshri-GPT/app/src/main/java/Foo.kt: (12, 4): Unresolved reference 'missingSymbol'.\\n"
                "    val secretValue = privateSourceSnippet\\n"
                "    ^\\n",
                encoding="utf-8",
            )
            output = private_compiler_diagnostics(path)
        self.assertEqual(len(output), 1)
        self.assertIn("app/src/main/java/Foo.kt", output[0])
        self.assertIn("Unresolved reference 'missingSymbol'", output[0])
        self.assertNotIn("/home/runner/", output[0])
        self.assertNotIn("privateSourceSnippet", output[0])

    def test_private_diagnostics_include_only_overload_signatures(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            path.write_text(
                "e: file:///work/project/app/src/main/java/Foo.kt: (517, 17): Overload resolution ambiguity between candidates:\\n"
                "public final fun recover(tab: BrowserTab, session: GeckoSession): Unit defined in com.example.Controller\\n"
                "public final fun recover(tab: BrowserTab, session: GeckoSession, reason: String): Unit defined in com.example.Controller\\n"
                "    recover(tab, session) // private source excerpt\\n"
                "    ^\\n",
                encoding="utf-8",
            )
            output = private_compiler_diagnostics(path)
        self.assertEqual(len(output), 3)
        self.assertIn("Overload resolution ambiguity", output[0])
        self.assertIn("fun recover(tab: BrowserTab, session: GeckoSession): Unit", output[1])
        self.assertIn("fun recover(tab: BrowserTab, session: GeckoSession, reason: String): Unit", output[2])
        self.assertNotIn("private source excerpt", "\\n".join(output))
        self.assertNotIn("com.example.Controller", "\\n".join(output))

    def test_private_diagnostics_include_overload_signatures_without_owner_context(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            path.write_text(
                "e: file:///work/project/app/src/main/java/Foo.kt: (517, 17): Overload resolution ambiguity between candidates:\\n"
                "public final fun recoverCrashedSession(tab: BrowserTab, session: GeckoSession): Unit\\n"
                "public final fun recoverCrashedSession(tab: BrowserTab, session: GeckoSession, reason: String): Unit\\n"
                "    recoverCrashedSession(tab, session) // private source excerpt\\n"
                "    ^\\n",
                encoding="utf-8",
            )
            output = private_compiler_diagnostics(path)
        self.assertEqual(len(output), 3)
        self.assertIn("Overload resolution ambiguity", output[0])
        self.assertIn("fun recoverCrashedSession(tab: BrowserTab, session: GeckoSession): Unit", output[1])
        self.assertIn("fun recoverCrashedSession(tab: BrowserTab, session: GeckoSession, reason: String): Unit", output[2])
        self.assertNotIn("private source excerpt", "\\n".join(output))

    def test_private_diagnostics_are_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            path.write_text(
                "".join(
                    f"e: file:///work/project/src/F{i}.kt: ({i}, 1): error: unresolved reference: symbol{i}\n"
                    for i in range(30)
                ),
                encoding="utf-8",
            )
            output = private_compiler_diagnostics(path)
        self.assertEqual(len(output), 20)
        self.assertTrue(all(len(line) <= 500 for line in output))

    def test_large_logs_are_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gradle.log"
            path.write_bytes(b"x" * (2 * 1024 * 1024 + 10))
            output = summarize(path)
        self.assertIn("inspected_log_bytes=2097152", output)
        self.assertIn("gradle_failure_unclassified", output)


if __name__ == "__main__":
    unittest.main()
