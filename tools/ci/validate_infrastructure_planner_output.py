"""Strict public-side validator for the private infrastructure Planner v2 result."""
from __future__ import annotations

import argparse
import base64
import json
import re
from pathlib import Path
from typing import Any, Mapping

PLAN_FIELDS = {
    "schema_version", "domain", "issue_number", "source_sha", "decision",
    "scope_paths", "source_paths", "task_fingerprint", "acceptance_criteria",
    "external_gate_ids", "summary", "block_reason_code",
}
ALLOWED_PREFIXES = (
    "tools/agent_runtime/", "tools/agent_protocol/",
    "tests/agent_runtime/", "tests/agent_protocol/",
)
SHA40 = re.compile(r"[0-9a-f]{40}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
REQUEST_ID = re.compile(r"infra-planner-[a-z0-9-]{8,64}\Z")
GATE_ID = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")


class PlannerOutputError(ValueError):
    def __init__(self, diagnostic_code: str):
        super().__init__(diagnostic_code)
        self.diagnostic_code = diagnostic_code


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PlannerOutputError("planner_json_duplicate_key")
        result[key] = value
    return result


def _reject_constant(_value: str):
    raise PlannerOutputError("planner_json_nonfinite_value")


def _safe_request(request_path: Path) -> dict[str, Any]:
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
    except (OSError, UnicodeError, json.JSONDecodeError, PlannerOutputError):
        raise PlannerOutputError("planner_request_invalid") from None
    if (not isinstance(request, dict)
            or request.get("enabled") is not True
            or request.get("zero_cost_confirmed") is not True
            or not isinstance(request.get("request_id"), str)
            or not REQUEST_ID.fullmatch(request["request_id"])
            or not isinstance(request.get("source_sha"), str)
            or not SHA40.fullmatch(request["source_sha"])):
        raise PlannerOutputError("planner_request_invalid")
    return request


def _path_list(value: Any) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= 20:
        raise PlannerOutputError("planner_path_list_invalid")
    for path in value:
        if (not isinstance(path, str) or not path or len(path) > 240
                or path.startswith("/") or "\\" in path
                or any(part in {"", ".", ".."} for part in path.split("/"))
                or not path.startswith(ALLOWED_PREFIXES)):
            raise PlannerOutputError("planner_path_outside_allowlist")
    if len(set(value)) != len(value):
        raise PlannerOutputError("planner_path_duplicate")
    return value


def validate_plan(plan: Any, request: Mapping[str, Any], envelope: Mapping[str, str]) -> dict[str, Any]:
    if not isinstance(plan, dict):
        raise PlannerOutputError("planner_output_not_object")
    if set(plan) != PLAN_FIELDS:
        raise PlannerOutputError("planner_output_fields_invalid")
    if type(plan["schema_version"]) is not int or plan["schema_version"] != 2:
        raise PlannerOutputError("planner_schema_version_invalid")
    if plan["domain"] != "infrastructure":
        raise PlannerOutputError("planner_domain_invalid")
    if type(plan["issue_number"]) is not int or plan["issue_number"] < 1:
        raise PlannerOutputError("planner_issue_number_invalid")
    if (not isinstance(plan["source_sha"], str) or not SHA40.fullmatch(plan["source_sha"])
            or plan["source_sha"] != request["source_sha"]
            or envelope["source_sha"] != plan["source_sha"]):
        raise PlannerOutputError("planner_source_pin_mismatch")
    if (not isinstance(plan["decision"], str)
            or plan["decision"] not in {"READY", "BLOCKED"}
            or envelope["decision"] != plan["decision"]):
        raise PlannerOutputError("planner_decision_invalid")
    if envelope["issue_number"] != str(plan["issue_number"]):
        raise PlannerOutputError("planner_issue_identity_mismatch")
    if not isinstance(plan["task_fingerprint"], str) or not SHA256.fullmatch(plan["task_fingerprint"]):
        raise PlannerOutputError("planner_task_fingerprint_invalid")
    if not isinstance(plan["summary"], str) or not 1 <= len(plan["summary"]) <= 1200:
        raise PlannerOutputError("planner_summary_invalid")
    if not isinstance(plan["block_reason_code"], str) or not re.fullmatch(r"[a-z0-9_]{1,64}", plan["block_reason_code"]):
        raise PlannerOutputError("planner_block_reason_invalid")
    if plan["decision"] == "READY" and plan["block_reason_code"] != "none":
        raise PlannerOutputError("planner_ready_block_reason_mismatch")
    if plan["decision"] == "BLOCKED" and plan["block_reason_code"] == "none":
        raise PlannerOutputError("planner_blocked_reason_missing")

    scope_paths = _path_list(plan["scope_paths"])
    source_paths = _path_list(plan["source_paths"])
    criteria = plan["acceptance_criteria"]
    if (not isinstance(criteria, list) or not 1 <= len(criteria) <= 20
            or any(not isinstance(item, str) or not 1 <= len(item) <= 1200 for item in criteria)):
        raise PlannerOutputError("planner_acceptance_criteria_invalid")
    gates = plan["external_gate_ids"]
    if (not isinstance(gates, list) or len(gates) > 20
            or any(not isinstance(item, str) or not GATE_ID.fullmatch(item) for item in gates)
            or len(set(gates)) != len(gates)):
        raise PlannerOutputError("planner_external_gates_invalid")

    return {
        "schema_version": 2,
        "domain": "infrastructure",
        "request_id": request["request_id"],
        "issue_number": plan["issue_number"],
        "source_sha": plan["source_sha"],
        "decision": plan["decision"],
        "scope_paths": scope_paths,
        "source_paths": source_paths,
        "task_fingerprint": plan["task_fingerprint"],
        "acceptance_criteria": criteria,
        "external_gate_ids": gates,
        "summary": " ".join(plan["summary"].split()),
        "block_reason_code": plan["block_reason_code"],
        "status": "ready" if plan["decision"] == "READY" else "blocked",
    }


def _read_envelope(plan_out: Path) -> tuple[dict[str, Any], dict[str, str]]:
    try:
        lines = plan_out.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        raise PlannerOutputError("planner_output_missing") from None
    values: dict[str, list[str]] = {}
    for key in ("decision", "issue_number", "source_sha", "plan_json_b64"):
        prefix = key + "="
        values[key] = [line[len(prefix):] for line in lines if line.startswith(prefix)]
        if len(values[key]) != 1 or len(values[key][0]) > 24 * 1024:
            raise PlannerOutputError("planner_output_envelope_invalid")
    envelope = {key: items[0] for key, items in values.items()}
    try:
        raw = base64.b64decode(envelope["plan_json_b64"], validate=True)
        if len(raw) > 16 * 1024:
            raise PlannerOutputError("planner_output_oversized")
        plan = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=_reject_constant,
        )
    except PlannerOutputError:
        raise
    except (ValueError, UnicodeError, json.JSONDecodeError):
        raise PlannerOutputError("planner_output_json_invalid") from None
    return plan, envelope


def _markdown_escape(value: str) -> str:
    for old, new in (
        ("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"),
        ("*", "&#42;"), ("_", "&#95;"), ("[", "&#91;"),
        ("]", "&#93;"), ("(", "&#40;"), (")", "&#41;"),
    ):
        value = value.replace(old, new)
    return value


def _skipped_result(request_path: Path) -> dict[str, Any]:
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
    except (OSError, UnicodeError, json.JSONDecodeError, PlannerOutputError):
        return {"status": "skipped", "diagnostic_code": "planner_request_invalid"}
    request_id = request.get("request_id", "") if isinstance(request, dict) else ""
    source_sha = request.get("source_sha", "") if isinstance(request, dict) else ""
    if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
        request_id = ""
    if not isinstance(source_sha, str) or not SHA40.fullmatch(source_sha):
        source_sha = ""
    return {"status": "skipped", "request_id": request_id, "source_sha": source_sha,
            "diagnostic_code": "planner_request_disabled"}


def validate_and_write(
    plan_out: Path,
    request_path: Path,
    result_path: Path,
    summary_path: Path,
    *,
    run_planner: bool,
    prior_job_status: str,
) -> int:
    result_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    if not run_planner:
        result = _skipped_result(request_path)
        result_path.write_text(json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")
        summary_path.write_text(
            "## Humshri isolated infrastructure Planner\n\n"
            "- One-shot request disabled; no inference was run.\n",
            encoding="utf-8",
        )
        return 0
    try:
        request = _safe_request(request_path)
        plan, envelope = _read_envelope(plan_out)
        result = validate_plan(plan, request, envelope)
        summary = (
            "## Humshri isolated infrastructure Planner\n\n"
            f"- Result: **{result['decision']}**.\n"
            f"- Request: {result['request_id']}.\n"
            f"- Task: #{result['issue_number']}.\n"
            f"- Source: {result['source_sha']}.\n"
            f"- Summary: {_markdown_escape(result['summary'])}\n"
            f"- Authorized write scope: {', '.join(result['scope_paths'])}.\n"
            f"- Verified source files: {', '.join(result['source_paths'])}.\n"
            f"- External gates: {', '.join(result['external_gate_ids']) or 'none'}.\n"
            "- No lease, issue write, branch, PR, Developer, Reviewer, Attestor, Publisher, Android build, or application queue fallback.\n"
        )
        result_path.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        summary_path.write_text(summary, encoding="utf-8")
        print("PLANNER_OUTPUT=VALID")
        print("PLANNER_DECISION=" + result["decision"])
        return 0
    except PlannerOutputError as exc:
        request_sha = ""
        request_id = ""
        try:
            request = _safe_request(request_path)
            request_sha = request["source_sha"]
            request_id = request["request_id"]
        except PlannerOutputError:
            pass
        result = {
            "status": "blocked",
            "request_id": request_id,
            "source_sha": request_sha,
            "diagnostic_code": exc.diagnostic_code,
        }
        result_path.write_text(json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")
        summary_path.write_text(
            "## Humshri isolated infrastructure Planner\n\n"
            "- Result: **BLOCKED**.\n"
            "- Diagnostic: " + exc.diagnostic_code + ".\n"
            "- No downstream stage or write was invoked.\n",
            encoding="utf-8",
        )
        print("PLANNER_OUTPUT=BLOCKED")
        print("DIAGNOSTIC=" + exc.diagnostic_code)
        return 0 if prior_job_status != "success" and exc.diagnostic_code == "planner_output_missing" else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan-out", required=True, type=Path)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    parser.add_argument("--run-planner", choices=("true", "false"), required=True)
    parser.add_argument("--prior-job-status", default="success")
    args = parser.parse_args()
    return validate_and_write(
        args.plan_out, args.request, args.result, args.summary,
        run_planner=args.run_planner == "true",
        prior_job_status=args.prior_job_status,
    )


if __name__ == "__main__":
    raise SystemExit(main())
