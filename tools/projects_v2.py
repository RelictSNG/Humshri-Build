"""Trusted-host GitHub Projects v2 GraphQL adapter.

This module is intentionally not imported by or mounted into the Developer sandbox.
Callers must supply the token only from trusted runner environment and must keep
all Project mutations behind an explicit, disabled-by-default orchestration gate.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

GRAPHQL_URL = "https://api.github.com/graphql"
MAX_ITEM_PAGES = 100


class GitHubProjectsError(RuntimeError):
    """Sanitized Projects API failure; never contains response bodies or tokens."""

    def __init__(self, code: str, *, http_status: int | None = None):
        self.code = code
        self.http_status = http_status
        super().__init__(code)


class ProjectsV2Client:
    def __init__(self, token: str, *, timeout: float = 15.0):
        if not isinstance(token, str) or not token.strip():
            raise GitHubProjectsError("token_missing")
        if not 1 <= timeout <= 30:
            raise ValueError("timeout must be between 1 and 30 seconds")
        self._token = token.strip()
        self._timeout = timeout

    def execute(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip() or len(query) > 40_000:
            raise GitHubProjectsError("query_invalid")
        payload = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
        request = urllib.request.Request(
            GRAPHQL_URL,
            data=payload,
            headers={
                "Authorization": "Bearer " + self._token,
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "Humshri-ProjectsV2-TrustedHost",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read(2_000_001)
        except urllib.error.HTTPError as exc:
            code = "unauthorized" if exc.code == 401 else (
                "permission_denied" if exc.code == 403 else "http_error"
            )
            raise GitHubProjectsError(code, http_status=exc.code) from None
        except (urllib.error.URLError, TimeoutError):
            raise GitHubProjectsError("transport_error") from None
        if len(raw) > 2_000_000:
            raise GitHubProjectsError("response_too_large")
        try:
            result = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise GitHubProjectsError("response_invalid_json") from None
        if not isinstance(result, dict):
            raise GitHubProjectsError("response_invalid_shape")
        errors = result.get("errors")
        if errors:
            first = errors[0] if isinstance(errors, list) and errors else {}
            extensions = first.get("extensions", {}) if isinstance(first, dict) else {}
            code = extensions.get("code") if isinstance(extensions, dict) else None
            safe_code = code if isinstance(code, str) and re.fullmatch(r"[A-Z0-9_]{1,48}", code) else "graphql_error"
            raise GitHubProjectsError(safe_code.lower())
        data = result.get("data")
        if not isinstance(data, dict):
            raise GitHubProjectsError("response_missing_data")
        return data

    def get_project(self, owner_type: str, owner_login: str, number: int) -> dict[str, Any]:
        if owner_type not in {"user", "organization"}:
            raise GitHubProjectsError("owner_type_invalid")
        if not isinstance(owner_login, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", owner_login):
            raise GitHubProjectsError("owner_login_invalid")
        if type(number) is not int or number < 1:
            raise GitHubProjectsError("project_number_invalid")
        query = f"""
        query ProjectSchema($login: String!, $number: Int!) {{
          {owner_type}(login: $login) {{
            projectV2(number: $number) {{
              id title url closed public viewerCanUpdate
              fields(first: 100) {{
                totalCount
                nodes {{
                  __typename
                  ... on ProjectV2FieldCommon {{ id name dataType }}
                  ... on ProjectV2SingleSelectField {{ id name options {{ id name }} }}
                  ... on ProjectV2IterationField {{ id name configuration {{ startDay }} }}
                }}
              }}
            }}
          }}
        }}
        """
        owner = self.execute(query, {"login": owner_login, "number": number}).get(owner_type)
        project = owner.get("projectV2") if isinstance(owner, dict) else None
        if not isinstance(project, dict) or not isinstance(project.get("id"), str):
            raise GitHubProjectsError("project_not_found_or_not_accessible")
        return project

    def find_issue_item(self, project_id: str, issue_node_id: str) -> dict[str, Any] | None:
        _validate_node_id(project_id, "project_id")
        _validate_node_id(issue_node_id, "issue_node_id")
        query = """
        query ProjectItems($projectId: ID!, $after: String) {
          node(id: $projectId) {
            ... on ProjectV2 {
              items(first: 100, after: $after) {
                nodes {
                  id
                  content {
                    __typename
                    ... on Issue { id }
                  }
                }
                pageInfo { hasNextPage endCursor }
              }
            }
          }
        }
        """
        cursor = None
        for _ in range(MAX_ITEM_PAGES):
            data = self.execute(query, {"projectId": project_id, "after": cursor})
            project = data.get("node")
            connection = project.get("items") if isinstance(project, dict) else None
            if not isinstance(connection, dict):
                raise GitHubProjectsError("project_items_unavailable")
            if not isinstance(connection.get("pageInfo"), dict):
                raise GitHubProjectsError("project_items_pagination_unavailable")
            for item in connection.get("nodes") or []:
                content = item.get("content") if isinstance(item, dict) else None
                if isinstance(content, dict) and content.get("id") == issue_node_id:
                    if not isinstance(item.get("id"), str):
                        raise GitHubProjectsError("project_item_id_missing")
                    return item
            page = connection.get("pageInfo") or {}
            if page.get("hasNextPage") is not True:
                return None
            cursor = page.get("endCursor")
            if not isinstance(cursor, str) or not cursor:
                raise GitHubProjectsError("pagination_cursor_invalid")
        raise GitHubProjectsError("pagination_limit_exceeded")

    def add_issue(self, project_id: str, issue_node_id: str) -> tuple[str, bool]:
        """Return (item_id, created). Never blindly retry an ambiguous mutation."""
        existing = self.find_issue_item(project_id, issue_node_id)
        if existing is not None:
            return existing["id"], False
        mutation = """
        mutation AddIssue($projectId: ID!, $contentId: ID!) {
          addProjectV2ItemById(input: {projectId: $projectId, contentId: $contentId}) {
            item { id }
          }
        }
        """
        try:
            data = self.execute(mutation, {"projectId": project_id, "contentId": issue_node_id})
            item = (((data.get("addProjectV2ItemById") or {}).get("item")) or {})
            item_id = item.get("id")
            if not isinstance(item_id, str):
                raise GitHubProjectsError("add_item_response_invalid")
            return item_id, True
        except GitHubProjectsError:
            # Mutation outcome may be ambiguous. Reconcile by content ID before
            # propagating; do not retry the mutation blindly.
            existing = self.find_issue_item(project_id, issue_node_id)
            if existing is not None:
                return existing["id"], False
            raise

    def set_single_select(
        self, project_id: str, item_id: str, field_id: str, option_id: str,
        *, project_schema: dict[str, Any],
    ) -> None:
        _validate_node_id(project_id, "project_id")
        _validate_node_id(item_id, "item_id")
        _validate_node_id(field_id, "field_id")
        if not isinstance(option_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", option_id):
            raise GitHubProjectsError("option_id_invalid")
        if project_schema.get("id") != project_id:
            raise GitHubProjectsError("project_schema_id_mismatch")
        fields = ((project_schema.get("fields") or {}).get("nodes") or [])
        field = next((f for f in fields if isinstance(f, dict) and f.get("id") == field_id), None)
        if not isinstance(field, dict) or field.get("__typename") != "ProjectV2SingleSelectField":
            raise GitHubProjectsError("single_select_field_not_in_schema")
        options = field.get("options") or []
        if not any(isinstance(option, dict) and option.get("id") == option_id for option in options):
            raise GitHubProjectsError("single_select_option_not_in_schema")
        current_query = """
        query CurrentSingleSelect($itemId: ID!) {
          node(id: $itemId) {
            ... on ProjectV2Item {
              fieldValues(first: 100) {
                nodes {
                  ... on ProjectV2ItemFieldSingleSelectValue {
                    optionId
                    field { ... on ProjectV2SingleSelectField { id } }
                  }
                }
              }
            }
          }
        }
        """
        current_data = self.execute(current_query, {"itemId": item_id})
        current_item = current_data.get("node")
        if not isinstance(current_item, dict) or not isinstance(current_item.get("fieldValues"), dict):
            raise GitHubProjectsError("project_item_not_found_or_unavailable")
        values = current_item["fieldValues"].get("nodes") or []
        for value in values:
            if (
                isinstance(value, dict)
                and (value.get("field") or {}).get("id") == field_id
                and value.get("optionId") == option_id
            ):
                return False
        mutation = """
        mutation SetSingleSelect($projectId: ID!, $itemId: ID!, $fieldId: ID!, $optionId: String!) {
          updateProjectV2ItemFieldValue(input: {
            projectId: $projectId, itemId: $itemId, fieldId: $fieldId,
            value: {singleSelectOptionId: $optionId}
          }) { projectV2Item { id } }
        }
        """
        self.execute(mutation, {
            "projectId": project_id, "itemId": item_id,
            "fieldId": field_id, "optionId": option_id,
        })
        return True


    def list_project_items(self, project_id: str) -> list[dict[str, Any]]:
        """Return bounded Project items, including draft content and field values."""
        _validate_node_id(project_id, "project_id")
        query = """
        query ProjectItems($projectId: ID!, $after: String) {
          node(id: $projectId) {
            ... on ProjectV2 {
              items(first: 100, after: $after) {
                nodes {
                  id
                  content {
                    __typename
                    ... on DraftIssue { title body }
                          }
                  fieldValues(first: 100) {
                    nodes {
                      __typename
                      ... on ProjectV2ItemFieldSingleSelectValue {
                        name optionId
                        field { ... on ProjectV2SingleSelectField { id name } }
                      }
                    }
                  }
                }
                pageInfo { hasNextPage endCursor }
              }
            }
          }
        }
        """
        cursor = None
        items: list[dict[str, Any]] = []
        for _ in range(MAX_ITEM_PAGES):
            data = self.execute(query, {"projectId": project_id, "after": cursor})
            project = data.get("node")
            connection = project.get("items") if isinstance(project, dict) else None
            if not isinstance(connection, dict) or not isinstance(connection.get("pageInfo"), dict):
                raise GitHubProjectsError("project_items_unavailable")
            nodes = connection.get("nodes")
            if not isinstance(nodes, list):
                raise GitHubProjectsError("project_items_invalid")
            for item in nodes:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                    raise GitHubProjectsError("project_item_invalid")
                items.append(item)
            page = connection["pageInfo"]
            if page.get("hasNextPage") is not True:
                return items
            cursor = page.get("endCursor")
            if not isinstance(cursor, str) or not cursor:
                raise GitHubProjectsError("pagination_cursor_invalid")
        raise GitHubProjectsError("pagination_limit_exceeded")

    def find_draft_projection(self, project_id: str, source_issue: str) -> dict[str, Any] | None:
        """Find exactly one draft projection for a canonical private Issue."""
        _validate_source_issue(source_issue)
        matches = []
        for item in self.list_project_items(project_id):
            content = item.get("content")
            if not isinstance(content, dict) or content.get("__typename") != "DraftIssue":
                continue
            pointer = parse_source_issue_pointer(content.get("body"))
            if pointer == source_issue:
                matches.append(item)
        if len(matches) > 1:
            raise GitHubProjectsError("duplicate_project_projection")
        return matches[0] if matches else None

    def delete_draft_projection(
        self, project_id: str, source_issue: str, expected_item_id: str
    ) -> bool:
        """Delete only the exact draft projection previously verified by its stable pointer.

        Returns False when the projection is already absent. After an ambiguous
        mutation result, reconcile by pointer before deciding whether deletion
        succeeded; never retry the mutation blindly.
        """
        _validate_node_id(project_id, "project_id")
        _validate_source_issue(source_issue)
        _validate_node_id(expected_item_id, "expected_item_id")

        existing = self.find_draft_projection(project_id, source_issue)
        if existing is None:
            return False
        if existing.get("id") != expected_item_id:
            raise GitHubProjectsError("draft_projection_item_id_mismatch")
        content = existing.get("content")
        if (
            not isinstance(content, dict)
            or content.get("__typename") != "DraftIssue"
            or parse_source_issue_pointer(content.get("body")) != source_issue
        ):
            raise GitHubProjectsError("draft_projection_identity_mismatch")

        mutation = """
        mutation DeleteDraftProjection($projectId: ID!, $itemId: ID!) {
          deleteProjectV2Item(input: {projectId: $projectId, itemId: $itemId}) {
            deletedItemId
          }
        }
        """
        try:
            data = self.execute(mutation, {
                "projectId": project_id, "itemId": expected_item_id,
            })
            deleted_id = (((data.get("deleteProjectV2Item") or {}).get("deletedItemId")))
            if deleted_id != expected_item_id:
                raise GitHubProjectsError("draft_projection_delete_response_invalid")
        except GitHubProjectsError:
            current = self.find_draft_projection(project_id, source_issue)
            if current is None:
                return True
            if current.get("id") != expected_item_id:
                raise GitHubProjectsError("draft_projection_identity_changed") from None
            raise

        remaining = self.find_draft_projection(project_id, source_issue)
        if remaining is not None:
            raise GitHubProjectsError("draft_projection_delete_not_confirmed")
        return True

    def add_draft_projection(
        self, project_id: str, title: str, source_issue: str
    ) -> tuple[str, bool]:
        """Create a Project-native pointer. Callers must serialize creates per source Issue."""

        _validate_node_id(project_id, "project_id")
        _validate_source_issue(source_issue)
        if not isinstance(title, str) or not title.strip() or len(title) > 256:
            raise GitHubProjectsError("draft_title_invalid")
        existing = self.find_draft_projection(project_id, source_issue)
        if existing is not None:
            return existing["id"], False
        body = (
            "humshri_dispatch_schema=1\n"
            f"source_issue={source_issue}\n"
        )
        mutation = """
        mutation AddDraftProjection($projectId: ID!, $title: String!, $body: String!) {
          addProjectV2DraftIssue(input: {
            projectId: $projectId, title: $title, body: $body
          }) { projectItem { id } }
        }
        """
        try:
            data = self.execute(mutation, {
                "projectId": project_id, "title": title.strip(), "body": body,
            })
            item = (((data.get("addProjectV2DraftIssue") or {}).get("projectItem")) or {})
            item_id = item.get("id")
            if not isinstance(item_id, str):
                raise GitHubProjectsError("add_draft_response_invalid")
            return item_id, True
        except GitHubProjectsError:
            # Mutation outcome may be ambiguous. Reconcile by stable pointer; do not retry blindly.
            existing = self.find_draft_projection(project_id, source_issue)
            if existing is not None:
                return existing["id"], False
            raise


def _validate_node_id(value: str, name: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_=-]{4,256}", value):
        raise GitHubProjectsError(name + "_invalid")


def _validate_source_issue(value: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(
        r"RelictSNG/Humshri-GPT#[1-9][0-9]{0,8}", value
    ):
        raise GitHubProjectsError("source_issue_pointer_invalid")


def parse_source_issue_pointer(body: Any) -> str | None:
    """Parse the versioned, minimal pointer format used by Project draft cards."""
    if not isinstance(body, str) or len(body) > 4096:
        return None
    lines = body.splitlines()
    if len(lines) != 2 or lines[0] != "humshri_dispatch_schema=1":
        return None
    if not lines[1].startswith("source_issue="):
        return None
    value = lines[1][len("source_issue="):]
    try:
        _validate_source_issue(value)
    except GitHubProjectsError:
        return None
    return value
