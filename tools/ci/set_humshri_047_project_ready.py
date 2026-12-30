from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

try:\n    from tools.projects_v2 import GitHubProjectsError, ProjectsV2Client, parse_source_issue_pointer\nexcept ModuleNotFoundError as exc:\n    if exc.name != "tools":\n        raise\n    from projects_v2 import GitHubProjectsError, ProjectsV2Client, parse_source_issue_pointer

OWNER = "RelictSNG"
PROJECT_NUMBER = 1
PROJECT_TITLE = "Humshri Development"
SOURCE_REPOSITORY = "RelictSNG/Humshri-GPT"
ISSUE_NUMBER = 47
SOURCE_POINTER = f"{SOURCE_REPOSITORY}#{ISSUE_NUMBER}"
FIELD_NAME = "Lifecycle"
TARGET_STATUS = "Ready"

def issue_is_open(token: str) -> bool:
    request = urllib.request.Request(
        f"https://api.github.com/repos/{SOURCE_REPOSITORY}/issues/{ISSUE_NUMBER}",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Humshri-Project-Ready-OneShot",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = json.loads(response.read(128001))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
        raise SystemExit("Canonical source Issue could not be verified; no Project mutation performed.")
    return isinstance(payload, dict) and payload.get("number") == ISSUE_NUMBER and payload.get("state") == "open"

def main() -> None:
    project_token = os.environ.get("HUMSHRI_PROJECTS_TOKEN", "").strip()
    source_token = os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", "").strip()
    if not project_token or not source_token:
        raise SystemExit("Required credentials are missing; no Project mutation performed.")
    if not issue_is_open(source_token):
        raise SystemExit("Canonical source Issue is not open; no Project mutation performed.")

    client = ProjectsV2Client(project_token)
    project = client.get_project("user", OWNER, PROJECT_NUMBER)
    if (project.get("title") != PROJECT_TITLE or project.get("closed") is not False
            or project.get("public") is not False or project.get("viewerCanUpdate") is not True):
        raise SystemExit("Expected private editable Project was not verified; no mutation performed.")

    fields = ((project.get("fields") or {}).get("nodes") or [])
    lifecycle = next((f for f in fields if isinstance(f, dict) and f.get("name") == FIELD_NAME
                      and f.get("__typename") == "ProjectV2SingleSelectField"), None)
    if not isinstance(lifecycle, dict):
        raise SystemExit("Lifecycle single-select field unavailable; no mutation performed.")
    options = lifecycle.get("options") or []
    target = next((o for o in options if isinstance(o, dict) and o.get("name") == TARGET_STATUS), None)
    if not isinstance(target, dict) or not isinstance(target.get("id"), str):
        raise SystemExit("Ready option unavailable; no mutation performed.")

    item = client.find_draft_projection(project["id"], SOURCE_POINTER)
    if not isinstance(item, dict):
        raise SystemExit("Unique canonical HUM-047 Project card not found; no mutation performed.")
    item_id = item.get("id")
    if not isinstance(item_id, str):
        raise SystemExit("Project card identity invalid; no mutation performed.")
    values = ((item.get("fieldValues") or {}).get("nodes") or [])
    current = next((v for v in values if isinstance(v, dict)
                    and (v.get("field") or {}).get("name") == FIELD_NAME), None)
    current_status = current.get("name") if isinstance(current, dict) else None
    if current_status not in {"Backlog", "Ready"}:
        raise SystemExit("HUM-047 is not in the expected Backlog/Ready state; no mutation performed.")

    changed = False
    if current_status != TARGET_STATUS:
        changed = client.set_single_select(
            project["id"], item_id, lifecycle["id"], target["id"], project_schema=project
        )

    verified = client.find_draft_projection(project["id"], SOURCE_POINTER)
    verified_values = ((verified or {}).get("fieldValues") or {}).get("nodes") or []
    verified_status = next((v.get("name") for v in verified_values if isinstance(v, dict)
                            and (v.get("field") or {}).get("name") == FIELD_NAME), None)
    if verified_status != TARGET_STATUS:
        raise SystemExit("Project status update could not be verified.")
    print("HUM-047 Project Lifecycle verified: Ready; changed=" + str(bool(changed)).lower())

if __name__ == "__main__":
    main()
