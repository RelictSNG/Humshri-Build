"""Reconcile a verified full Project snapshot into the private CAS ledger.

This trusted-runner operation changes only the private observation ledger. It
never changes Project cards, Issues, task registries, leases, or app source.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.projects_v2 import ProjectsV2Client, parse_source_issue_pointer
from tools.project_dispatcher_preflight import PROJECT_NUMBER, PROJECT_OWNER, PROJECT_TITLE
from tools.project_schema_fingerprint import build_project_schema_fingerprint

SOURCE_REPOSITORY = "RelictSNG/Humshri-GPT"
_LIFECYCLES = {"Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_OPAQUE = re.compile(r"^[A-Za-z0-9_+/=-]{1,256}$")


class ReconcileError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _read_issue(token: str, number: int) -> dict[str, str]:
    url = f"https://api.github.com/repos/{SOURCE_REPOSITORY}/issues/{number}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Humshri-ProjectLedger-Reconciler",
        },
        method="GET",
    )
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with client.open(request, timeout=15) as response:
            raw = response.read(128_001)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
        raise ReconcileError("source_issue_read_unavailable") from None
    if len(raw) > 128_000:
        raise ReconcileError("source_issue_response_oversized")
    try:
        issue = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise ReconcileError("source_issue_response_invalid") from None
    if (
        not isinstance(issue, dict)
        or issue.get("number") != number
        or issue.get("pull_request") is not None
        or issue.get("state") not in {"open", "closed"}
        or not isinstance(issue.get("node_id"), str)
        or not _OPAQUE.fullmatch(issue["node_id"])
        or not isinstance(issue.get("title"), str)
        or not 1 <= len(issue["title"]) <= 256
        or not isinstance(issue.get("updated_at"), str)
        or not 1 <= len(issue["updated_at"]) <= 64
    ):
        raise ReconcileError("source_issue_identity_invalid")
    freshness = hashlib.sha256(json.dumps({
        "issue_state": issue["state"],
        "issue_title": issue["title"],
        "issue_updated_at": issue["updated_at"],
    }, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return {
        "state": issue["state"],
        "node_id": issue["node_id"],
        "issue_title_sha256": _sha(issue["title"]),
        "issue_updated_at_sha256": _sha(issue["updated_at"]),
        "issue_freshness_sha256": freshness,
    }


def build_reconciliation_plan(
    project: dict[str, Any],
    items: list[dict[str, Any]],
    issue_reader,
    project_report: dict[str, Any],
    schema_fingerprint: str,
    timestamp: str,
    ledger_module,
) -> list[dict[str, str]]:
    """Build entries only when the complete raw snapshot matches preflight hashes."""
    if (
        not isinstance(project, dict)
        or project.get("title") != PROJECT_TITLE
        or project.get("closed") is not False
        or project.get("public") is not False
        or project.get("viewerCanUpdate") is not True
    ):
        raise ReconcileError("project_identity_or_write_access_invalid")
    if not isinstance(schema_fingerprint, str) or not _SHA256.fullmatch(schema_fingerprint):
        raise ReconcileError("project_schema_fingerprint_invalid")
    try:
        current_schema_fingerprint = build_project_schema_fingerprint(project)
    except ValueError:
        raise ReconcileError("current_project_schema_invalid") from None
    if current_schema_fingerprint != schema_fingerprint:
        raise ReconcileError("current_project_schema_changed_since_preflight")
    if (
        not isinstance(project_report, dict)
        or project_report.get("result") != "read_only_preflight_complete"
        or project_report.get("project_schema_fingerprint") != schema_fingerprint
        or project_report.get("lifecycle_reconciliation") != "complete"
        or project_report.get("project_private") is not True
        or project_report.get("lifecycle_schema") != "valid"
        or project_report.get("execution_authorized") is not False
    ):
        raise ReconcileError("project_preflight_report_invalid")
    blocking_counts = (
        "malformed_draft_count", "duplicate_project_pointer_count",
        "duplicate_ready_pointer_count", "missing_lifecycle_count",
        "invalid_lifecycle_count", "source_issue_unavailable_count",
        "ready_closed_issue_count", "ready_unavailable_issue_count",
        "ready_registry_blocked_count", "ready_manifest_blocked_count",
        "ready_issue_identity_blocked_count", "closed_issue_not_done_count",
        "open_issue_marked_done_count", "lifecycle_conflict_count",
    )
    blocked = []
    for key in blocking_counts:
        value = project_report.get(key)
        if type(value) is not int or value != 0:
            safe_value = str(value) if type(value) is int else "invalid"
            blocked.append(key.replace("_count", "") + "_" + safe_value)
    if blocked:
        registry_fingerprints = project_report.get("ready_registry_blocked_issue_fingerprints", [])
        manifest_fingerprints = project_report.get("ready_manifest_blocked_issue_fingerprints", [])
        if (
            not isinstance(registry_fingerprints, list)
            or len(registry_fingerprints) > 100
            or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{12}", value) for value in registry_fingerprints)
            or not isinstance(manifest_fingerprints, list)
            or len(manifest_fingerprints) > 100
            or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{12}", value) for value in manifest_fingerprints)
        ):
            raise ReconcileError("project_snapshot_blocked_diagnostics_invalid")
        suffix = ""
        if registry_fingerprints:
            suffix += "_ready_registry_fp_" + "_".join(sorted(set(registry_fingerprints)))
        if manifest_fingerprints:
            suffix += "_ready_manifest_fp_" + "_".join(sorted(set(manifest_fingerprints)))
        raise ReconcileError("project_snapshot_blocked_" + "_".join(blocked)[:220] + suffix[:120])
    registry_count = project_report.get("registry_eligible_task_count")
    if (
        type(registry_count) is not int or registry_count < 1
        or project_report.get("ready_registry_candidate_count") != registry_count
        or project_report.get("ready_manifest_validated_count") != registry_count
        or project_report.get("ready_issue_identity_validated_count") != registry_count
    ):
        raise ReconcileError("registry_task_readiness_not_fully_validated")

    observations = project_report.get("ledger_observations")
    if not isinstance(observations, list) or len(observations) > 5000:
        raise ReconcileError("project_observation_set_invalid")
    if type(project_report.get("canonical_pointer_card_count")) is not int:
        raise ReconcileError("project_pointer_card_count_invalid")
    if not isinstance(items, list) or len(items) > 10000:
        raise ReconcileError("project_item_snapshot_invalid")
    expected = {}
    for observation in observations:
        if not isinstance(observation, dict):
            raise ReconcileError("project_observation_invalid")
        number = observation.get("issue_number")
        if type(number) is not int or number < 1 or number in expected:
            raise ReconcileError("project_observation_identity_invalid")
        expected[number] = observation

    rows = []
    pointer_counts = {}
    for item in items:
        content = item.get("content") if isinstance(item, dict) else None
        if not isinstance(content, dict) or content.get("__typename") != "DraftIssue":
            continue
        pointer = parse_source_issue_pointer(content.get("body"))
        if pointer is None:
            raise ReconcileError("project_pointer_malformed")
        match = re.fullmatch(r"RelictSNG/Humshri-GPT#([1-9][0-9]{0,8})", pointer)
        if not match:
            raise ReconcileError("project_pointer_noncanonical")
        number = int(match.group(1))
        pointer_counts[number] = pointer_counts.get(number, 0) + 1
        field_values = ((item.get("fieldValues") or {}).get("nodes") or [])
        lifecycle = next((value.get("name") for value in field_values
            if isinstance(value, dict)
            and (value.get("field") or {}).get("name") == "Lifecycle"), None)
        item_id = item.get("id")
        if not isinstance(item_id, str) or not _OPAQUE.fullmatch(item_id):
            raise ReconcileError("project_item_identity_invalid")
        if lifecycle not in _LIFECYCLES:
            raise ReconcileError("project_lifecycle_invalid")
        rows.append((number, item_id, lifecycle))

    if len(rows) != len(observations) or set(number for number, _, _ in rows) != set(expected):
        raise ReconcileError("project_snapshot_observation_set_mismatch")
    if any(count != 1 for count in pointer_counts.values()):
        raise ReconcileError("project_duplicate_pointer")
    if project_report.get("canonical_pointer_card_count") != len(rows):
        raise ReconcileError("project_snapshot_card_count_mismatch")

    entries = []
    seen_issue_ids = set()
    seen_item_ids = set()
    for number, item_id, lifecycle in rows:
        issue = issue_reader(number)
        observation = expected[number]
        item_hash = _sha(item_id)
        if (
            issue.get("state") not in {"open", "closed"}
            or _sha(issue["node_id"]) != observation.get("canonical_issue_node_id_sha256")
            or item_hash != observation.get("project_item_id_sha256")
            or issue["issue_freshness_sha256"] != observation.get("issue_freshness_sha256")
            or lifecycle != observation.get("lifecycle")
        ):
            raise ReconcileError("raw_project_observation_does_not_match_preflight")
        if issue["node_id"] in seen_issue_ids or item_id in seen_item_ids:
            raise ReconcileError("project_identity_collision")
        seen_issue_ids.add(issue["node_id"])
        seen_item_ids.add(item_id)
        entries.append(ledger_module.build_observation(
            canonical_issue_node_id=issue["node_id"],
            project_item_id=item_id,
            issue_freshness_sha256=issue["issue_freshness_sha256"],
            lifecycle=lifecycle,
            schema_fingerprint=schema_fingerprint,
            last_synced_at=timestamp,
            outcome="observed",
        ))
    return entries


def build_exact_ledger_snapshot(
    current: dict[str, Any],
    expected_entries: list[dict[str, str]],
    project_item_ids: set[str],
    schema_fingerprint: str,
    validate_project_ledger,
) -> dict[str, Any]:
    """Mirror one complete verified Project snapshot; rebind only absent old item IDs."""
    try:
        current = validate_project_ledger(current)
    except Exception:
        raise ReconcileError("stored_project_ledger_invalid") from None
    if current.get("schema_fingerprint") != schema_fingerprint:
        raise ReconcileError("stored_project_ledger_schema_mismatch")
    expected_by_issue = {entry["canonical_issue_node_id"]: entry for entry in expected_entries}
    if len(expected_by_issue) != len(expected_entries):
        raise ReconcileError("expected_project_issue_identity_collision")
    expected_by_item = {entry["project_item_id"]: entry for entry in expected_entries}
    if len(expected_by_item) != len(expected_entries):
        raise ReconcileError("expected_project_item_identity_collision")
    existing_by_issue = {entry["canonical_issue_node_id"]: entry for entry in current["entries"]}
    existing_by_item = {entry["project_item_id"]: entry for entry in current["entries"]}
    if len(existing_by_issue) != len(current["entries"]) or len(existing_by_item) != len(current["entries"]):
        raise ReconcileError("stored_project_ledger_identity_collision")

    for issue_id, new_entry in list(expected_by_issue.items()):
        previous = existing_by_issue.get(issue_id)
        if previous is not None and previous["project_item_id"] != new_entry["project_item_id"]:
            if previous["project_item_id"] in project_item_ids:
                raise ReconcileError("old_project_item_identity_still_present")
        elif (
            previous is not None
            and previous["project_item_id"] == new_entry["project_item_id"]
            and previous["idempotency_key"] == new_entry["idempotency_key"]
            and previous["issue_freshness_sha256"] == new_entry["issue_freshness_sha256"]
            and previous["last_lifecycle"] == new_entry["last_lifecycle"]
            and previous["outcome"] in {"observed", "unchanged"}
        ):
            stable = dict(new_entry)
            stable["last_synced_at"] = previous["last_synced_at"]
            stable["outcome"] = "unchanged"
            expected_by_issue[issue_id] = stable
        item_owner = existing_by_item.get(new_entry["project_item_id"])
        if item_owner is not None and item_owner["canonical_issue_node_id"] != issue_id:
            raise ReconcileError("project_item_identity_remap_rejected")

    for issue_id, previous in existing_by_issue.items():
        if issue_id not in expected_by_issue and previous["project_item_id"] in project_item_ids:
            raise ReconcileError("stale_ledger_item_still_present_in_project")

    proposed = {
        "schema_version": current["schema_version"],
        "repository": current["repository"],
        "project_number": current["project_number"],
        "schema_fingerprint": schema_fingerprint,
        "entries": [expected_by_issue[key] for key in sorted(expected_by_issue)],
    }
    try:
        return validate_project_ledger(proposed)
    except Exception:
        raise ReconcileError("proposed_project_ledger_invalid") from None


def _cas_exact_snapshot(store, expected_entries, project_item_ids, schema_fingerprint, validate_project_ledger):
    """Bounded CAS replacement with exact readback; no blind retries after ambiguity."""
    for _attempt in range(4):
        current, current_sha = store.read()
        if current is None:
            raise ReconcileError("private_project_ledger_missing")
        proposed = build_exact_ledger_snapshot(
            current, expected_entries, project_item_ids, schema_fingerprint, validate_project_ledger,
        )
        if proposed == current:
            return proposed
        try:
            written, new_sha = store.compare_and_swap(current_sha, proposed)
        except Exception:
            observed, _observed_sha = store.read()
            if observed == proposed:
                return observed
            raise ReconcileError("private_project_ledger_cas_ambiguous") from None
        if not written:
            continue
        observed, observed_sha = store.read()
        if observed != proposed or observed_sha != new_sha:
            raise ReconcileError("private_project_ledger_cas_readback_mismatch")
        return observed
    raise ReconcileError("private_project_ledger_cas_conflict_limit")


def reconcile(
    projects_token: str,
    source_read_token: str,
    private_write_token: str,
    project_report: dict[str, Any],
    private_source_path: str,
    *,
    client=None,
    issue_reader=None,
    store=None,
    clock=None,
) -> dict[str, Any]:
    source_path = Path(private_source_path).resolve()
    if not source_path.is_dir():
        raise ReconcileError("private_source_checkout_missing")
    sys.path.insert(0, str(source_path))
    import importlib
    importlib.invalidate_caches()
    try:
        from tools.agent_runtime.project_reconciliation_ledger import build_observation, validate_project_ledger
        from tools.agent_runtime.project_reconciliation_store import (
            GitHubContentsProjectLedgerStore, ProjectLedgerCAS,
        )
    except (ImportError, OSError):
        raise ReconcileError("pinned_private_ledger_module_unavailable") from None

    project_client = client or ProjectsV2Client(projects_token)
    project = project_client.get_project("user", PROJECT_OWNER, PROJECT_NUMBER)
    items = project_client.list_project_items(project["id"])
    reader = issue_reader or (lambda number: _read_issue(source_read_token, number))
    timestamp = (clock or (lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))()
    schema_fingerprint = project_report.get("project_schema_fingerprint")
    entries = build_reconciliation_plan(
        project, items, reader, project_report, schema_fingerprint, timestamp,
        type("LedgerModule", (), {"build_observation": build_observation}),
    )
    ledger_store = store or GitHubContentsProjectLedgerStore(private_write_token)
    cas = ProjectLedgerCAS(ledger_store)
    current, _current_sha = ledger_store.read()
    if current is None:
        cas.initialize(schema_fingerprint)
    project_item_ids = {
        item["id"] for item in items
        if isinstance(item, dict) and isinstance(item.get("id"), str) and _OPAQUE.fullmatch(item["id"])
    }
    verified = _cas_exact_snapshot(
        ledger_store, entries, project_item_ids, schema_fingerprint, validate_project_ledger,
    )
    validated = validate_project_ledger(verified)
    return {
        "result": "private_project_ledger_reconciled",
        "observation_count": len(entries),
        "ledger_entry_count": len(validated["entries"]),
        "execution_authorized": False,
    }


def main() -> int:
    required = (
        "HUMSHRI_PROJECTS_TOKEN", "HUMSHRI_SOURCE_READ_TOKEN",
        "HUMSHRI_PRIVATE_WRITE_TOKEN", "HUMSHRI_PROJECT_PREFLIGHT_REPORT_PATH",
        "HUMSHRI_PRIVATE_SOURCE_PATH",
    )
    env = {name: os.environ.get(name, "") for name in required}
    if any(not value or len(value) > 4096 or "\n" in value or "\r" in value for value in env.values()):
        print(json.dumps({"result": "blocked", "reason": "reconcile_input_missing_or_invalid", "execution_authorized": False}))
        return 2
    try:
        report = json.loads(Path(env["HUMSHRI_PROJECT_PREFLIGHT_REPORT_PATH"]).read_text(encoding="utf-8"))
        result = reconcile(
            env["HUMSHRI_PROJECTS_TOKEN"], env["HUMSHRI_SOURCE_READ_TOKEN"],
            env["HUMSHRI_PRIVATE_WRITE_TOKEN"], report, env["HUMSHRI_PRIVATE_SOURCE_PATH"],
        )
    except ReconcileError as exc:
        print(json.dumps({"result": "blocked", "reason": exc.code, "execution_authorized": False}, sort_keys=True))
        return 2
    except (OSError, ValueError, KeyError, TypeError):
        print(json.dumps({"result": "blocked", "reason": "project_ledger_reconciliation_invalid_input", "execution_authorized": False}, sort_keys=True))
        return 2
    except Exception:
        print(json.dumps({"result": "blocked", "reason": "private_ledger_cas_or_api_error", "execution_authorized": False}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
