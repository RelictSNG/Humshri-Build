from __future__ import annotations

import unittest

from tools.ci.infrastructure_draft_runner import DraftRunnerError, _host_pipeline_diagnostic


class HostPipelineDiagnosticTests(unittest.TestCase):
    def test_preserves_only_bounded_host_owned_safe_diagnostic(self):
        class Failure(Exception):
            safe_diagnostic_code = "candidate_test_registry_unknown"

        self.assertEqual(_host_pipeline_diagnostic(Failure("private candidate text")), "host_candidate_test_registry_unknown")

    def test_accepts_diagnostic_code_from_host_adapter(self):
        class Failure(Exception):
            diagnostic_code = "sandbox_candidate_invalid"

        self.assertEqual(_host_pipeline_diagnostic(Failure("raw provider content")), "host_sandbox_candidate_invalid")

    def test_rejects_untrusted_or_oversized_diagnostic_and_falls_back(self):
        class Failure(Exception):
            safe_diagnostic_code = "private response: token=secret"

        self.assertEqual(_host_pipeline_diagnostic(Failure("must never appear")), "host_pipeline_rejected")

    def test_draft_runner_error_does_not_expose_exception_text(self):
        error = DraftRunnerError("safe summary", diagnostic_code="host_sandbox_candidate_invalid")
        self.assertEqual(error.diagnostic_code, "host_sandbox_candidate_invalid")
        self.assertNotIn("secret", str(error))


if __name__ == "__main__":
    unittest.main()
