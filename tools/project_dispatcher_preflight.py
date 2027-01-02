"""Read-only preflight for the personal Humshri Development Project.

This tool never mutates Project items, task registries, leases, or repository state.
It emits only aggregate counters and sanitized reason codes.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Callable

try:
    from tools.projects_v2 import (
        GitHubProjectsError,
        ProjectsV2Client,
        parse_source_issue_pointer,
    )
    from tools.project_schema_fingerprint import build_project_schema_fingerprint
except ModuleNotFoundError as exc:
    if exc.name != "tools":
        raise
    from projects_v2 import (
        GitHubProjectsError,
        ProjectsV2Client,
        parse_source_issue_pointer,
    )
    from project_schema_fingerprint import build_project_schema_fingerprint

PROJECT_OWNER = "RelictSNG"
PROJECT_NUMBER = 1
PROJECT_TITLE = "Humshri Development"
SOURCE_REPOSITORY = "RelictSNG/Humshri-GPT"
LIFECYCLE_FIELD = "Lifecycle"
LIFECYCLE_OPTIONS = {
    "Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"
}
EXPECTED_BASELINE_REF = "ci/humshri-0045-baseline"
EXPECTED_PRIVATE_SOURCE_SHA = "5196c0f1d949763a37a4a17affbff5eae2c8e47e"
EXPECTED_REGISTRY_PATH = "PROJECT_MEMORY/PATCH_BACKLOG.md"
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TASK_ID = re.compile(r"^[A-Z][A-Z0-9-]{2,63}$")


class DispatcherPreflightError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def read_canonical_issue_state(token: str, issue_number: int) -> dict[str, Any] | str:
    """Read only identity/state from the private Issue; never log or return its body."""
    if not isinstance(token, str) or not token.strip():
        raise DispatcherPreflightError("source_read_token_missing")
    if type(issue_number) is not int or not 1 <= issue_number <= 999999999:
        raise DispatcherPreflightError("issue_number_invalid")
    url = f"https://api.github.com/repos/{SOURCE_REPOSITORY}/issues/{issue_number}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + token.strip(),
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Humshri-Project-Dispatcher-ReadOnly",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read(128_001)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 404):
            return "unavailable"
        raise DispatcherPreflightError("issue_api_http_error") from None
    except (urllib.error.URLError, TimeoutError):
        raise DispatcherPreflightError("issue_api_transport_error") from None
    if len(raw) > 128_000:
        raise DispatcherPreflightError("issue_api_response_too_large")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise DispatcherPreflightError("issue_api_invalid_json") from None
    if (
        not isinstance(payload, dict)
        or payload.get("number") != issue_number
        or payload.get("pull_request") is not None
        or payload.get("state") not in {"open", "closed"}
    ):
        return {"state": "unavailable"}
    title = payload.get("title")
    updated_at = payload.get("updated_at")
    node_id = payload.get("node_id")
    if (not isinstance(title, str) or not 1 <= len(title) <= 256
            or not isinstance(updated_at, str) or not 1 <= len(updated_at) <= 64
            or not isinstance(node_id, str) or not re.fullmatch(r"[A-Za-z0-9_+/=-]{1,256}", node_id)):
        return {"state": "unavailable"}
    freshness_payload = {
        "issue_state": payload["state"],
        "issue_title": title,
        "issue_updated_at": updated_at,
    }
    freshness = hashlib.sha256(
        json.dumps(freshness_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "state": payload["state"],
        "issue_title_sha256": hashlib.sha256(title.encode("utf-8")).hexdigest(),
        "issue_updated_at_sha256": hashlib.sha256(updated_at.encode("utf-8")).hexdigest(),
        "canonical_issue_node_id_sha256": hashlib.sha256(node_id.encode("utf-8")).hexdigest(),
        "issue_freshness_sha256": freshness,
    }



def validate_registry_snapshot(snapshot: Any) -> dict[str, Any]:
    """Validate the sanitized snapshot emitted by the pinned private-source helper."""
    expected = {
        "schema_version", "source_commit_sha", "baseline_ref", "baseline_commit_sha", "registry_path",
        "registry_blob_sha", "eligible_task_count", "eligible_tasks",
    }
    if not isinstance(snapshot, dict) or set(snapshot) != expected:
        raise DispatcherPreflightError("registry_snapshot_schema_invalid")
    if type(snapshot["schema_version"]) is not int or snapshot["schema_version"] != 1:
        raise DispatcherPreflightError("registry_snapshot_version_invalid")
    if snapshot["source_commit_sha"] != EXPECTED_PRIVATE_SOURCE_SHA:
        raise DispatcherPreflightError("registry_source_commit_sha_mismatch")
    if snapshot["baseline_ref"] != EXPECTED_BASELINE_REF:
        raise DispatcherPreflightError("registry_baseline_ref_mismatch")
    if snapshot["registry_path"] != EXPECTED_REGISTRY_PATH:
        raise DispatcherPreflightError("registry_path_mismatch")
    if not isinstance(snapshot["baseline_commit_sha"], str) or not _SHA40.fullmatch(snapshot["baseline_commit_sha"]):
        raise DispatcherPreflightError("registry_baseline_sha_invalid")
    if not isinstance(snapshot["registry_blob_sha"], str) or not _SHA40.fullmatch(snapshot["registry_blob_sha"]):
        raise DispatcherPreflightError("registry_blob_sha_invalid")
    tasks = snapshot["eligible_tasks"]
    if not isinstance(tasks, list) or len(tasks) > 100 or type(snapshot["eligible_task_count"]) is not int:
        raise DispatcherPreflightError("registry_eligible_tasks_invalid")
    if snapshot["eligible_task_count"] != len(tasks):
        raise DispatcherPreflightError("registry_eligible_task_count_mismatch")
    seen_ids: set[str] = set()
    seen_issues: set[int] = set()
    normalized = []
    for task in tasks:
        expected_task_keys = {
            "task_id", "issue_number", "priority", "target_build", "manifest_sha256",
            "manifest_source_file_count", "manifest_candidate_write_path_count",
            "requires_physical_device", "issue_title_sha256", "issue_updated_at_sha256",
            "dependency_count", "dependencies_satisfied",
            "write_path_hashes", "worker_lane",
        }
        if not isinstance(task, dict) or set(task) != expected_task_keys:
            raise DispatcherPreflightError("registry_task_shape_invalid")
        task_id = task["task_id"]
        issue_number = task["issue_number"]
        if not isinstance(task_id, str) or not _TASK_ID.fullmatch(task_id) or task_id in seen_ids:
            raise DispatcherPreflightError("registry_task_id_invalid")
        if type(issue_number) is not int or not 1 <= issue_number <= 999999999 or issue_number in seen_issues:
            raise DispatcherPreflightError("registry_issue_number_invalid")
        if (
            not isinstance(task["priority"], str)
            or task["priority"] not in {"P0", "P1", "P2", "P3"}
            or task["target_build"] != "next"
            or not isinstance(task["manifest_sha256"], str)
            or not _SHA256.fullmatch(task["manifest_sha256"])
            or type(task["manifest_source_file_count"]) is not int
            or not 1 <= task["manifest_source_file_count"] <= 8
            or type(task["manifest_candidate_write_path_count"]) is not int
            or not 1 <= task["manifest_candidate_write_path_count"] <= 12
            or type(task["requires_physical_device"]) is not bool
            or not isinstance(task["issue_title_sha256"], str)
            or not _SHA256.fullmatch(task["issue_title_sha256"])
            or not isinstance(task["issue_updated_at_sha256"], str)
            or not _SHA256.fullmatch(task["issue_updated_at_sha256"])
            or type(task["dependency_count"]) is not int
            or not 0 <= task["dependency_count"] <= 100
            or task["dependencies_satisfied"] is not True
            or not isinstance(task["write_path_hashes"], list)
            or not 1 <= len(task["write_path_hashes"]) <= 12
            or any(not isinstance(value, str) or not _SHA256.fullmatch(value)
                   for value in task["write_path_hashes"])
            or len(set(task["write_path_hashes"])) != len(task["write_path_hashes"])
            or not isinstance(task["worker_lane"], str)
            or not re.fullmatch(r"lane-[0-9a-f]{12}", task["worker_lane"])
        ):
            raise DispatcherPreflightError("registry_task_eligibility_invalid")
        seen_ids.add(task_id)
        seen_issues.add(issue_number)
        normalized.append({
            "task_id": task_id,
            "issue_number": issue_number,
            "priority": task["priority"],
            "target_build": task["target_build"],
            "manifest_sha256": task["manifest_sha256"],
            "manifest_source_file_count": task["manifest_source_file_count"],
            "manifest_candidate_write_path_count": task["manifest_candidate_write_path_count"],
            "requires_physical_device": task["requires_physical_device"],
            "issue_title_sha256": task["issue_title_sha256"],
            "issue_updated_at_sha256": task["issue_updated_at_sha256"],
            "dependency_count": task["dependency_count"],
            "dependencies_satisfied": True,
            "write_path_hashes": list(task["write_path_hashes"]),
            "worker_lane": task["worker_lane"],
        })
    return {
        "schema_version": 1,
        "source_commit_sha": EXPECTED_PRIVATE_SOURCE_SHA,
        "baseline_ref": EXPECTED_BASELINE_REF,
        "baseline_commit_sha": snapshot["baseline_commit_sha"],
        "registry_path": EXPECTED_REGISTRY_PATH,
        "registry_blob_sha": snapshot["registry_blob_sha"],
        "eligible_task_count": len(normalized),
        "eligible_tasks": normalized,
    }


def load_registry_snapshot(path: str) -> dict[str, Any]:
    if not isinstance(path, str) or not path:
        raise DispatcherPreflightError("registry_snapshot_path_missing")
    try:
        with open(path, "rb") as stream:
            raw = stream.read(131073)
    except OSError:
        raise DispatcherPreflightError("registry_snapshot_unavailable") from None
    if len(raw) > 131072:
        raise DispatcherPreflightError("registry_snapshot_too_large")
    def strict_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    try:
        snapshot = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeError, ValueError):
        raise DispatcherPreflightError("registry_snapshot_invalid_json") from None
    return validate_registry_snapshot(snapshot)


def build_preflight_report(
    project: dict[str, Any],
    items: list[dict[str, Any]],
    issue_state_reader: Callable[[int], str],
    registry_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read-only reconciliation of every canonical card against its source Issue."""
    if not isinstance(project, dict) or project.get("title") != PROJECT_TITLE:
        raise DispatcherPreflightError("project_identity_mismatch")
    if project.get("closed") is not False:
        raise DispatcherPreflightError("project_closed_or_unknown")
    if project.get("public") is not False:
        raise DispatcherPreflightError("project_public_or_visibility_unknown")

    fields = ((project.get("fields") or {}).get("nodes") or [])
    lifecycle = next((field for field in fields
        if isinstance(field, dict) and field.get("name") == LIFECYCLE_FIELD
        and field.get("__typename") == "ProjectV2SingleSelectField"), None)
    if lifecycle is None:
        raise DispatcherPreflightError("lifecycle_field_missing_or_invalid")
    options = lifecycle.get("options")
    names = {option.get("name") for option in options
        if isinstance(option, dict) and isinstance(option.get("name"), str)} if isinstance(options, list) else set()
    if not LIFECYCLE_OPTIONS.issubset(names):
        raise DispatcherPreflightError("lifecycle_options_incomplete")

    registry = validate_registry_snapshot(registry_snapshot) if registry_snapshot is not None else None
    eligible_by_issue = {task["issue_number"]: task for task in (registry["eligible_tasks"] if registry else [])}
    ready_registry_blocked_issue_fingerprints: set[str] = set()
    ready_manifest_blocked_issue_fingerprints: set[str] = set()
    counts = {
        "project_item_count": len(items), "draft_card_count": 0,
        "malformed_draft_count": 0, "ready_card_count": 0,
        "ready_open_issue_count": 0, "ready_closed_issue_count": 0,
        "ready_unavailable_issue_count": 0, "non_ready_card_count": 0,
        "missing_lifecycle_count": 0, "invalid_lifecycle_count": 0,
        "ready_registry_candidate_count": 0, "ready_registry_blocked_count": 0,
        "duplicate_ready_pointer_count": 0, "ready_manifest_validated_count": 0,
        "ready_manifest_blocked_count": 0,
        "ready_issue_identity_validated_count": 0,
        "ready_issue_identity_blocked_count": 0,
        "canonical_pointer_card_count": 0, "duplicate_project_pointer_count": 0,
        "source_issue_open_count": 0, "source_issue_closed_count": 0,
        "source_issue_unavailable_count": 0, "closed_issue_not_done_count": 0,
        "open_issue_marked_done_count": 0, "lifecycle_conflict_count": 0,
        "backlog_card_count": 0, "in_progress_card_count": 0,
        "review_card_count": 0, "testing_card_count": 0,
        "done_card_count": 0, "release_card_count": 0,
    }
    rows: list[tuple[int, str, str | None, str]] = []
    for item in items:
        content = item.get("content") if isinstance(item, dict) else None
        if not isinstance(content, dict) or content.get("__typename") != "DraftIssue":
            continue
        counts["draft_card_count"] += 1
        pointer = parse_source_issue_pointer(content.get("body"))
        if pointer is None:
            counts["malformed_draft_count"] += 1
            continue
        match = re.fullmatch(r"RelictSNG/Humshri-GPT#([1-9][0-9]{0,8})", pointer)
        if not match:
            counts["malformed_draft_count"] += 1
            continue
        issue_number = int(match.group(1))
        counts["canonical_pointer_card_count"] += 1

        field_values = ((item.get("fieldValues") or {}).get("nodes") or [])
        lifecycle_value = next((value for value in field_values
            if isinstance(value, dict)
            and (value.get("field") or {}).get("name") == LIFECYCLE_FIELD), None)
        status = lifecycle_value.get("name") if isinstance(lifecycle_value, dict) else None
        if status is None:
            counts["missing_lifecycle_count"] += 1
        elif status not in LIFECYCLE_OPTIONS:
            counts["invalid_lifecycle_count"] += 1
        elif status == "Ready":
            counts["ready_card_count"] += 1
        else:
            counts["non_ready_card_count"] += 1
            lifecycle_counter = {
                "Backlog": "backlog_card_count",
                "In Progress": "in_progress_card_count",
                "Review": "review_card_count",
                "Testing": "testing_card_count",
                "Done": "done_card_count",
                "Release": "release_card_count",
            }.get(status)
            if lifecycle_counter is not None:
                counts[lifecycle_counter] += 1
        item_id = item.get("id")
        if not isinstance(item_id, str) or not re.fullmatch(r"[A-Za-z0-9_+/=-]{1,256}", item_id):
            item_id = ""
        rows.append((issue_number, pointer, status, item_id))

    pointer_counts: dict[int, int] = {}
    for issue_number, _pointer, _status, _item_id in rows:
        pointer_counts[issue_number] = pointer_counts.get(issue_number, 0) + 1
    counts["duplicate_project_pointer_count"] = sum(
        1 for issue_number, _pointer, _status, _item_id in rows if pointer_counts[issue_number] > 1
    )
    counts["duplicate_ready_pointer_count"] = sum(
        1 for issue_number, _pointer, status, _item_id in rows
        if status == "Ready" and pointer_counts[issue_number] > 1
    )
    if registry is not None:
        counts["ready_registry_blocked_count"] += counts["duplicate_ready_pointer_count"]
        counts["ready_manifest_blocked_count"] += counts["duplicate_ready_pointer_count"]
        duplicate_ready_issues = {
            issue_number for issue_number, _pointer, status, _item_id in rows
            if status == "Ready" and pointer_counts[issue_number] > 1
        }
        duplicate_fingerprints = {
            hashlib.sha256(str(issue_number).encode("ascii")).hexdigest()[:12]
            for issue_number in duplicate_ready_issues
        }
        ready_registry_blocked_issue_fingerprints.update(duplicate_fingerprints)
        ready_manifest_blocked_issue_fingerprints.update(duplicate_fingerprints)

    # Read each canonical Issue once. Duplicate cards are reported but never
    # treated as candidates; unavailable source state is a hard reconciliation warning.
    state_by_issue: dict[int, dict[str, Any]] = {}
    for issue_number, _pointer, _status, _item_id in rows:
        if issue_number not in state_by_issue and pointer_counts[issue_number] == 1:
            observed = issue_state_reader(issue_number)
            if isinstance(observed, str):
                observed = {"state": observed}
            if not isinstance(observed, dict) or observed.get("state") not in {"open", "closed"}:
                observed = {"state": "unavailable"}
            state_by_issue[issue_number] = observed

    ledger_observations: list[dict[str, Any]] = []
    for issue_number, _pointer, status, item_id in rows:
        if pointer_counts[issue_number] > 1:
            continue
        issue_observation = state_by_issue[issue_number]
        state = issue_observation["state"]
        if state == "open":
            counts["source_issue_open_count"] += 1
        elif state == "closed":
            counts["source_issue_closed_count"] += 1
        else:
            counts["source_issue_unavailable_count"] += 1

        if status == "Ready":
            if state == "open":
                counts["ready_open_issue_count"] += 1
            elif state == "closed":
                counts["ready_closed_issue_count"] += 1
            else:
                counts["ready_unavailable_issue_count"] += 1

        if status in {"Done", "Release"} and state == "open":
            counts["open_issue_marked_done_count"] += 1
        elif status not in {"Done", "Release"} and state == "closed":
            counts["closed_issue_not_done_count"] += 1

        if status is not None and status in LIFECYCLE_OPTIONS and (
            (state == "open" and status in {"Done", "Release"})
            or (state == "closed" and status not in {"Done", "Release"})
        ):
            counts["lifecycle_conflict_count"] += 1

        if (
            item_id
            and status in LIFECYCLE_OPTIONS
            and isinstance(issue_observation.get("canonical_issue_node_id_sha256"), str)
            and _SHA256.fullmatch(issue_observation["canonical_issue_node_id_sha256"])
            and isinstance(issue_observation.get("issue_freshness_sha256"), str)
            and _SHA256.fullmatch(issue_observation["issue_freshness_sha256"])
        ):
            ledger_observations.append({
                "issue_number": issue_number,
                "canonical_issue_node_id_sha256": issue_observation["canonical_issue_node_id_sha256"],
                "project_item_id_sha256": hashlib.sha256(item_id.encode("utf-8")).hexdigest(),
                "issue_freshness_sha256": issue_observation["issue_freshness_sha256"],
                "lifecycle": status,
            })

        if status == "Ready":
            if registry is not None and issue_number in eligible_by_issue and state == "open":
                counts["ready_registry_candidate_count"] += 1
                proof = eligible_by_issue[issue_number]
                identity_matches = (
                    issue_observation.get("issue_title_sha256") == proof["issue_title_sha256"]
                    and issue_observation.get("issue_updated_at_sha256") == proof["issue_updated_at_sha256"]
                )
                if identity_matches:
                    counts["ready_issue_identity_validated_count"] += 1
                else:
                    counts["ready_issue_identity_blocked_count"] += 1
                    counts["ready_manifest_blocked_count"] += 1
                    counts["ready_registry_blocked_count"] += 1
                    fingerprint = hashlib.sha256(str(issue_number).encode("ascii")).hexdigest()[:12]
                    ready_registry_blocked_issue_fingerprints.add(fingerprint)
                    ready_manifest_blocked_issue_fingerprints.add(fingerprint)
                if (identity_matches
                    and _SHA256.fullmatch(proof["manifest_sha256"])
                    and proof["dependencies_satisfied"] is True
                    and proof["manifest_source_file_count"] > 0
                    and proof["manifest_candidate_write_path_count"] > 0):
                    counts["ready_manifest_validated_count"] += 1
                elif identity_matches:
                    counts["ready_manifest_blocked_count"] += 1
                    counts["ready_registry_blocked_count"] += 1
                    fingerprint = hashlib.sha256(str(issue_number).encode("ascii")).hexdigest()[:12]
                    ready_registry_blocked_issue_fingerprints.add(fingerprint)
                    ready_manifest_blocked_issue_fingerprints.add(fingerprint)
            elif registry is not None:
                counts["ready_registry_blocked_count"] += 1
                counts["ready_manifest_blocked_count"] += 1
                fingerprint = hashlib.sha256(str(issue_number).encode("ascii")).hexdigest()[:12]
                ready_registry_blocked_issue_fingerprints.add(fingerprint)
                ready_manifest_blocked_issue_fingerprints.add(fingerprint)

    return {
        "result": "read_only_preflight_complete",
        "project_schema_fingerprint": build_project_schema_fingerprint(project),
        "ledger_observations": ledger_observations,
        "lifecycle_reconciliation": "complete",
        "project_private": True, "lifecycle_schema": "valid", **counts,
        "ready_registry_blocked_issue_fingerprints": sorted(ready_registry_blocked_issue_fingerprints),
        "ready_manifest_blocked_issue_fingerprints": sorted(ready_manifest_blocked_issue_fingerprints),
        "registry_manifest_gate": "registry_and_task_manifests_validated" if registry is not None else "not_evaluated",
        "task_manifest_gate": "validated" if registry is not None else "not_evaluated",
        "registry_eligible_task_count": len(registry["eligible_tasks"]) if registry is not None else None,
        "lifecycle_mutations": 0, "execution_authorized": False,
    }


def run_preflight(projects_token: str, source_read_token: str, registry_snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    client = ProjectsV2Client(projects_token)
    project = client.get_project("user", PROJECT_OWNER, PROJECT_NUMBER)
    if project.get("title") != PROJECT_TITLE:
        raise DispatcherPreflightError("project_identity_mismatch")
    if project.get("public") is not False:
        raise DispatcherPreflightError("project_public_or_visibility_unknown")
    items = client.list_project_items(project["id"])
    return build_preflight_report(
        project,
        items,
        lambda number: read_canonical_issue_state(source_read_token, number),
        registry_snapshot,
    )


def main() -> int:
    projects_token = os.environ.get("HUMSHRI_PROJECTS_TOKEN", "")
    source_token = os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", "")
    snapshot_path = os.environ.get("HUMSHRI_REGISTRY_SNAPSHOT_PATH", "")
    try:
        snapshot = load_registry_snapshot(snapshot_path)
        report = run_preflight(projects_token, source_token, snapshot)
    except (DispatcherPreflightError, GitHubProjectsError) as exc:
        print(json.dumps({"result": "blocked", "reason": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
