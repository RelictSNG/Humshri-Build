"""Strict public-safe descriptor for a task-specific human approval boundary.

This module is deliberately offline: it neither authenticates approval nor issues
execution grants. The trusted preflight must build the descriptor from a freshly
validated private registry/manifest; a later job must compare it with a fresh
canonical revalidation after the protected Environment gate.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Any

_REPO = "RelictSNG/Humshri-Build"
_SOURCE_REPO = "RelictSNG/Humshri-GPT"
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TASK_ID = re.compile(r"^[A-Z][A-Z0-9-]{2,63}$")
_BASE_REF = "ci/humshri-0045-baseline"
_TOP_KEYS = {
    "schema_version", "workflow_repository", "workflow_run_id",
    "workflow_run_attempt", "workflow_commit_sha", "source_repository",
    "task_id", "issue_number", "issue_updated_at", "priority", "target_build",
    "registry_blob_sha", "manifest_sha256", "source_commit_sha",
    "baseline_ref", "baseline_commit_sha", "source_path_count",
    "source_paths_sha256", "candidate_write_path_count",
    "candidate_write_paths_sha256", "requires_physical_device",
}


class DescriptorError(ValueError):
    """Raised when a descriptor cannot safely identify one approved task."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _safe_paths(value: Any, *, allow_empty: bool = False) -> list[str]:
    if not isinstance(value, list) or len(value) > 64 or (not value and not allow_empty):
        raise DescriptorError("path_scope_invalid")
    if any(
        not isinstance(path, str) or not path or len(path) > 240
        or path.startswith("/") or "\\" in path or ":" in path
        or any(ord(char) < 32 or ord(char) == 127 for char in path)
        or any(part in {"", ".", ".."} for part in path.split("/"))
        or "*" in path or "?" in path
        for path in value
    ) or len(set(value)) != len(value):
        raise DescriptorError("path_scope_invalid")
    return value


def _sha256(value: Any) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def build_approval_descriptor(*, workflow_run_id: str, workflow_run_attempt: int,
                               workflow_commit_sha: str, task_proof: Any) -> dict[str, Any]:
    """Build the minimal descriptor from trusted, freshly verified task proof.

    task_proof exact keys:
      repository, task_id, issue_number, priority, target_build,
      registry_blob_sha, manifest_sha256, source_commit_sha, baseline_ref,
      baseline_commit_sha, source_read_paths, candidate_write_paths,
      requires_physical_device.
    Raw paths and issue text are never emitted; only counts and scope digests are.
    """
    keys = {
        "repository", "task_id", "issue_number", "issue_updated_at", "priority", "target_build",
        "registry_blob_sha", "manifest_sha256", "source_commit_sha",
        "baseline_ref", "baseline_commit_sha", "source_read_paths",
        "candidate_write_paths", "requires_physical_device",
    }
    if not isinstance(task_proof, dict) or set(task_proof) != keys:
        raise DescriptorError("task_proof_schema_invalid")
    if task_proof["repository"] != _SOURCE_REPO:
        raise DescriptorError("source_repository_not_allowlisted")
    if not isinstance(workflow_run_id, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", workflow_run_id):
        raise DescriptorError("workflow_run_id_invalid")
    if type(workflow_run_attempt) is not int or not 1 <= workflow_run_attempt <= 1_000_000:
        raise DescriptorError("workflow_run_attempt_invalid")
    if not isinstance(workflow_commit_sha, str) or not _SHA40.fullmatch(workflow_commit_sha):
        raise DescriptorError("workflow_commit_invalid")
    task_id = task_proof["task_id"]
    issue = task_proof["issue_number"]
    if not isinstance(task_id, str) or not _TASK_ID.fullmatch(task_id):
        raise DescriptorError("task_id_invalid")
    if type(issue) is not int or not 1 <= issue <= 2**31 - 1:
        raise DescriptorError("issue_number_invalid")
    issue_updated_at = task_proof["issue_updated_at"]
    if not isinstance(issue_updated_at, str) or not 1 <= len(issue_updated_at) <= 64:
        raise DescriptorError("issue_updated_at_invalid")
    try:
        parsed_updated_at = datetime.fromisoformat(issue_updated_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DescriptorError("issue_updated_at_invalid") from exc
    if parsed_updated_at.tzinfo is None or parsed_updated_at.utcoffset() is None:
        raise DescriptorError("issue_updated_at_invalid")
    if (not isinstance(task_proof["priority"], str)
            or task_proof["priority"] not in {"P0", "P1", "P2", "P3"}
            or task_proof["target_build"] != "next"):
        raise DescriptorError("task_priority_or_target_invalid")
    for key in ("registry_blob_sha", "source_commit_sha", "baseline_commit_sha"):
        if not isinstance(task_proof[key], str) or not _SHA40.fullmatch(task_proof[key]):
            raise DescriptorError(key + "_invalid")
    if task_proof["baseline_ref"] != _BASE_REF:
        raise DescriptorError("baseline_ref_not_allowlisted")
    if not _sha256(task_proof["manifest_sha256"]):
        raise DescriptorError("manifest_sha256_invalid")
    if type(task_proof["requires_physical_device"]) is not bool:
        raise DescriptorError("physical_device_policy_invalid")
    read_paths = _safe_paths(task_proof["source_read_paths"])
    write_paths = _safe_paths(task_proof["candidate_write_paths"])
    return {
        "schema_version": 1,
        "workflow_repository": _REPO,
        "workflow_run_id": workflow_run_id,
        "workflow_run_attempt": workflow_run_attempt,
        "workflow_commit_sha": workflow_commit_sha,
        "source_repository": _SOURCE_REPO,
        "task_id": task_id,
        "issue_number": issue,
        "issue_updated_at": issue_updated_at,
        "priority": task_proof["priority"],
        "target_build": task_proof["target_build"],
        "registry_blob_sha": task_proof["registry_blob_sha"],
        "manifest_sha256": task_proof["manifest_sha256"],
        "source_commit_sha": task_proof["source_commit_sha"],
        "baseline_ref": _BASE_REF,
        "baseline_commit_sha": task_proof["baseline_commit_sha"],
        "source_path_count": len(read_paths),
        "source_paths_sha256": hashlib.sha256(_canonical(read_paths)).hexdigest(),
        "candidate_write_path_count": len(write_paths),
        "candidate_write_paths_sha256": hashlib.sha256(_canonical(write_paths)).hexdigest(),
        "requires_physical_device": task_proof["requires_physical_device"],
    }


def descriptor_digest(descriptor: Any) -> str:
    """Return canonical digest for an already-built descriptor."""
    _validate_shape(descriptor)
    return hashlib.sha256(_canonical(descriptor)).hexdigest()


def _validate_shape(descriptor: Any) -> None:
    if not isinstance(descriptor, dict) or set(descriptor) != _TOP_KEYS:
        raise DescriptorError("descriptor_schema_invalid")
    if type(descriptor["schema_version"]) is not int or descriptor["schema_version"] != 1:
        raise DescriptorError("descriptor_schema_version_invalid")
    if descriptor["workflow_repository"] != _REPO or descriptor["source_repository"] != _SOURCE_REPO:
        raise DescriptorError("repository_binding_mismatch")
    if not isinstance(descriptor["workflow_run_id"], str) or not re.fullmatch(r"[1-9][0-9]{0,19}", descriptor["workflow_run_id"]):
        raise DescriptorError("workflow_run_id_invalid")
    if type(descriptor["workflow_run_attempt"]) is not int or not 1 <= descriptor["workflow_run_attempt"] <= 1_000_000:
        raise DescriptorError("workflow_run_attempt_invalid")
    for key in ("workflow_commit_sha", "registry_blob_sha", "source_commit_sha", "baseline_commit_sha"):
        if not isinstance(descriptor[key], str) or not _SHA40.fullmatch(descriptor[key]):
            raise DescriptorError(key + "_invalid")
    if not isinstance(descriptor["task_id"], str) or not _TASK_ID.fullmatch(descriptor["task_id"]):
        raise DescriptorError("task_id_invalid")
    if type(descriptor["issue_number"]) is not int or not 1 <= descriptor["issue_number"] <= 2**31 - 1:
        raise DescriptorError("issue_number_invalid")
    issue_updated_at = descriptor["issue_updated_at"]
    if not isinstance(issue_updated_at, str) or not 1 <= len(issue_updated_at) <= 64:
        raise DescriptorError("issue_updated_at_invalid")
    try:
        parsed_updated_at = datetime.fromisoformat(issue_updated_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DescriptorError("issue_updated_at_invalid") from exc
    if parsed_updated_at.tzinfo is None or parsed_updated_at.utcoffset() is None:
        raise DescriptorError("issue_updated_at_invalid")
    if (not isinstance(descriptor["priority"], str)
            or descriptor["priority"] not in {"P0", "P1", "P2", "P3"}
            or descriptor["target_build"] != "next"):
        raise DescriptorError("task_priority_or_target_invalid")
    if descriptor["baseline_ref"] != _BASE_REF or not _sha256(descriptor["manifest_sha256"]):
        raise DescriptorError("manifest_or_baseline_binding_invalid")
    for count_key, digest_key in (
        ("source_path_count", "source_paths_sha256"),
        ("candidate_write_path_count", "candidate_write_paths_sha256"),
    ):
        count = descriptor[count_key]
        if type(count) is not int or not 1 <= count <= 64 or not _sha256(descriptor[digest_key]):
            raise DescriptorError("path_scope_digest_invalid")
    if type(descriptor["requires_physical_device"]) is not bool:
        raise DescriptorError("physical_device_policy_invalid")


def verify_approval_descriptor(descriptor: Any, *, expected_digest: str,
                               workflow_run_id: str, workflow_run_attempt: int,
                               workflow_commit_sha: str,
                               expected_baseline_sha: str,
                               expected_issue_updated_at: str) -> dict[str, Any]:
    """Verify immutable artifact bytes against trusted same-run job outputs.

    This proves descriptor integrity and run binding only. It does NOT prove that
    a human approved, that the Environment has required reviewers, or that the
    task is still current. Those checks must be supplied by GitHub's protected
    Environment and a fresh private canonical revalidation after approval.
    """
    _validate_shape(descriptor)
    if not _sha256(expected_digest) or descriptor_digest(descriptor) != expected_digest:
        raise DescriptorError("descriptor_digest_mismatch")
    expected = {
        "workflow_run_id": workflow_run_id,
        "workflow_run_attempt": workflow_run_attempt,
        "workflow_commit_sha": workflow_commit_sha,
        "baseline_commit_sha": expected_baseline_sha,
        "issue_updated_at": expected_issue_updated_at,
    }
    for key, value in expected.items():
        if descriptor[key] != value:
            raise DescriptorError("descriptor_" + key + "_mismatch")
    return {"descriptor_valid": True, "execution_authorized": False,
            "human_approval_proven": False, "task_revalidation_required": True}
