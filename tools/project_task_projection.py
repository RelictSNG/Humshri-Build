"""Canonical registry-to-Project draft projection; trusted Build host only.

Creates pointer-only DraftIssue cards for validated registry tasks and initializes
only missing Lifecycle values to Backlog. It never overwrites existing Project
state, source Issues, agent state, or execution gates.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable

try:
    from tools.projects_v2 import GitHubProjectsError, ProjectsV2Client, parse_source_issue_pointer
    from tools.project_dispatcher_preflight import DispatcherPreflightError, validate_registry_snapshot
except ModuleNotFoundError as exc:
    if exc.name != "tools":
        raise
    from projects_v2 import GitHubProjectsError, ProjectsV2Client, parse_source_issue_pointer
    from project_dispatcher_preflight import DispatcherPreflightError, validate_registry_snapshot

PROJECT_OWNER = "RelictSNG"
PROJECT_NUMBER = 1
PROJECT_TITLE = "Humshri Development"
SOURCE_REPOSITORY = "RelictSNG/Humshri-GPT"
LIFECYCLE_OPTIONS = {"Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"}


class ProjectionError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def read_canonical_issue(token: str, issue_number: int) -> dict[str, str]:
    """Return only canonical identity and state; never expose Issue body/title."""
    if not isinstance(token, str) or not token.strip():
        raise ProjectionError("source_read_token_missing")
    if type(issue_number) is not int or not 1 <= issue_number <= 999999999:
        raise ProjectionError("issue_number_invalid")
    request = urllib.request.Request(
        f"https://api.github.com/repos/{SOURCE_REPOSITORY}/issues/{issue_number}",
        headers={"Authorization": "Bearer " + token.strip(),
                 "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28",
                 "User-Agent": "Humshri-Project-Task-Projection"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read(128001)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 404):
            return {"state": "unavailable"}
        raise ProjectionError("source_issue_http_error") from None
    except (urllib.error.URLError, TimeoutError):
        raise ProjectionError("source_issue_transport_error") from None
    if len(raw) > 128000:
        raise ProjectionError("source_issue_response_too_large")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProjectionError("source_issue_invalid_json") from None
    if (not isinstance(payload, dict) or payload.get("number") != issue_number
        or payload.get("pull_request") is not None
        or payload.get("state") not in {"open", "closed"}
        or not isinstance(payload.get("node_id"), str)
        or not re.fullmatch(r"[A-Za-z0-9_=-]{4,256}", payload["node_id"])):
        return {"state": "unavailable"}
    return {"state": payload["state"], "node_id": payload["node_id"]}


def _pointer(issue_number: int) -> str:
    return f"{SOURCE_REPOSITORY}#{issue_number}"


def _project_items_by_pointer(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        content = item.get("content") if isinstance(item, dict) else None
        if not isinstance(content, dict) or content.get("__typename") != "DraftIssue":
            continue
        pointer = parse_source_issue_pointer(content.get("body"))
        if pointer is not None:
            found.setdefault(pointer, []).append(item)
    return found


def _wait_for_pointer(client: Any, project_id: str, pointer: str,
                      *, timeout_seconds: float = 20.0) -> list[dict[str, Any]]:
    deadline = time.monotonic() + timeout_seconds
    while True:
        matches = _project_items_by_pointer(client.list_project_items(project_id)).get(pointer, [])
        if len(matches) > 1:
            raise ProjectionError("duplicate_project_projection")
        if matches:
            return matches
        if time.monotonic() >= deadline:
            return []
        time.sleep(0.5)


def run_projection(client: Any, *, registry_snapshot: dict[str, Any],
                   issue_reader: Callable[[int], dict[str, str]]) -> dict[str, Any]:
    """Validate all inputs before writes; create cards and default only missing Lifecycle values."""
    try:
        registry = validate_registry_snapshot(registry_snapshot)
    except DispatcherPreflightError:
        raise ProjectionError("registry_snapshot_invalid") from None

    project = client.get_project("user", PROJECT_OWNER, PROJECT_NUMBER)
    if (project.get("title") != PROJECT_TITLE or project.get("closed") is not False
        or project.get("public") is not False or project.get("viewerCanUpdate") is not True):
        raise ProjectionError("project_identity_visibility_or_permission_invalid")
    project_id = project.get("id")
    if not isinstance(project_id, str) or not re.fullmatch(r"[A-Za-z0-9_=-]{4,256}", project_id):
        raise ProjectionError("project_id_invalid")

    fields = ((project.get("fields") or {}).get("nodes") or [])
    lifecycle = next((field for field in fields if isinstance(field, dict)
        and field.get("__typename") == "ProjectV2SingleSelectField"
        and field.get("name") == "Lifecycle"), None)
    options_by_name = {option.get("name"): option.get("id") for option in (lifecycle or {}).get("options", [])
                       if isinstance(option, dict)}
    if (lifecycle is None or not LIFECYCLE_OPTIONS.issubset(options_by_name)
        or not isinstance(lifecycle.get("id"), str)
        or any(not isinstance(options_by_name.get(name), str) for name in LIFECYCLE_OPTIONS)):
        raise ProjectionError("lifecycle_schema_invalid")
    lifecycle_field_id = lifecycle["id"]
    backlog_option_id = options_by_name["Backlog"]

    # Pre-validate every source Issue before the first Project write.
    validated = []
    for task in registry["eligible_tasks"]:
        issue = issue_reader(task["issue_number"])
        if not isinstance(issue, dict) or issue.get("state") != "open":
            raise ProjectionError("canonical_issue_not_open_or_unavailable")
        node_id = issue.get("node_id")
        if not isinstance(node_id, str) or not re.fullmatch(r"[A-Za-z0-9_=-]{4,256}", node_id):
            raise ProjectionError("canonical_issue_identity_invalid")
        validated.append((task["issue_number"], node_id))

    by_pointer = _project_items_by_pointer(client.list_project_items(project_id))
    for issue_number, _node_id in validated:
        if len(by_pointer.get(_pointer(issue_number), [])) > 1:
            raise ProjectionError("duplicate_project_projection")

    created = existing = lifecycle_written = 0
    for issue_number, _node_id in validated:
        pointer = _pointer(issue_number)
        matches = by_pointer.get(pointer, [])
        if matches:
            item_id = matches[0].get("id")
            was_created = False
            existing += 1
        else:
            item_id, was_created = client.add_draft_projection(project_id, "Humshri task", pointer)
            if was_created:
                created += 1
            else:
                existing += 1
        observed = _wait_for_pointer(client, project_id, pointer)
        if len(observed) != 1 or not isinstance(item_id, str) or observed[0].get("id") != item_id:
            raise ProjectionError("project_projection_write_not_verified")
        content = observed[0].get("content")
        if (not isinstance(content, dict) or content.get("title") != "Humshri task"
            or parse_source_issue_pointer(content.get("body")) != pointer):
            raise ProjectionError("project_projection_content_mismatch")
        values = ((observed[0].get("fieldValues") or {}).get("nodes") or [])
        has_lifecycle = any(isinstance(value, dict)
            and (value.get("field") or {}).get("id") == lifecycle_field_id for value in values)
        if not has_lifecycle:
            client.set_single_select(project_id, item_id, lifecycle_field_id, backlog_option_id,
                                     project_schema=project)
            verified = _wait_for_pointer(client, project_id, pointer)
            verified_values = ((verified[0].get("fieldValues") or {}).get("nodes") or []) if len(verified) == 1 else []
            if not any(isinstance(value, dict)
                and (value.get("field") or {}).get("id") == lifecycle_field_id
                and value.get("optionId") == backlog_option_id for value in verified_values):
                raise ProjectionError("project_lifecycle_default_not_verified")
            lifecycle_written += 1

    return {"result": "canonical_task_projection_complete",
            "eligible_task_count": len(validated), "created_card_count": created,
            "existing_card_count": existing, "lifecycle_values_written": lifecycle_written,
            "execution_authorized": False}


def _load_snapshot(path: str) -> dict[str, Any]:
    if not isinstance(path, str) or not path:
        raise ProjectionError("registry_snapshot_path_missing")
    try:
        with open(path, "rb") as stream:
            raw = stream.read(131073)
    except OSError:
        raise ProjectionError("registry_snapshot_unavailable") from None
    if len(raw) > 131072:
        raise ProjectionError("registry_snapshot_too_large")
    try:
        snapshot = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise ProjectionError("registry_snapshot_invalid_json") from None
    return validate_registry_snapshot(snapshot)


def main() -> int:
    if os.environ.get("HUMSHRI_PROJECT_PROJECTION_ENABLED") != "true":
        print(json.dumps({"result": "skipped", "reason": "projection_disabled"}, sort_keys=True))
        return 0
    try:
        snapshot = _load_snapshot(os.environ.get("HUMSHRI_REGISTRY_SNAPSHOT_PATH", ""))
        client = ProjectsV2Client(os.environ.get("HUMSHRI_PROJECTS_TOKEN", ""))
        report = run_projection(client, registry_snapshot=snapshot,
            issue_reader=lambda number: read_canonical_issue(
                os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", ""), number))
    except (ProjectionError, GitHubProjectsError, DispatcherPreflightError) as exc:
        code = getattr(exc, "code", "projection_blocked")
        print(json.dumps({"result": "blocked", "reason": code}, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
