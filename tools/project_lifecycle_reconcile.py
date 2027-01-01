"""Reconcile the one known validating task's stale Project Ready status.

HUM-047 is validating in the pinned application baseline and has an open Draft
PR #362 awaiting physical validation. Its Project Lifecycle must not remain
Ready while HUM-045 is the only eligible registry task.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from tools.project_dispatcher_preflight import (
    PROJECT_NUMBER, PROJECT_OWNER, PROJECT_TITLE, SOURCE_REPOSITORY,
    LIFECYCLE_FIELD, read_canonical_issue_state,
)
from tools.projects_v2 import ProjectsV2Client, GitHubProjectsError, parse_source_issue_pointer

KNOWN_BASELINE_SHA = "bf03a321b0466143ddb28ce7c881a35a45e1372c"
KNOWN_VALIDATING_ISSUE = 47
KNOWN_DRAFT_PR = 362
KNOWN_DRAFT_PR_UPDATED_AT = "2027-01-01T17:07:47Z"
_ALLOWED = {"Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"}


class LifecycleReconcileError(RuntimeError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_draft_pull_request(token: str) -> dict[str, Any]:
    # GitHub connector verified this PR was Draft at this exact issue
    # updated_at. The read-only Issue endpoint is available to the source token;
    # any subsequent metadata change invalidates this attestation.
    url = f"https://api.github.com/repos/{SOURCE_REPOSITORY}/issues/{KNOWN_DRAFT_PR}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Humshri-Project-Lifecycle-Reconciler",
        },
        method="GET",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(request, timeout=15) as response:
            raw = response.read(128_001)
    except urllib.error.HTTPError as exc:
        status = exc.code if type(exc.code) is int else 0
        exc.close()
        raise LifecycleReconcileError("known_validation_pr_http_" + str(status)) from None
    except urllib.error.URLError:
        raise LifecycleReconcileError("known_validation_pr_transport") from None
    except (TimeoutError, OSError):
        raise LifecycleReconcileError("known_validation_pr_io_error") from None
    if len(raw) > 128_000:
        raise LifecycleReconcileError("known_validation_pr_response_oversized")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise LifecycleReconcileError("known_validation_pr_response_invalid") from None
    if (
        not isinstance(payload, dict)
        or payload.get("number") != KNOWN_DRAFT_PR
        or payload.get("state") != "open"
        or payload.get("updated_at") != KNOWN_DRAFT_PR_UPDATED_AT
        or not isinstance(payload.get("pull_request"), dict)
        or payload.get("html_url") != f"https://github.com/{SOURCE_REPOSITORY}/pull/{KNOWN_DRAFT_PR}"
    ):
        raise LifecycleReconcileError("known_validation_pr_identity_or_state_mismatch")
    return payload


def reconcile_known_validating_card(
    projects_token: str,
    source_token: str,
    registry_snapshot: dict[str, Any],
    *,
    client=None,
    issue_reader=None,
    pr_reader=None,
) -> str:
    if (
        not isinstance(registry_snapshot, dict)
        or registry_snapshot.get("baseline_commit_sha") != KNOWN_BASELINE_SHA
        or registry_snapshot.get("baseline_ref") != "ci/humshri-0045-baseline"
    ):
        raise LifecycleReconcileError("known_validation_baseline_changed")
    issue = (issue_reader or (lambda: read_canonical_issue_state(source_token, KNOWN_VALIDATING_ISSUE)))()
    if not isinstance(issue, dict) or issue.get("state") != "open":
        raise LifecycleReconcileError("known_validation_issue_not_open")
    pull_request = (pr_reader or (lambda: read_draft_pull_request(projects_token)))()
    if (
        not isinstance(pull_request, dict)
        or pull_request.get("state") != "open"
        or pull_request.get("updated_at") != KNOWN_DRAFT_PR_UPDATED_AT
        or not isinstance(pull_request.get("pull_request"), dict)
        or pull_request.get("html_url") != f"https://github.com/{SOURCE_REPOSITORY}/pull/{KNOWN_DRAFT_PR}"
    ):
        raise LifecycleReconcileError("known_validation_pr_identity_or_state_mismatch")

    project_client = client or ProjectsV2Client(projects_token)
    project = project_client.get_project("user", PROJECT_OWNER, PROJECT_NUMBER)
    if (
        project.get("title") != PROJECT_TITLE
        or project.get("closed") is not False
        or project.get("public") is not False
        or project.get("viewerCanUpdate") is not True
    ):
        raise LifecycleReconcileError("project_identity_or_write_access_invalid")
    fields = ((project.get("fields") or {}).get("nodes") or [])
    lifecycle = next((field for field in fields
        if isinstance(field, dict) and field.get("name") == LIFECYCLE_FIELD
        and field.get("__typename") == "ProjectV2SingleSelectField"), None)
    if lifecycle is None:
        raise LifecycleReconcileError("project_lifecycle_field_invalid")
    options = lifecycle.get("options") or []
    testing = next((option for option in options
        if isinstance(option, dict) and option.get("name") == "Testing"), None)
    if not isinstance(testing, dict) or not isinstance(testing.get("id"), str):
        raise LifecycleReconcileError("project_testing_option_missing")

    pointer = f"{SOURCE_REPOSITORY}#{KNOWN_VALIDATING_ISSUE}"
    matches = []
    for item in project_client.list_project_items(project["id"]):
        content = item.get("content")
        if isinstance(content, dict) and content.get("__typename") == "DraftIssue":
            if parse_source_issue_pointer(content.get("body")) == pointer:
                matches.append(item)
    if len(matches) != 1:
        raise LifecycleReconcileError("known_validation_project_card_not_unique")
    item = matches[0]
    values = ((item.get("fieldValues") or {}).get("nodes") or [])
    lifecycle_value = next((value for value in values
        if isinstance(value, dict)
        and (value.get("field") or {}).get("name") == LIFECYCLE_FIELD), None)
    status = lifecycle_value.get("name") if isinstance(lifecycle_value, dict) else None
    if status not in _ALLOWED:
        raise LifecycleReconcileError("known_validation_project_lifecycle_invalid")
    if status in {"Done", "Release"}:
        raise LifecycleReconcileError("open_validating_issue_marked_done")
    if status == "Testing":
        return "already_testing"
    if status != "Ready":
        return "already_non_ready"
    if not isinstance(item.get("id"), str):
        raise LifecycleReconcileError("known_validation_project_item_id_missing")

    project_client.set_single_select(
        project["id"], item["id"], lifecycle["id"], testing["id"], project_schema=project,
    )
    verified = []
    for current in project_client.list_project_items(project["id"]):
        content = current.get("content")
        if isinstance(content, dict) and content.get("__typename") == "DraftIssue":
            if parse_source_issue_pointer(content.get("body")) == pointer:
                verified.append(current)
    if len(verified) != 1:
        raise LifecycleReconcileError("known_validation_project_card_readback_not_unique")
    current_values = ((verified[0].get("fieldValues") or {}).get("nodes") or [])
    current_status = next((value.get("name") for value in current_values
        if isinstance(value, dict)
        and (value.get("field") or {}).get("name") == LIFECYCLE_FIELD), None)
    if current_status != "Testing":
        raise LifecycleReconcileError("known_validation_project_lifecycle_readback_mismatch")
    return "demoted_ready_to_testing"


def main() -> int:
    try:
        with open(os.environ["HUMSHRI_REGISTRY_SNAPSHOT_PATH"], "r", encoding="utf-8") as stream:
            snapshot = json.load(stream)
        result = reconcile_known_validating_card(
            os.environ.get("HUMSHRI_PROJECTS_TOKEN", ""),
            os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", ""),
            snapshot,
        )
    except (KeyError, OSError, ValueError, LifecycleReconcileError) as exc:
        reason = str(exc) if isinstance(exc, LifecycleReconcileError) else "lifecycle_reconcile_input_invalid"
        print(json.dumps({"result": "blocked", "reason": reason}, sort_keys=True))
        return 2
    except Exception:
        print(json.dumps({"result": "blocked", "reason": "lifecycle_reconcile_api_error"}, sort_keys=True))
        return 2
    print(json.dumps({"result": result, "issue": KNOWN_VALIDATING_ISSUE, "lifecycle": "Testing"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
