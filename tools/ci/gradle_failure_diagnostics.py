#!/usr/bin/env python3
"""Emit safe public classifications and bounded private Kotlin diagnostics."""
from __future__ import annotations

import re
import sys
from pathlib import Path

MAX_LOG_BYTES = 2 * 1024 * 1024
MAX_PRIVATE_DIAGNOSTICS = 20
MAX_DIAGNOSTIC_CHARS = 500

RULES = (
    ("offline_dependency_missing", (
        r"no cached version", r"offline mode", r"no cached resource",
    )),
    ("dependency_resolution", (
        r"could not resolve all files", r"could not find .+ required by",
        r"failed to resolve",
    )),
    ("android_sdk_configuration", (
        r"sdk location not found", r"failed to find target with hash string",
        r"android sdk not found", r"platforms;android-[0-9]+",
    )),
    ("kotlin_unresolved_reference", (r"unresolved reference",)),
    ("kotlin_type_mismatch", (r"type mismatch:", r"argument type mismatch")),
    ("kotlin_overload_resolution", (
        r"overload resolution ambiguity", r"none of the following functions",
    )),
    ("kotlin_missing_override", (r"overrides nothing",)),
    ("kotlin_missing_argument", (r"no value passed for parameter",)),
    ("kotlin_type_inference", (
        r"not enough information to infer type variable",
        r"cannot infer a type for this parameter",
        r"cannot infer type",
    )),
    ("kotlin_compilation_failure", (
        r"compilation error", r"compilation failed", r"e: file:///",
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


def _read_log(path: Path) -> tuple[int, str]:
    size = path.stat().st_size
    with path.open("rb") as stream:
        if size > MAX_LOG_BYTES:
            stream.seek(-MAX_LOG_BYTES, 2)
        raw = stream.read(MAX_LOG_BYTES)
    return size, raw.decode("utf-8", errors="replace")


def classify(text: str) -> str:
    lowered = text.lower()
    for category, patterns in RULES:
        if any(re.search(pattern, lowered) for pattern in patterns):
            return category
    return "gradle_failure_unclassified"


def summarize(path: Path) -> str:
    try:
        size, text = _read_log(path)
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


def private_compiler_diagnostics(path: Path) -> list[str]:
    """Extract only Kotlin error lines for a private issue; never source excerpts."""
    try:
        _, text = _read_log(path)
    except (OSError, ValueError):
        return []
    found: list[str] = []
    for raw_line in text.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", raw_line).strip()
        if not line.startswith("e: file:///"):
            continue
        if not re.search(r":\s*(?:\([0-9]+,\s*[0-9]+\):\s*)?(?:error:\s*)?", line, re.I):
            continue
        # Compiler output may contain absolute runner paths. Retain only the
        # project-relative source path and the diagnostic message.
        line = re.sub(r"^e: file:///work/project/", "e: ", line)
        line = line.replace("file:///work/project/", "")
        line = line.replace("/work/project/", "")
        line = re.sub(r"[\x00-\x1f\x7f]", " ", line)
        line = re.sub(r"\s+", " ", line)
        if len(line) > MAX_DIAGNOSTIC_CHARS:
            line = line[:MAX_DIAGNOSTIC_CHARS] + "…"
        if line not in found:
            found.append(line)
        if len(found) >= MAX_PRIVATE_DIAGNOSTICS:
            break
    return found


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    print(summarize(Path(sys.argv[1])))
