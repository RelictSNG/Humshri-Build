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
    """Extract bounded Kotlin error messages for a private issue; never source excerpts."""
    try:
        _, text = _read_log(path)
    except (OSError, ValueError):
        return []
    found: list[str] = []
    for raw_line in text.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", raw_line).strip()
        match = re.match(
            r"^e: file:///([^:]+):\s*(?:(?:\([0-9]+,\s*[0-9]+\)|[0-9]+:[0-9]+):\s*)?(.*)$",
            line,
            re.I,
        )
        if not match:
            continue
        absolute_path, message = match.groups()
        # Some Gradle output embeds escaped newline markers and source excerpts
        # on the same physical log line. Keep only the compiler diagnostic.
        # Keep the primary diagnostic, then allow only compiler-rendered candidate
        # signatures from continuation lines. Never include source excerpts.
        logical_parts = raw_line.split(r"\n")
        continuation = logical_parts[1:]
        if not continuation:
            physical_lines = text.splitlines()
            line_index = physical_lines.index(raw_line) if raw_line in physical_lines else -1
            if line_index >= 0:
                continuation = physical_lines[line_index + 1:line_index + 8]
        message = message.split(r"\n", maxsplit=1)[0].strip()
        if not message or not re.search(
            r"unresolved reference|type mismatch|overload resolution|overrides nothing|"
            r"no value passed|cannot infer|not enough information|error:",
            message,
            re.I,
        ):
            continue
        # Preserve a repository-relative path for both hosted runner and
        # isolated /work/project layouts; never expose runner/workspace roots.
        relative = absolute_path.rsplit("/Humshri-GPT/", 1)[-1]
        if relative == absolute_path:
            relative = absolute_path.rsplit("/project/", 1)[-1]
        if relative == absolute_path:
            relative = absolute_path.rsplit("/", 1)[-1]
        safe = "Kotlin error: " + relative + ": " + message
        safe = re.sub(r"[\x00-\x1f\x7f]", " ", safe)
        safe = re.sub(r"\s+", " ", safe)
        if len(safe) > MAX_DIAGNOSTIC_CHARS:
            safe = safe[:MAX_DIAGNOSTIC_CHARS] + "…"
        if safe not in found:
            found.append(safe)
        if re.search(r"overload resolution ambiguity|none of the following functions", message, re.I):
            signatures = 0
            for candidate_line in continuation[:8]:
                candidate = re.sub(r"\x1b\[[0-9;]*m", "", candidate_line).strip()
                # Kotlin CLI versions differ: some append "defined in <owner>",
                # while others emit only the rendered declaration. The strict
                # declaration grammar below is the allowlist in both formats.
                signature = candidate.split(" defined in ", 1)[0].strip()
                if not re.match(
                    r"^(?:(?:public|private|internal|protected)\s+)?"
                    r"(?:(?:final|open|override|inline|suspend|operator|infix|external|tailrec)\s+)*"
                    r"fun\s+.{1,240}\([^)]*\)(?:\s*:\s*.+)?$",
                    signature,
                ):
                    continue
                safe_signature = re.sub(r"[\x00-\x1f\x7f]", " ", signature)
                safe_signature = re.sub(r"\s+", " ", safe_signature)
                item = "Kotlin overload candidate: " + safe_signature[:300]
                if item not in found:
                    found.append(item)
                signatures += 1
                if signatures >= 4:
                    break
        if len(found) >= MAX_PRIVATE_DIAGNOSTICS:
            break
    return found


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    print(summarize(Path(sys.argv[1])))
