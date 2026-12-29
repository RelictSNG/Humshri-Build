"""Fail-closed validation for the public agent execution request."""
from __future__ import annotations

import re
from typing import Any

BASELINE_SHA = "224721f1c79d238b7aa2384d899ebb05e5304ca2"
REQUIRED_KEYS = {
    "source_ref", "source_sha", "application_baseline_ref",
    "application_baseline_sha", "execute",
}


def validate_request(request: Any) -> bool:
    if not isinstance(request, dict) or set(request) != REQUIRED_KEYS:
        raise ValueError("pinned agent request schema is invalid")
    if type(request.get("execute")) is not bool:
        raise ValueError("agent execution flag must be an explicit boolean")
    if request.get("source_ref") != "main":
        raise ValueError("private source ref is outside the reviewed maintenance branch")
    if request.get("application_baseline_ref") != "ci/humshri-0045-baseline":
        raise ValueError("application baseline ref is not the fixed approved baseline")
    if request.get("application_baseline_sha") != BASELINE_SHA:
        raise ValueError("application baseline SHA is not the approved baseline")
    for key in ("source_sha", "application_baseline_sha"):
        value = request.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
            raise ValueError("pinned agent request contains invalid " + key)
    return request["execute"]
