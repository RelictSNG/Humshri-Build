from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace

from tools.ci.cloudflare_inference_smoke import run_smoke


class FakeClient:
    def __init__(self, *, model_id: str, max_tokens: int, timeout_seconds: int) -> None:
        self.model_id = model_id
        self.max_tokens = max_tokens
        self.timeout_seconds = timeout_seconds

    def generate(self, messages):
        assert len(messages) == 2
        assert messages[0]["content"] == "Respond with exactly READY."
        assert messages[1]["content"] == "READY"
        return SimpleNamespace(
            response="READY",
            tool_calls=(),
            usage={"prompt_tokens": 4, "completion_tokens": 1, "total_tokens": 5},
        )


class FailingClient(FakeClient):
    def generate(self, messages):
        raise RuntimeError("sensitive provider response must not be logged")


class CloudflareInferenceSmokeTests(unittest.TestCase):
    def test_exactly_one_bounded_request_per_model(self):
        calls = []

        def factory(**kwargs):
            calls.append(kwargs)
            return FakeClient(**kwargs)

        output = io.StringIO()
        with redirect_stdout(output):
            status = run_smoke(factory)

        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 2)
        self.assertEqual({call["max_tokens"] for call in calls}, {8})
        self.assertEqual({call["timeout_seconds"] for call in calls}, {30})
        self.assertIn("PLANNER_REVIEWER_INFERENCE=PASS", output.getvalue())
        self.assertIn("DEVELOPER_INFERENCE=PASS", output.getvalue())
        self.assertIn("INFERENCE_RETRIES=0", output.getvalue())
        self.assertIn("MODEL_FALLBACKS=0", output.getvalue())

    def test_failure_logs_only_fixed_diagnostic_code(self):
        output = io.StringIO()
        with redirect_stdout(output):
            status = run_smoke(lambda **kwargs: FailingClient(**kwargs), models=(("safe", "test-model"),))

        self.assertEqual(status, 1)
        self.assertIn("SAFE_INFERENCE=FAILED diagnostic=inference_failure", output.getvalue())
        self.assertNotIn("sensitive provider response", output.getvalue())

    def test_empty_response_is_rejected(self):
        class EmptyClient(FakeClient):
            def generate(self, messages):
                return SimpleNamespace(response="  ", tool_calls=(), usage=None)

        output = io.StringIO()
        with redirect_stdout(output):
            status = run_smoke(lambda **kwargs: EmptyClient(**kwargs), models=(("safe", "test-model"),))

        self.assertEqual(status, 1)
        self.assertIn("diagnostic=empty_response", output.getvalue())


if __name__ == "__main__":
    unittest.main()
