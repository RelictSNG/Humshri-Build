"""Fail-closed, side-effect-free execution authorization contract.

This module evaluates an explicit grant against a validated task proof. It does
not acquire leases, mutate Projects, invoke agents, or enable production gates.
"""
from __future__ import annotations

import re
from typing import Any

_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TASK_ID = re.compile(r"^[A-Z][A-Z0-9-]{2,63}$")
_STAGES = {"developer", "reviewer", "attestor", "publisher"}
_EXPECTED_REPOSITORY = "RelictSNG/Humshri-GPT"
_TASK_KEYS = {
    "schema_version", "repository", "task_id", "issue_number",
    "manifest_sha256", "source_commit_sha", "baseline_commit_sha",
    "source_read_paths", "candidate_write_paths", "read_dependencies_satisfied",
    "issue_open", "stale", "superseded", "physical_device_policy_known",
    "requires_physical_device",
}
_GRANT_KEYS = {
    "schema_version", "authorization_id", "task_id", "issue_number",
    "manifest_sha256", "source_commit_sha", "baseline_commit_sha",
    "stage", "issued_at", "expires_at", "consumed",
    "execute", "global_execute_enabled", "zero_cost_confirmed",
    "one_shot_enabled", "stage_enabled", "human_approved",
    "lease_available", "allowed_read_paths", "allowed_write_paths",
}


def _safe_paths(value: Any) -> bool:
    if not isinstance(value, list) or not value or len(value) > 64:
        return False
    if any(
        not isinstance(path, str) or not path or len(path) > 240
        or path.startswith("/") or chr(92) in path or ":" in path
        or any(ord(char) < 32 or ord(char) == 127 for char in path)
        or any(part in {"", ".", ".."} for part in path.split("/"))
        or "*" in path or "?" in path
        for path in value
    ):
        return False
    return len(set(value)) == len(value)


def evaluate_execution_authorization(
    task: Any, grant: Any, *, now: int
) -> dict[str, Any]:
    """Return sanitized decision only; never treats Project Lifecycle as authority."""
    if not isinstance(task, dict) or set(task) != _TASK_KEYS:
        return {"authorized": False, "reason": "task_proof_schema_invalid"}
    if not isinstance(grant, dict) or set(grant) != _GRANT_KEYS:
        return {"authorized": False, "reason": "authorization_grant_schema_invalid"}
    if type(now) is not int or now < 0:
        return {"authorized": False, "reason": "evaluation_time_invalid"}

    if (type(task["schema_version"]) is not int or task["schema_version"] != 1
            or type(grant["schema_version"]) is not int or grant["schema_version"] != 1):
        return {"authorized": False, "reason": "schema_version_unsupported"}
    if task["repository"] != _EXPECTED_REPOSITORY:
        return {"authorized": False, "reason": "repository_not_allowlisted"}
    if not isinstance(task["task_id"], str) or not _TASK_ID.fullmatch(task["task_id"]):
        return {"authorized": False, "reason": "task_identity_invalid"}
    if type(task["issue_number"]) is not int or not 1 <= task["issue_number"] <= 999999999:
        return {"authorized": False, "reason": "issue_identity_invalid"}
    if not isinstance(task["manifest_sha256"], str) or not _SHA256.fullmatch(task["manifest_sha256"]):
        return {"authorized": False, "reason": "manifest_digest_invalid"}
    if not isinstance(task["source_commit_sha"], str) or not _SHA40.fullmatch(task["source_commit_sha"]):
        return {"authorized": False, "reason": "source_pin_invalid"}
    if not isinstance(task["baseline_commit_sha"], str) or not _SHA40.fullmatch(task["baseline_commit_sha"]):
        return {"authorized": False, "reason": "baseline_pin_invalid"}
    if not _safe_paths(task["source_read_paths"]) or not _safe_paths(task["candidate_write_paths"]):
        return {"authorized": False, "reason": "task_path_scope_invalid"}
    for key in ("read_dependencies_satisfied", "issue_open", "stale", "superseded",
                "physical_device_policy_known", "requires_physical_device"):
        if type(task[key]) is not bool:
            return {"authorized": False, "reason": "task_proof_boolean_invalid"}
    if task["read_dependencies_satisfied"] is not True:
        return {"authorized": False, "reason": "dependencies_unsatisfied"}
    if task["issue_open"] is not True:
        return {"authorized": False, "reason": "source_issue_not_open"}
    if task["stale"] or task["superseded"]:
        return {"authorized": False, "reason": "task_stale_or_superseded"}
    if task["physical_device_policy_known"] is not True:
        return {"authorized": False, "reason": "physical_device_policy_unknown"}

    identity_pairs = (
        ("task_id", task["task_id"]),
        ("issue_number", task["issue_number"]),
        ("manifest_sha256", task["manifest_sha256"]),
        ("source_commit_sha", task["source_commit_sha"]),
        ("baseline_commit_sha", task["baseline_commit_sha"]),
    )
    for key, expected in identity_pairs:
        if grant[key] != expected:
            return {"authorized": False, "reason": "grant_task_binding_mismatch"}

    if not isinstance(grant["authorization_id"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{12,96}", grant["authorization_id"]):
        return {"authorized": False, "reason": "authorization_id_invalid"}
    if not isinstance(grant["stage"], str) or grant["stage"] not in _STAGES:
        return {"authorized": False, "reason": "stage_not_allowlisted"}
    if (not isinstance(grant["task_id"], str)
            or type(grant["issue_number"]) is not int
            or not isinstance(grant["manifest_sha256"], str)
            or not isinstance(grant["source_commit_sha"], str)
            or not isinstance(grant["baseline_commit_sha"], str)):
        return {"authorized": False, "reason": "grant_identity_invalid"}
    for key in ("issued_at", "expires_at"):
        if type(grant[key]) is not int or grant[key] < 0:
            return {"authorized": False, "reason": "grant_time_invalid"}
    if grant["issued_at"] > now or grant["expires_at"] <= now or grant["expires_at"] <= grant["issued_at"]:
        return {"authorized": False, "reason": "grant_expired_or_not_yet_valid"}
    for key in ("consumed", "execute", "global_execute_enabled", "zero_cost_confirmed",
                "one_shot_enabled", "stage_enabled", "human_approved", "lease_available"):
        if type(grant[key]) is not bool:
            return {"authorized": False, "reason": "grant_gate_boolean_invalid"}
    if grant["consumed"] is not False:
        return {"authorized": False, "reason": "grant_already_consumed"}
    required_gates = ("execute", "global_execute_enabled", "zero_cost_confirmed",
                      "one_shot_enabled", "stage_enabled", "human_approved", "lease_available")
    if any(grant[key] is not True for key in required_gates):
        return {"authorized": False, "reason": "execution_gate_closed"}

    if not _safe_paths(grant["allowed_read_paths"]) or not _safe_paths(grant["allowed_write_paths"]):
        return {"authorized": False, "reason": "grant_path_scope_invalid"}
    if not set(task["source_read_paths"]).issubset(set(grant["allowed_read_paths"])):
        return {"authorized": False, "reason": "read_scope_exceeds_grant"}
    if not set(task["candidate_write_paths"]).issubset(set(grant["allowed_write_paths"])):
        return {"authorized": False, "reason": "write_scope_exceeds_grant"}

    # Physical-device testing remains an acceptance gate, not a bypassable grant.
    return {
        "grant_valid": True,
        "reason": "explicit_grant_valid",
        "stage": grant["stage"],
        "physical_device_test_required": task["requires_physical_device"],
        "lease_acquisition_permitted": True,
        "execution_authorized": False,
        "grant_consumption_required_after_lease": True,
    }
