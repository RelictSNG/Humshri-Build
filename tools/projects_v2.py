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
              id title url closed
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
            for item in connection.get("nodes") or []:
                content = item.get("content") if isinstance(item, dict) else None
                if isinstance(content, dict) and content.get("id") == issue_node_id:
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
        fields = ((project_schema.get("fields") or {}).get("nodes") or [])
        field = next((f for f in fields if isinstance(f, dict) and f.get("id") == field_id), None)
        if not isinstance(field, dict) or field.get("__typename") != "ProjectV2SingleSelectField":
            raise GitHubProjectsError("single_select_field_not_in_schema")
        options = field.get("options") or []
        if not any(isinstance(option, dict) and option.get("id") == option_id for option in options):
            raise GitHubProjectsError("single_select_option_not_in_schema")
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


def _validate_node_id(value: str, name: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_=-]{4,256}", value):
        raise GitHubProjectsError(name + "_invalid")
