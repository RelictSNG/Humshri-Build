#!/usr/bin/env python3
"""Aggregate Gradle JUnit XML reports and fail closed on missing/failed tests."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import xml.etree.ElementTree as ET


def suites_from(root: ET.Element) -> list[ET.Element]:
    if root.tag == "testsuite":
        return [root]
    suites = root.findall(".//testsuite")
    if suites:
        return suites
    if root.tag == "testsuites":
        return [root]
    return []


def integer_attribute(element: ET.Element, name: str) -> int:
    try:
        return int(element.attrib.get(name, "0"))
    except ValueError as error:
        raise ValueError(f"Invalid {name!r} count in JUnit XML: {element.attrib}") from error


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("reports_dir", type=pathlib.Path)
    parser.add_argument("--min-tests", type=int, default=1)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()

    files = sorted(args.reports_dir.rglob("*.xml"))
    if not files:
        print(f"JUNIT_SUMMARY=FAIL no XML reports in {args.reports_dir}", file=sys.stderr)
        return 1

    totals = {
        "report_count": len(files),
        "suite_count": 0,
        "tests": 0,
        "failures": 0,
        "errors": 0,
        "skipped": 0,
    }
    for path in files:
        try:
            root = ET.parse(path).getroot()
            suites = suites_from(root)
            if not suites:
                raise ValueError(f"No testsuite element in {path}")
            for suite in suites:
                totals["suite_count"] += 1
                totals["tests"] += integer_attribute(suite, "tests")
                totals["failures"] += integer_attribute(suite, "failures")
                totals["errors"] += integer_attribute(suite, "errors")
                totals["skipped"] += integer_attribute(suite, "skipped")
        except (ET.ParseError, OSError, ValueError) as error:
            print(f"JUNIT_SUMMARY=FAIL {path}: {error}", file=sys.stderr)
            return 1

    totals["passed"] = (
        totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(totals, indent=2) + "\n",
            encoding="utf-8",
        )

    print(
        "JUNIT_SUMMARY "
        + " ".join(f"{key}={value}" for key, value in totals.items())
    )
    if totals["tests"] < args.min_tests:
        print(
            f"JUNIT_SUMMARY=FAIL expected at least {args.min_tests} tests, got {totals['tests']}",
            file=sys.stderr,
        )
        return 1
    if totals["failures"] or totals["errors"]:
        print("JUNIT_SUMMARY=FAIL test failures or errors detected", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
