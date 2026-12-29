#!/usr/bin/env python3
"""Emit a deliberately low-information, allowlisted Gradle failure classification."""
from __future__ import annotations

import re
import sys
from pathlib import Path

MAX_LOG_BYTES = 2 * 1024 * 1024

RULES = (
    ("offline_dependency_missing", (
        r"no cached version", r"offline mode", r"could not resolve all files",
        r"could not find [^\n]+ required by",
    )),
    ("dependency_resolution", (
        r"could not resolve all files", r"could not find [^\\n]+ required by",
        r"failed to resolve",
    )),
    ("android_sdk_configuration", (
        r"sdk location not found", r"failed to find target with hash string",
        r"android sdk not found", r"platforms;android-[0-9]+",
    )),
    ("kotlin_compilation_failure", (
        r"compilation error", r"unresolved reference", r"compilation failed",
        r"e: file:///",
    )),
    ("unit_test_failure", (
        r"there were failing tests", r"tests failed", r"assertionerror",
        r"assertionfailederror", r"test failed",
    )),
    ("java_toolchain_configuration", (
        r"no matching toolchains", r"could not determine java version",
        r"unsupported class file major version",
    )),
    ("gradle_task_failure", (r"execution failed for task", r"build failed")),
)


def classify(text: str) -> str:
    lowered = text.lower()
    for category, patterns in RULES:
        if any(re.search(pattern, lowered) for pattern in patterns):
            return category
    return "gradle_failure_unclassified"


def summarize(path: Path) -> str:
    try:
        size = path.stat().st_size
        if size > MAX_LOG_BYTES:
            with path.open("rb") as stream:
                stream.seek(-MAX_LOG_BYTES, 2)
                raw = stream.read(MAX_LOG_BYTES)
        else:
            raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        category = classify(text)
        bounded_size = min(size, MAX_LOG_BYTES)
        return (
            "Gradle safe diagnostic: category="
            + category
            + "; inspected_log_bytes="
            + str(bounded_size)
            + "; raw_log=withheld"
        )
    except (OSError, ValueError):
        return "Gradle safe diagnostic: category=diagnostic_unavailable; raw_log=withheld"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    print(summarize(Path(sys.argv[1])))
