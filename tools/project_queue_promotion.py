"""Promote only the selected, fully validated queue item to Project Ready.

This is a narrow trusted-runner mutation: it may create one missing canonical
pointer and promote only the selected item after the issue, registry manifest,
dependencies, Project identity and pointer uniqueness all reconcile.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from tools.project_dispatcher_preflight import (
    PROJECT_NUMBER, PROJECT_OWNER, PROJECT_TITLE, SOURCE_REPOSITORY,
    LIFECYCLE_FIELD, validate_registry_snapshot, load_registry_snapshot,
    read_canonical_issue_state,
)
from tools.projects_v2 import ProjectsV2Client, GitHubProjectsError, parse_source_issue_pointer


def promote_selected_issue(projects_token: str, source_token: str,
                           snapshot: dict, issue_number: int) -> str:
    if type(issue_number) is not int or issue_number < 1:
        raise GitHubProjectsError("selected_issue_invalid")
    registry = validate_registry_snapshot(snapshot)
    eligible = [task for task in registry["eligible_tasks"]
                if task["issue_number"] == issue_number]
    if len(eligible) != 1:
        raise GitHubProjectsError("selected_issue_not_uniquely_registry_eligible")
    issue = read_canonical_issue_state(source_token, issue_number)
    if not isinstance(issue, dict) or issue.get("state") != "open":
        raise GitHubProjectsError("selected_source_issue_not_open")

    client = ProjectsV2Client(projects_token)
    project = client.get_project("user", PROJECT_OWNER, PROJECT_NUMBER)
    if (project.get("title") != PROJECT_TITLE or project.get("closed") is not False
            or project.get("public") is not False or project.get("viewerCanUpdate") is not True):
        raise GitHubProjectsError("project_identity_or_write_access_invalid")
    fields = ((project.get("fields") or {}).get("nodes") or [])
    lifecycle = next((field for field in fields
                      if isinstance(field, dict) and field.get("name") == LIFECYCLE_FIELD
                      and field.get("__typename") == "ProjectV2SingleSelectField"), None)
    if lifecycle is None:
        raise GitHubProjectsError("lifecycle_field_invalid")
    options = lifecycle.get("options") or []
    ready = next((option for option in options
                  if isinstance(option, dict) and option.get("name") == "Ready"), None)
    if not isinstance(ready, dict) or not isinstance(ready.get("id"), str):
        raise GitHubProjectsError("ready_option_missing")

    pointer = f"{SOURCE_REPOSITORY}#{issue_number}"
    matches = []
    draft_count = 0
    canonical_pointer_count = 0
    for item in client.list_project_items(project["id"]):
        content = item.get("content")
        if isinstance(content, dict) and content.get("__typename") == "DraftIssue":
            draft_count += 1
            parsed_pointer = parse_source_issue_pointer(content.get("body"))
            if parsed_pointer is not None:
                canonical_pointer_count += 1
            if parsed_pointer == pointer:
                matches.append(item)
    created_projection = False
    if len(matches) == 0:
        task_id = eligible[0]["task_id"]
        client.add_draft_projection(project["id"], task_id, pointer)
        created_projection = True
        matches = []
        for item in client.list_project_items(project["id"]):
            content = item.get("content")
            if isinstance(content, dict) and content.get("__typename") == "DraftIssue":
                if parse_source_issue_pointer(content.get("body")) == pointer:
                    matches.append(item)
        if len(matches) != 1:
            raise GitHubProjectsError("new_canonical_project_card_not_unique")
    if len(matches) > 1:
        statuses = []
        titles = []
        field_values = []
        for candidate in matches:
            content = candidate.get("content") or {}
            titles.append(content.get("title") if isinstance(content.get("title"), str) else "")
            values = ((candidate.get("fieldValues") or {}).get("nodes") or [])
            status_value = next((value.get("name") for value in values
                if isinstance(value, dict)
                and (value.get("field") or {}).get("name") == LIFECYCLE_FIELD), None)
            statuses.append(status_value if status_value in {"Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"} else "unknown")
            field_values.append(json.dumps(values, sort_keys=True, separators=(",", ":")))
        counts = {name: statuses.count(name) for name in ("Ready", "Backlog", "In Progress", "Review", "Testing", "Done", "Release", "unknown")}
        reason = (
            "duplicate_project_cards_n" + str(len(matches))
            + "_ready" + str(counts["Ready"])
            + "_backlog" + str(counts["Backlog"])
            + "_other" + str(len(matches) - counts["Ready"] - counts["Backlog"])
            + "_titles_same" + str(int(len(set(titles)) <= 1))
            + "_fields_same" + str(int(len(set(field_values)) <= 1))
            + "_draft_cards" + str(draft_count)
            + "_canonical_pointers" + str(canonical_pointer_count)
        )
        raise GitHubProjectsError(reason)
    item = matches[0]
    values = ((item.get("fieldValues") or {}).get("nodes") or [])
    lifecycle_value = next((value for value in values
        if isinstance(value, dict)
        and (value.get("field") or {}).get("name") == LIFECYCLE_FIELD), None)
    status = lifecycle_value.get("name") if isinstance(lifecycle_value, dict) else None
    if status == "Ready":
        return "already_ready"
    if status != "Backlog" and not (created_projection and status is None):
        safe_status = status if status in {"Ready", "Backlog", "In Progress", "Review", "Testing", "Done", "Release"} else "none"
        raise GitHubProjectsError("project_card_not_in_promotable_backlog_status_" + safe_status.lower().replace(" ", "_") + "_created_" + str(int(created_projection)))
    if not isinstance(item.get("id"), str):
        raise GitHubProjectsError("project_item_id_missing")

    client.set_single_select(project["id"], item["id"], lifecycle["id"], ready["id"],
                             project_schema=project)
    verified = []
    for current in client.list_project_items(project["id"]):
        content = current.get("content")
        if isinstance(content, dict) and content.get("__typename") == "DraftIssue":
            if parse_source_issue_pointer(content.get("body")) == pointer:
                verified.append(current)
    if len(verified) != 1:
        raise GitHubProjectsError("post_mutation_card_identity_unverified")
    current_values = ((verified[0].get("fieldValues") or {}).get("nodes") or [])
    current_status = next((value.get("name") for value in current_values
        if isinstance(value, dict)
        and (value.get("field") or {}).get("name") == LIFECYCLE_FIELD), None)
    if current_status != "Ready":
        raise GitHubProjectsError("post_mutation_ready_status_unverified")
    return "promoted"


def main() -> int:
    try:
        snapshot = load_registry_snapshot(os.environ["HUMSHRI_REGISTRY_SNAPSHOT_PATH"])
        issue_text = Path(os.environ["HUMSHRI_SELECTED_ISSUE_PATH"]).read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[1-9][0-9]{0,8}", issue_text):
            raise GitHubProjectsError("selected_issue_file_invalid")
        result = promote_selected_issue(
            os.environ.get("HUMSHRI_PROJECTS_TOKEN", ""),
            os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", ""),
            snapshot, int(issue_text),
        )
    except (KeyError, OSError, GitHubProjectsError, ValueError) as exc:
        code = str(exc) if isinstance(exc, GitHubProjectsError) else "promotion_input_invalid"
        print(json.dumps({"result": "blocked", "reason": code}, sort_keys=True))
        return 2
    print(json.dumps({"result": result, "lifecycle": "Ready"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
