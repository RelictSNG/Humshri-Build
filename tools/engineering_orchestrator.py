"""Deterministic, side-effect-free scheduler for parallel engineering tasks."""
from __future__ import annotations

import posixpath
import re
from typing import Any, Mapping, Sequence

_TASK_ID = re.compile(r"^[A-Z][A-Z0-9-]{2,63}$")
_WORKER = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
_PRIORITIES = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
_STATES = {"ready", "in_progress", "blocked", "done"}
_REPOSITORIES = {"RelictSNG/Humshri-GPT", "RelictSNG/Humshri-Build"}
_FIELDS = {"task_id", "repository", "status", "priority", "depends_on", "write_paths", "worker", "required_gates"}


class OrchestratorError(ValueError):
    """Invalid or ambiguous scheduling input."""


def _path(value: Any) -> str:
    if not isinstance(value, str) or not value or len(value) > 240:
        raise OrchestratorError("write_path_invalid")
    if "\\" in value or value.startswith("/") or value.startswith("~"):
        raise OrchestratorError("write_path_invalid")
    normalized = posixpath.normpath(value)
    if normalized in {".", ".."} or normalized.startswith("../"):
        raise OrchestratorError("write_path_outside_repository")
    if any(part in {"", ".", ".."} for part in value.split("/")):
        raise OrchestratorError("write_path_not_canonical")
    return normalized


def _validate(tasks: Sequence[Mapping[str, Any]], gates: Mapping[str, bool]) -> dict[str, dict[str, Any]]:
    if not isinstance(tasks, (list, tuple)) or len(tasks) > 500:
        raise OrchestratorError("task_collection_invalid")
    if not isinstance(gates, Mapping) or len(gates) > 100:
        raise OrchestratorError("gate_collection_invalid")
    for key, value in gates.items():
        if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{1,63}", key) or type(value) is not bool:
            raise OrchestratorError("gate_entry_invalid")

    by_id: dict[str, dict[str, Any]] = {}
    for raw in tasks:
        if not isinstance(raw, Mapping) or set(raw) != _FIELDS:
            raise OrchestratorError("task_schema_invalid")
        task = dict(raw)
        task_id = task["task_id"]
        if not isinstance(task_id, str) or not _TASK_ID.fullmatch(task_id) or task_id in by_id:
            raise OrchestratorError("task_id_invalid_or_duplicate")
        if task["repository"] not in _REPOSITORIES:
            raise OrchestratorError("repository_not_allowlisted")
        if not isinstance(task["status"], str) or task["status"] not in _STATES:
            raise OrchestratorError("task_status_invalid")
        if not isinstance(task["priority"], str) or task["priority"] not in _PRIORITIES:
            raise OrchestratorError("task_priority_invalid")
        if not isinstance(task["worker"], str) or not _WORKER.fullmatch(task["worker"]):
            raise OrchestratorError("worker_invalid")
        for field in ("depends_on", "write_paths", "required_gates"):
            if not isinstance(task[field], list) or len(task[field]) > 100:
                raise OrchestratorError("task_list_invalid")
        if any(not isinstance(dep, str) or not _TASK_ID.fullmatch(dep) or dep == task_id
               for dep in task["depends_on"]) or len(set(task["depends_on"])) != len(task["depends_on"]):
            raise OrchestratorError("task_dependency_invalid")
        paths = [_path(path) for path in task["write_paths"]]
        if len(set(paths)) != len(paths):
            raise OrchestratorError("task_write_paths_duplicate")
        if any(not isinstance(gate, str) or gate not in gates for gate in task["required_gates"]):
            raise OrchestratorError("task_gate_unknown")
        task["write_paths"] = paths
        by_id[task_id] = task

    for task in by_id.values():
        if any(dep not in by_id for dep in task["depends_on"]):
            raise OrchestratorError("task_dependency_unknown")

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(task_id: str) -> None:
        if task_id in visiting:
            raise OrchestratorError("task_dependency_cycle")
        if task_id in visited:
            return
        visiting.add(task_id)
        for dep in by_id[task_id]["depends_on"]:
            visit(dep)
        visiting.remove(task_id)
        visited.add(task_id)

    for task_id in by_id:
        visit(task_id)
    return by_id


def build_schedule(tasks: Sequence[Mapping[str, Any]], *, gates: Mapping[str, bool],
                   max_parallel: int = 3) -> dict[str, Any]:
    """Return deterministic sequential waves of non-conflicting ready tasks."""
    if type(max_parallel) is not int or not 1 <= max_parallel <= 16:
        raise OrchestratorError("max_parallel_invalid")
    by_id = _validate(tasks, gates)
    completed = {task_id for task_id, task in by_id.items() if task["status"] == "done"}
    pending = {task_id for task_id, task in by_id.items() if task["status"] == "ready"}
    blocked: dict[str, str] = {}

    for task_id, task in by_id.items():
        if task["status"] == "in_progress":
            blocked[task_id] = "task_in_progress"
        elif task["status"] == "blocked":
            blocked[task_id] = "task_marked_blocked"
        elif task["status"] == "ready" and any(not gates[gate] for gate in task["required_gates"]):
            blocked[task_id] = "required_gate_closed"

    waves: list[list[str]] = []
    while True:
        candidates = [task_id for task_id in pending if task_id not in blocked
                      and set(by_id[task_id]["depends_on"]).issubset(completed)]
        candidates.sort(key=lambda item: (_PRIORITIES[by_id[item]["priority"]], item))
        if not candidates:
            break

        wave: list[str] = []
        occupied_paths: set[tuple[str, str]] = set()
        occupied_workers: set[str] = set()
        for task_id in candidates:
            task = by_id[task_id]
            paths = {(task["repository"], path) for path in task["write_paths"]}
            if len(wave) >= max_parallel or paths & occupied_paths or task["worker"] in occupied_workers:
                continue
            wave.append(task_id)
            occupied_paths.update(paths)
            occupied_workers.add(task["worker"])

        if not wave:
            break
        waves.append(wave)
        completed.update(wave)
        pending.difference_update(wave)

    for task_id in pending:
        task = by_id[task_id]
        if task_id in blocked:
            continue
        if any(dep in blocked for dep in task["depends_on"]):
            blocked[task_id] = "dependency_blocked"
        elif not set(task["depends_on"]).issubset(completed):
            blocked[task_id] = "dependency_not_schedulable"
        else:
            blocked[task_id] = "resource_conflict_or_capacity"

    return {
        "schema_version": 1,
        "waves": waves,
        "blocked": [{"task_id": key, "reason": blocked[key]} for key in sorted(blocked)],
        "scheduled_count": sum(len(wave) for wave in waves),
        "blocked_count": len(blocked),
        "execution_authorized": False,
    }
