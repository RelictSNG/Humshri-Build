"""One-shot, reversible permission probe for a synthetic Project draft card.

This is not a task projection and never changes a canonical Issue. It creates a
reserved sentinel draft, verifies its exact run-scoped identity, deletes that
same Project item, and verifies absence. The workflow gate is disabled by default.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Callable

try:
    from tools.projects_v2 import GitHubProjectsError, ProjectsV2Client
except ModuleNotFoundError as exc:
    if exc.name != "tools":
        raise
    from projects_v2 import GitHubProjectsError, ProjectsV2Client

PROJECT_OWNER = "RelictSNG"
PROJECT_NUMBER = 1
PROJECT_TITLE = "Humshri Development"
SOURCE_ISSUE = "RelictSNG/Humshri-GPT#999999999"
SOURCE_REPOSITORY = "RelictSNG/Humshri-GPT"
PILOT_TITLE_PREFIX = "Humshri temporary cleanup probe "


def sentinel_issue_is_absent(token: str) -> bool:
    """Require a definite 404; permission failures must not be mistaken for absence."""
    if not isinstance(token, str) or not token.strip():
        raise GitHubProjectsError("source_read_token_missing")
    request = urllib.request.Request(
        f"https://api.github.com/repos/{SOURCE_REPOSITORY}/issues/999999999",
        headers={
            "Authorization": "Bearer " + token.strip(),
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Humshri-Project-Draft-Pilot",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read(1)
            return False
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return True
        if exc.code == 403:
            raise GitHubProjectsError("sentinel_issue_access_denied") from None
        raise GitHubProjectsError("sentinel_issue_check_http_error") from None
    except (urllib.error.URLError, TimeoutError):
        raise GitHubProjectsError("sentinel_issue_check_transport_error") from None


def run_pilot(
    client: Any,
    *,
    run_id: str,
    issue_is_absent: Callable[[], bool],
) -> dict[str, Any]:
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9]{1,20}", run_id):
        raise GitHubProjectsError("pilot_run_id_invalid")

    project = client.get_project("user", PROJECT_OWNER, PROJECT_NUMBER)
    if project.get("title") != PROJECT_TITLE or project.get("closed") is not False:
        raise GitHubProjectsError("project_identity_or_state_invalid")
    if project.get("public") is not False:
        raise GitHubProjectsError("project_visibility_invalid")
    if project.get("viewerCanUpdate") is not True:
        raise GitHubProjectsError("project_write_permission_missing")
    project_id = project.get("id")
    if not isinstance(project_id, str) or not project_id:
        raise GitHubProjectsError("project_id_missing")

    if issue_is_absent() is not True:
        raise GitHubProjectsError("sentinel_issue_is_not_absent")

    existing = client.find_draft_projection(project_id, SOURCE_ISSUE)
    if existing is not None:
        raise GitHubProjectsError("sentinel_projection_already_exists")

    title = PILOT_TITLE_PREFIX + run_id
    item_id: str | None = None
    deleted = False
    try:
        item_id, _created = client.add_draft_projection(project_id, title, SOURCE_ISSUE)
        observed = client.find_draft_projection(project_id, SOURCE_ISSUE)
        content = observed.get("content") if isinstance(observed, dict) else None
        if (
            not isinstance(item_id, str)
            or not isinstance(observed, dict)
            or observed.get("id") != item_id
            or not isinstance(content, dict)
            or content.get("__typename") != "DraftIssue"
            or content.get("title") != title
        ):
            raise GitHubProjectsError("pilot_created_item_identity_mismatch")

        if client.delete_draft_projection(project_id, SOURCE_ISSUE, item_id) is not True:
            raise GitHubProjectsError("pilot_delete_not_confirmed")
        deleted = True
        if client.find_draft_projection(project_id, SOURCE_ISSUE) is not None:
            raise GitHubProjectsError("pilot_read_after_delete_failed")
    except Exception as exc:
        # Recover an ID if add returned an ambiguous error after the server created
        # our uniquely titled draft. Never delete a different title or item ID.
        if not deleted:
            try:
                observed = client.find_draft_projection(project_id, SOURCE_ISSUE)
                if observed is None:
                    deleted = True
                else:
                    content = observed.get("content") if isinstance(observed, dict) else None
                    observed_id = observed.get("id") if isinstance(observed, dict) else None
                    if (
                        isinstance(content, dict)
                        and content.get("title") == title
                        and isinstance(observed_id, str)
                        and (item_id is None or observed_id == item_id)
                    ):
                        item_id = observed_id
                        client.delete_draft_projection(project_id, SOURCE_ISSUE, item_id)
                        deleted = client.find_draft_projection(project_id, SOURCE_ISSUE) is None
            except Exception:
                deleted = False
        if not deleted:
            raise GitHubProjectsError("pilot_failed_cleanup_not_confirmed") from None
        if isinstance(exc, GitHubProjectsError):
            raise
        raise GitHubProjectsError("pilot_unexpected_error") from None
    return {
        "result": "reversible_project_draft_pilot_passed",
        "project_write_permission": True,
        "created_and_verified": True,
        "deleted_and_absent": True,
    }


def main() -> int:
    if os.environ.get("HUMSHRI_PROJECT_DRAFT_PILOT_ENABLED") != "true":
        print(json.dumps({"result": "skipped", "reason": "pilot_disabled"}, sort_keys=True))
        return 0
    try:
        client = ProjectsV2Client(os.environ.get("HUMSHRI_PROJECTS_TOKEN", ""))
        report = run_pilot(
            client,
            run_id=os.environ.get("GITHUB_RUN_ID", ""),
            issue_is_absent=lambda: sentinel_issue_is_absent(
                os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", "")
            ),
        )
    except GitHubProjectsError as exc:
        print(json.dumps({"result": "blocked", "reason": exc.code}, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
