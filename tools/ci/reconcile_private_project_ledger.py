"""Read-only Project observation collector with opt-in private ledger CAS write.

Runs only on trusted Build main. It reads Project #1 and canonical Issues,
builds digest-only observations, and writes only the private reconciliation
ledger when explicitly enabled. It never mutates Project lifecycle fields.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from typing import Any

from tools.projects_v2 import ProjectsV2Client, parse_source_issue_pointer
from tools.project_schema_fingerprint import build_project_schema_fingerprint

REPOSITORY = "RelictSNG/Humshri-GPT"
PROJECT_TITLE = "Humshri Development"
PROJECT_NUMBER = 1
LIFECYCLE_FIELD = "Lifecycle"
_LIFECYCLE_OPTIONS = {"Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"}
_OPAQUE_ID = re.compile(r"^[A-Za-z0-9_+/=-]{1,256}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def required(name: str, *, maximum: int = 4096) -> str:
    value = os.environ.get(name, "")
    if not value or len(value) > maximum or "\n" in value or "\r" in value:
        raise RuntimeError(name.lower() + "_missing_or_invalid")
    return value


def read_issue(issue_number: int, token: str) -> dict[str, Any]:
    from tools.agent_protocol.github_http import fetch_github_get
    path = f"/repos/{REPOSITORY}/issues/{issue_number}"
    response = fetch_github_get(path, token)
    if response.get("status") != 200 or not isinstance(response.get("body"), bytes):
        raise RuntimeError("canonical_issue_unavailable")
    try:
        issue = json.loads(response["body"].decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeError, ValueError, RecursionError):
        raise RuntimeError("canonical_issue_response_invalid") from None
    if (
        not isinstance(issue, dict)
        or issue.get("number") != issue_number
        or issue.get("state") not in {"open", "closed"}
        or not isinstance(issue.get("node_id"), str)
        or not _OPAQUE_ID.fullmatch(issue["node_id"])
        or not isinstance(issue.get("title"), str)
        or not 1 <= len(issue["title"]) <= 256
        or not isinstance(issue.get("updated_at"), str)
        or not 1 <= len(issue["updated_at"]) <= 64
    ):
        raise RuntimeError("canonical_issue_identity_invalid")
    return issue


def build_observation(*, canonical_issue_node_id: str, project_item_id: str,
                      issue_freshness_sha256: str, lifecycle: str,
                      schema_fingerprint: str, last_synced_at: str,
                      outcome: str = "observed") -> dict[str, str]:
    if not isinstance(canonical_issue_node_id, str) or not _OPAQUE_ID.fullmatch(canonical_issue_node_id):
        raise RuntimeError("issue_node_id_invalid")
    if not isinstance(project_item_id, str) or not _OPAQUE_ID.fullmatch(project_item_id):
        raise RuntimeError("project_item_id_invalid")
    if lifecycle not in _LIFECYCLE_OPTIONS or outcome not in {"observed", "unchanged", "blocked"}:
        raise RuntimeError("observation_state_invalid")
    if not isinstance(issue_freshness_sha256, str) or not _SHA256.fullmatch(issue_freshness_sha256):
        raise RuntimeError("observation_digest_invalid")
    if not isinstance(schema_fingerprint, str) or not _SHA256.fullmatch(schema_fingerprint):
        raise RuntimeError("observation_digest_invalid")
    payload = {
        "canonical_issue_node_id": canonical_issue_node_id,
        "project_item_id": project_item_id,
        "operation": "project_lifecycle_observation_v1",
        "lifecycle": lifecycle,
        "schema_fingerprint": schema_fingerprint,
    }
    idempotency = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "canonical_issue_node_id": canonical_issue_node_id,
        "project_item_id": project_item_id,
        "idempotency_key": idempotency,
        "issue_freshness_sha256": issue_freshness_sha256,
        "last_lifecycle": lifecycle,
        "last_synced_at": last_synced_at,
        "outcome": outcome,
    }


def collect_observation(project: dict[str, Any], items: list[dict[str, Any]],
                        source_token: str, schema_fingerprint: str,
                        previous_ledger: dict[str, Any]) -> dict[str, Any]:
    fields = ((project.get("fields") or {}).get("nodes") or [])
    lifecycle = next(
        field for field in fields
        if isinstance(field, dict) and field.get("name") == LIFECYCLE_FIELD
    )
    lifecycle_id = lifecycle["id"]
    options = {item["id"]: item["name"] for item in lifecycle["options"]}
    if set(options.values()) != _LIFECYCLE_OPTIONS:
        raise RuntimeError("lifecycle_schema_invalid")

    candidates = []
    seen_issue_numbers = set()
    seen_item_ids = set()
    for item in items:
        content = item.get("content") if isinstance(item, dict) else None
        if not isinstance(content, dict) or content.get("__typename") != "DraftIssue":
            raise RuntimeError("project_item_content_type_unsupported")
        pointer = parse_source_issue_pointer(content.get("body"))
        match = re.fullmatch(r"RelictSNG/Humshri-GPT#([1-9][0-9]{0,8})", pointer or "")
        if not match:
            raise RuntimeError("project_canonical_pointer_invalid")
        issue_number = int(match.group(1))
        item_id = item.get("id")
        if not isinstance(item_id, str) or not _OPAQUE_ID.fullmatch(item_id):
            raise RuntimeError("project_item_identity_invalid")
        if issue_number in seen_issue_numbers or item_id in seen_item_ids:
            raise RuntimeError("project_duplicate_pointer_or_item")
        seen_issue_numbers.add(issue_number)
        seen_item_ids.add(item_id)

        values = ((item.get("fieldValues") or {}).get("nodes") or [])
        lifecycle_values = [
            value for value in values
            if isinstance(value, dict)
            and isinstance(value.get("field"), dict)
            and value["field"].get("id") == lifecycle_id
        ]
        if len(lifecycle_values) != 1:
            raise RuntimeError("project_lifecycle_value_missing_or_ambiguous")
        option_id = lifecycle_values[0].get("optionId")
        status = lifecycle_values[0].get("name")
        if option_id not in options or options[option_id] != status or status not in _LIFECYCLE_OPTIONS:
            raise RuntimeError("project_lifecycle_value_invalid")

        issue = read_issue(issue_number, source_token)
        if ((issue["state"] == "open" and status in {"Done", "Release"})
                or (issue["state"] == "closed" and status not in {"Done", "Release"})):
            raise RuntimeError("project_lifecycle_issue_state_conflict")
        freshness_payload = {
            "issue_state": issue["state"],
            "issue_title": issue["title"],
            "issue_updated_at": issue["updated_at"],
        }
        freshness = hashlib.sha256(
            json.dumps(freshness_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        previous = next(
            (entry for entry in previous_ledger["entries"]
             if entry["canonical_issue_node_id"] == issue["node_id"]),
            None,
        )
        outcome = (
            "unchanged"
            if previous is not None
            and previous["project_item_id"] == item_id
            and previous["last_lifecycle"] == status
            and previous["issue_freshness_sha256"] == freshness
            else "observed"
        )
        stamp = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
        candidates.append(build_observation(
            canonical_issue_node_id=issue["node_id"],
            project_item_id=item_id,
            issue_freshness_sha256=freshness,
            lifecycle=status,
            schema_fingerprint=schema_fingerprint,
            last_synced_at=stamp,
            outcome=outcome,
        ))
    if len(candidates) != 1:
        raise RuntimeError("project_observation_count_out_of_bounds")
    return candidates[0]


def main() -> int:
    if os.environ.get("GITHUB_REPOSITORY") != "RelictSNG/Humshri-Build" or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise SystemExit("RUNNER_CONTEXT_UNTRUSTED")
    source_sha = required("EXPECTED_PRIVATE_SOURCE_SHA", maximum=40)
    expected_schema = required("EXPECTED_PROJECT_SCHEMA_FINGERPRINT", maximum=64)
    if not re.fullmatch(r"[0-9a-f]{40}", source_sha) or not _SHA256.fullmatch(expected_schema):
        raise SystemExit("PIN_INVALID")
    write_enabled = os.environ.get("ALLOW_LEDGER_WRITE") == "true"
    if os.environ.get("ALLOW_LEDGER_WRITE") not in {"true", "false"}:
        raise SystemExit("WRITE_GATE_INVALID")

    projects_token = required("HUMSHRI_PROJECTS_TOKEN")
    source_token = required("HUMSHRI_SOURCE_READ_TOKEN")
    project = ProjectsV2Client(projects_token).get_project("user", "RelictSNG", PROJECT_NUMBER)
    observed_schema = build_project_schema_fingerprint(project)
    if observed_schema != expected_schema:
        raise SystemExit("PROJECT_SCHEMA_CHANGED_AFTER_PREFLIGHT")
    items = ProjectsV2Client(projects_token).list_project_items(project["id"])
    if len(items) != 1:
        raise SystemExit("PROJECT_ITEM_COUNT_CHANGED_AFTER_PREFLIGHT")

    write_token = required("HUMSHRI_PRIVATE_WRITE_TOKEN")
    from tools.agent_runtime.project_reconciliation_store import (
        GitHubContentsProjectLedgerStore,
        ProjectLedgerCAS,
    )
    store = GitHubContentsProjectLedgerStore(write_token)
    ledger, ledger_sha = store.read()
    if ledger is None or ledger.get("schema_fingerprint") != observed_schema:
        raise SystemExit("PROJECT_LEDGER_MISSING_OR_SCHEMA_MISMATCH")
    entry = collect_observation(project, items, source_token, observed_schema, ledger)

    print("PROJECT_SCHEMA_FINGERPRINT=" + observed_schema)
    print("PROJECT_OBSERVATIONS_VALIDATED=1")
    print("PROJECT_LEDGER_PREVIOUS_ENTRY_COUNT=" + str(len(ledger["entries"])))
    print("PROJECT_LEDGER_WRITE_ENABLED=" + str(write_enabled).lower())
    if not write_enabled:
        print("PROJECT_LEDGER_WRITE=DRY_RUN")
        print("PROJECT_MUTATIONS=0")
        print("MODEL_REQUESTS=0")
        return 0

    result = ProjectLedgerCAS(store).upsert(entry)
    observed, observed_sha = store.read()
    if (
        observed is None
        or observed_sha is None
        or observed["schema_fingerprint"] != observed_schema
        or len(observed["entries"]) != 1
        or observed["entries"][0] != entry
    ):
        raise SystemExit("PROJECT_LEDGER_UPSERT_READBACK_MISMATCH")
    print("PROJECT_LEDGER_WRITE=" + ("UPDATED" if result.get("written") else "UNCHANGED"))
    print("PROJECT_LEDGER_ENTRY_COUNT=1")
    print("PROJECT_LEDGER_READBACK=PASS")
    print("PROJECT_MUTATIONS=0")
    print("MODEL_REQUESTS=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
