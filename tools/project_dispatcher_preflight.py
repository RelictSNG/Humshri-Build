"""Read-only preflight for the personal Humshri Development Project.

This tool never mutates Project items, task registries, leases, or repository state.
It emits only aggregate counters and sanitized reason codes.
"""
from __future__ import annotations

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
except ModuleNotFoundError as exc:
    if exc.name != "tools":
        raise
    from projects_v2 import (
        GitHubProjectsError,
        ProjectsV2Client,
        parse_source_issue_pointer,
    )

PROJECT_OWNER = "RelictSNG"
PROJECT_NUMBER = 1
PROJECT_TITLE = "Humshri Development"
SOURCE_REPOSITORY = "RelictSNG/Humshri-GPT"
LIFECYCLE_FIELD = "Lifecycle"
LIFECYCLE_OPTIONS = {
    "Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"
}


class DispatcherPreflightError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def read_canonical_issue_state(token: str, issue_number: int) -> str:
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
        return "unavailable"
    return payload["state"]


def build_preflight_report(
    project: dict[str, Any],
    items: list[dict[str, Any]],
    issue_state_reader: Callable[[int], str],
) -> dict[str, Any]:
    """Validate Project privacy/schema and classify pointers without authorizing execution."""
    if not isinstance(project, dict) or project.get("title") != PROJECT_TITLE:
        raise DispatcherPreflightError("project_identity_mismatch")
    if project.get("closed") is not False:
        raise DispatcherPreflightError("project_closed_or_unknown")
    if project.get("public") is not False:
        raise DispatcherPreflightError("project_public_or_visibility_unknown")

    fields = ((project.get("fields") or {}).get("nodes") or [])
    lifecycle = next(
        (
            field for field in fields
            if isinstance(field, dict)
            and field.get("name") == LIFECYCLE_FIELD
            and field.get("__typename") == "ProjectV2SingleSelectField"
        ),
        None,
    )
    if lifecycle is None:
        raise DispatcherPreflightError("lifecycle_field_missing_or_invalid")
    options = lifecycle.get("options")
    names = {
        option.get("name") for option in options
        if isinstance(option, dict) and isinstance(option.get("name"), str)
    } if isinstance(options, list) else set()
    if not LIFECYCLE_OPTIONS.issubset(names):
        raise DispatcherPreflightError("lifecycle_options_incomplete")

    counts = {
        "project_item_count": len(items),
        "draft_card_count": 0,
        "malformed_draft_count": 0,
        "ready_card_count": 0,
        "ready_open_issue_count": 0,
        "ready_closed_issue_count": 0,
        "ready_unavailable_issue_count": 0,
        "non_ready_card_count": 0,
        "missing_lifecycle_count": 0,
    }
    for item in items:
        content = item.get("content") if isinstance(item, dict) else None
        if not isinstance(content, dict) or content.get("__typename") != "DraftIssue":
            continue
        counts["draft_card_count"] += 1
        pointer = parse_source_issue_pointer(content.get("body"))
        if pointer is None:
            counts["malformed_draft_count"] += 1
            continue

        field_values = ((item.get("fieldValues") or {}).get("nodes") or [])
        lifecycle_value = next(
            (
                value for value in field_values
                if isinstance(value, dict)
                and (value.get("field") or {}).get("name") == LIFECYCLE_FIELD
            ),
            None,
        )
        status = lifecycle_value.get("name") if isinstance(lifecycle_value, dict) else None
        if status is None:
            counts["missing_lifecycle_count"] += 1
            continue
        if status != "Ready":
            counts["non_ready_card_count"] += 1
            continue

        counts["ready_card_count"] += 1
        match = re.fullmatch(r"RelictSNG/Humshri-GPT#([1-9][0-9]{0,8})", pointer)
        if not match:
            counts["ready_unavailable_issue_count"] += 1
            continue
        state = issue_state_reader(int(match.group(1)))
        if state == "open":
            counts["ready_open_issue_count"] += 1
        elif state == "closed":
            counts["ready_closed_issue_count"] += 1
        else:
            counts["ready_unavailable_issue_count"] += 1

    return {
        "result": "read_only_preflight_complete",
        "project_private": True,
        "lifecycle_schema": "valid",
        **counts,
        "registry_manifest_gate": "not_evaluated",
        "execution_authorized": False,
    }


def run_preflight(projects_token: str, source_read_token: str) -> dict[str, Any]:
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
    )


def main() -> int:
    projects_token = os.environ.get("HUMSHRI_PROJECTS_TOKEN", "")
    source_token = os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", "")
    try:
        report = run_preflight(projects_token, source_token)
    except (DispatcherPreflightError, GitHubProjectsError) as exc:
        print(json.dumps({"result": "blocked", "reason": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
