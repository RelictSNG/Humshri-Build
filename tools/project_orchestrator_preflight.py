"""Read-only, private-data-safe adapter from canonical Project queue to scheduler."""
from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any, Mapping

try:
    from tools.engineering_orchestrator import build_schedule
    from tools.project_dispatcher_preflight import DispatcherPreflightError, validate_registry_snapshot
except ModuleNotFoundError as exc:
    if exc.name != "tools":
        raise
    from engineering_orchestrator import build_schedule
    from project_dispatcher_preflight import DispatcherPreflightError, validate_registry_snapshot

_REPOSITORY = "RelictSNG/Humshri-GPT"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _integer(report: Mapping[str, Any], key: str) -> int:
    value = report.get(key)
    if type(value) is not int or value < 0:
        raise DispatcherPreflightError("orchestrator_preflight_count_invalid")
    return value


def build_orchestrator_report(
    registry_snapshot: dict[str, Any],
    project_report: dict[str, Any],
    *,
    max_parallel: int = 3,
) -> dict[str, Any]:
    """Plan safe waves; never emit task IDs, issue numbers or source paths."""
    registry = validate_registry_snapshot(registry_snapshot)
    if (
        not isinstance(project_report, dict)
        or project_report.get("result") != "read_only_preflight_complete"
        or project_report.get("project_private") is not True
        or project_report.get("lifecycle_schema") != "valid"
        or project_report.get("execution_authorized") is not False
    ):
        raise DispatcherPreflightError("orchestrator_project_report_invalid")
    tasks = registry["eligible_tasks"]
    task_count = len(tasks)
    registry_count = _integer(project_report, "registry_eligible_task_count")
    candidate_count = _integer(project_report, "ready_registry_candidate_count")
    manifest_count = _integer(project_report, "ready_manifest_validated_count")
    blocked_registry = _integer(project_report, "ready_registry_blocked_count")
    blocked_manifest = _integer(project_report, "ready_manifest_blocked_count")
    duplicate_count = _integer(project_report, "duplicate_project_pointer_count")
    malformed_count = _integer(project_report, "malformed_draft_count")
    missing_lifecycle = _integer(project_report, "missing_lifecycle_count")
    invalid_lifecycle = _integer(project_report, "invalid_lifecycle_count")
    unavailable_issues = _integer(project_report, "source_issue_unavailable_count")
    lifecycle_conflicts = _integer(project_report, "lifecycle_conflict_count")
    if registry_count != task_count or candidate_count > task_count or manifest_count > task_count:
        raise DispatcherPreflightError("orchestrator_project_registry_count_mismatch")

    project_gate_open = (
        task_count > 0
        and candidate_count == task_count
        and manifest_count == task_count
        and blocked_registry == 0
        and blocked_manifest == 0
        and duplicate_count == 0
        and malformed_count == 0
        and missing_lifecycle == 0
        and invalid_lifecycle == 0
        and unavailable_issues == 0
        and lifecycle_conflicts == 0
    )
    scheduler_tasks = []
    for task in tasks:
        hashes = task["write_path_hashes"]
        if (
            not isinstance(hashes, list)
            or not hashes
            or any(not isinstance(value, str) or not _SHA256.fullmatch(value) for value in hashes)
            or len(set(hashes)) != len(hashes)
        ):
            raise DispatcherPreflightError("orchestrator_write_scope_invalid")
        # eligible_tasks() has already verified that every dependency is accepted.
        # Opaque synthetic paths preserve exact equality conflicts without exposing paths.
        scheduler_tasks.append({
            "task_id": task["task_id"],
            "repository": _REPOSITORY,
            "status": "ready",
            "priority": task["priority"],
            "depends_on": [],
            "write_paths": [".humshri-write-scope/" + value for value in hashes],
            "worker": task["worker_lane"],
            "required_gates": ["project_ready"],
        })
    schedule = build_schedule(
        scheduler_tasks,
        gates={"project_ready": project_gate_open},
        max_parallel=max_parallel,
    )
    reasons = Counter(item["reason"] for item in schedule["blocked"])
    return {
        "result": "read_only_schedule_complete",
        "eligible_task_count": task_count,
        "physical_device_acceptance_required_count": sum(
            1 for task in tasks if task["requires_physical_device"] is True
        ),
        "project_gate_open": project_gate_open,
        "wave_sizes": [len(wave) for wave in schedule["waves"]],
        "scheduled_count": schedule["scheduled_count"],
        "blocked_count": schedule["blocked_count"],
        "blocked_reason_counts": dict(sorted(reasons.items())),
        "execution_authorized": False,
    }


def main() -> int:
    import os
    from pathlib import Path

    registry_path = os.environ.get("HUMSHRI_REGISTRY_SNAPSHOT_PATH", "")
    report_path = os.environ.get("HUMSHRI_PROJECT_PREFLIGHT_REPORT_PATH", "")
    if not registry_path or not report_path:
        raise SystemExit("PROJECT_ORCHESTRATOR_INPUT_PATH_MISSING")
    try:
        registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
        project = json.loads(Path(report_path).read_text(encoding="utf-8"))
        report = build_orchestrator_report(registry, project)
    except (OSError, UnicodeError, ValueError, DispatcherPreflightError, json.JSONDecodeError):
        print(json.dumps({
            "result": "blocked",
            "reason": "orchestrator_input_invalid",
            "execution_authorized": False,
        }, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
