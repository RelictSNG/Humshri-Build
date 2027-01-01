"""One-shot, no-fallback Cloudflare Workers AI connectivity smoke test.

The request is fixed and contains no application, repository, or user data.
Only response hashes and bounded token-usage counters are printed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Iterable

class SmokeValidationError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.safe_diagnostic_code = code


REQUEST_PATH = Path("tools/ci/cloudflare-inference-smoke-request.json")
_REQUEST_ID = re.compile(r"^cf-inference-smoke-[a-z0-9-]{8,48}$")
_MODEL_ROWS = (
    ("planner_reviewer", "@cf/ibm-granite/granite-4.0-h-micro"),
    ("developer", "@cf/zai-org/glm-4.7-flash"),
)
_MESSAGES = (
    {"role": "system", "content": "Respond with exactly READY."},
    {"role": "user", "content": "READY"},
)


def _usage_counts(usage: Any) -> str:
    if not isinstance(usage, dict):
        return "unavailable"
    values = []
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = usage.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            values.append(f"{key}={value}")
    return ",".join(values) if values else "unavailable"


def run_smoke(
    client_factory: Callable[..., Any],
    models: Iterable[tuple[str, str]] = _MODEL_ROWS,
    emit: Callable[[str], None] = print,
) -> int:
    """Issue exactly one bounded request per allowlisted model, with no retry."""
    failed = False
    for label, model_id in models:
        try:
            client = client_factory(model_id=model_id, max_tokens=8, timeout_seconds=30)
            result = client.generate(_MESSAGES)
            response = getattr(result, "response", None)
            calls = getattr(result, "tool_calls", None)
            if not isinstance(response, str) or not response.strip():
                raise SmokeValidationError("empty_response")
            if calls not in ((), [], None):
                raise SmokeValidationError("unexpected_tool_calls")
            digest = hashlib.sha256(response.encode("utf-8")).hexdigest()
            emit(
                f"{label.upper()}_INFERENCE=PASS "
                f"response_chars={len(response)} response_sha256={digest} "
                f"usage={_usage_counts(getattr(result, 'usage', None))}"
            )
        except Exception as exc:  # noqa: BLE001 - only fixed safe codes are emitted
            code = getattr(exc, "safe_diagnostic_code", "inference_failure")
            if not isinstance(code, str) or not re.fullmatch(r"[a-z0-9_]{1,48}", code):
                code = "inference_failure"
            emit(f"{label.upper()}_INFERENCE=FAILED diagnostic={code}")
            failed = True
    emit("INFERENCE_RETRIES=0; MODEL_FALLBACKS=0; MAX_OUTPUT_TOKENS=8")
    return 1 if failed else 0


def main() -> int:
    try:
        request = json.loads(REQUEST_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        print("INFERENCE_SMOKE_REQUEST=INVALID")
        return 1
    if not isinstance(request, dict) or set(request) != {"enabled", "request_id"}:
        print("INFERENCE_SMOKE_REQUEST=INVALID")
        return 1
    if request["enabled"] is not True:
        print("INFERENCE_SMOKE=DISABLED; INFERENCE_REQUESTS=0")
        return 0
    if not isinstance(request["request_id"], str) or not _REQUEST_ID.fullmatch(request["request_id"]):
        print("INFERENCE_SMOKE_REQUEST=INVALID")
        return 1
    if os.environ.get("HUMSHRI_ZERO_COST_CONFIRMED") != "true":
        print("INFERENCE_SMOKE_ZERO_COST_GATE=CLOSED")
        return 1

    try:
        from tools.agent_runtime.cloudflare_workers_ai import (
            CloudflareWorkersAI,
            DEVELOPER_MODEL_ID,
            MODEL_ID,
        )
    except Exception:
        print("INFERENCE_SMOKE_RUNTIME_IMPORT=FAILED")
        return 1

    models = (
        ("planner_reviewer", MODEL_ID),
        ("developer", DEVELOPER_MODEL_ID),
    )
    if models != _MODEL_ROWS:
        print("INFERENCE_SMOKE_MODEL_ALLOWLIST=MISMATCH")
        return 1
    return run_smoke(CloudflareWorkersAI.from_env, models)


if __name__ == "__main__":
    raise SystemExit(main())
