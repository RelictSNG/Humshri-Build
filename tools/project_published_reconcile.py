"""Synchronize an attested draft's Project card, never the product or lease.

The workflow is independently triggered and explicitly arms observation or
Project/ledger write. A successful pipeline, validated PR_OPEN lease, exact
draft identity/evidence and unchanged open Issue are required before a Ready
card is moved to Testing. No other lifecycle state is overwritten.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from tools.projects_v2 import ProjectsV2Client, parse_source_issue_pointer
from tools.project_schema_fingerprint import build_project_schema_fingerprint
from tools.ci.agent_request import validate_request

PRIVATE = "RelictSNG/Humshri-GPT"
PUBLIC = "RelictSNG/Humshri-Build"
PIPELINE_PATH = ".github/workflows/public-agent-pipeline.yml"
PIPELINE_NAME = "Humshri private agent pipeline (single-runner, no private artifacts)"
PIPELINE_ID = 469439580
_SHA40 = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class ReconcileBlocked(RuntimeError):
    """Fixed safe diagnostic, never raw responses."""


def check(condition, code):
    if not condition:
        raise ReconcileBlocked(code)


def validate_publication(lease, task, run, pr, issue, request):
    """Check publication identities (the caller also validates lease schema and workflow blob)."""
    n = task.get("issue_number")
    ident = lease.get("task_identity") or {}
    check(type(n) is int and n > 0 and lease.get("issue_number") == n
          and lease.get("repository") == PRIVATE and lease.get("phase") == "PR_OPEN"
          and ident.get("issue_number") == n and ident.get("task_id") == task.get("task_id"),
          "lease_or_task_identity_mismatch")
    check(ident.get("source_commit_sha") == request.get("source_sha")
          and ident.get("baseline_ref") == request.get("application_baseline_ref")
          and ident.get("baseline_commit_sha") == request.get("application_baseline_sha"),
          "publication_request_pin_mismatch")
    check(type(run.get("id")) is int and str(run["id"]) == lease.get("run_id")
          and type(run.get("run_attempt")) is int and run["run_attempt"] == lease.get("run_attempt")
          and run.get("workflow_id") == PIPELINE_ID and run.get("path") == PIPELINE_PATH
          and run.get("name") == PIPELINE_NAME and run.get("head_branch") == "main"
          and run.get("event") in {"push", "schedule", "workflow_dispatch"}
          and run.get("status") == "completed" and run.get("conclusion") == "success"
          and (run.get("repository") or {}).get("full_name") == PUBLIC
          and (run.get("head_repository") or {}).get("full_name") == PUBLIC
          and isinstance(run.get("head_sha"), str) and _SHA40.fullmatch(run["head_sha"]),
          "pipeline_completion_not_verified")
    check(issue.get("number") == n and issue.get("state") == "open"
          and issue.get("pull_request") is None and issue.get("title") == task.get("title")
          and issue.get("updated_at") == ident.get("issue_updated_at"),
          "canonical_issue_changed")
    head, base = pr.get("head") or {}, pr.get("base") or {}
    pnum = lease.get("pr_number")
    check(type(pnum) is int and pnum > 0 and pr.get("number") == pnum
          and pr.get("html_url") == lease.get("pr_url") == f"https://github.com/{PRIVATE}/pull/{pnum}"
          and pr.get("state") == "open" and pr.get("draft") is True and pr.get("merged") is False
          and (head.get("repo") or {}).get("full_name") == PRIVATE
          and isinstance(head.get("sha"), str) and _SHA40.fullmatch(head["sha"])
          and head["sha"] == lease.get("pr_head_sha")
          and (base.get("repo") or {}).get("full_name") == PRIVATE
          and base.get("sha") == ident.get("baseline_commit_sha")
          and base.get("ref") == ident.get("baseline_ref"), "draft_pr_identity_mismatch")
    body = pr.get("body")
    check(isinstance(body, str) and len(body) <= 128_000, "draft_pr_body_invalid")
    markers = {
        "agent-fingerprint": lease.get("task_fingerprint"),
        "task-id": ident.get("task_id"),
        "registry-sha": ident.get("registry_blob_sha"),
        "base-sha": ident.get("baseline_commit_sha"),
        "base-ref": ident.get("baseline_ref"),
        "patch-sha256": lease.get("patch_sha256"),
        "test-evidence-sha256": lease.get("test_evidence_sha256"),
        "review-evidence-sha256": lease.get("review_evidence_sha256"),
    }
    for tag, value in markers.items():
        if "sha256" in tag or tag == "agent-fingerprint":
            check(isinstance(value, str) and _SHA256.fullmatch(value), "invalid_evidence_digest")
        check(isinstance(value, str) and re.findall(
            r"<!-- humshri-" + re.escape(tag) + r": ([^\r\n]+?) -->", body
        ) == [value], "draft_pr_evidence_marker_mismatch")
    return n


def observe_card(client, number, schema_fingerprint):
    """Read exact card and schema; never expose GraphQL IDs in stdout."""
    project = client.get_project("user", "RelictSNG", 1)
    check(build_project_schema_fingerprint(project) == schema_fingerprint
          and project.get("viewerCanUpdate") is True, "project_schema_or_access_changed")
    fields = project["fields"]["nodes"]
    lifecycle = next(f for f in fields if f.get("name") == "Lifecycle")
    options = {o["id"]: o["name"] for o in lifecycle["options"]}
    testing = next(k for k, v in options.items() if v == "Testing")
    items = client.list_project_items(project["id"])
    matches = []
    for item in items:
        content = item.get("content") if isinstance(item, dict) else None
        if isinstance(content, dict) and content.get("__typename") == "DraftIssue" and (
            parse_source_issue_pointer(content.get("body")) == f"{PRIVATE}#{number}"
        ):
            matches.append(item)
    check(len(matches) == 1, "project_card_not_unique")
    item = matches[0]
    values = ((item.get("fieldValues") or {}).get("nodes") or [])
    values = [v for v in values if isinstance(v, dict)
              and (v.get("field") or {}).get("id") == lifecycle["id"]]
    check(len(values) == 1 and values[0].get("optionId") in options
          and options[values[0]["optionId"]] == values[0].get("name"), "project_lifecycle_invalid")
    check(isinstance(item.get("id"), str) and bool(item["id"]), "project_item_identity_invalid")
    return project, item["id"], lifecycle["id"], testing, values[0]["name"]


def reconcile_testing(client, number, schema_fingerprint, *, apply, verify_fresh):
    project, item, field, testing, status = observe_card(client, number, schema_fingerprint)
    check(status not in {"Done", "Release"}, "open_draft_marked_done_or_release")
    if status == "Testing":
        return "already_testing"
    if status != "Ready":
        return "preserved_non_ready"
    if not apply:
        return "would_move_ready_to_testing"
    check(verify_fresh() == number, "fresh_publication_evidence_changed")
    current = observe_card(client, number, schema_fingerprint)
    check(current[0]["id"] == project["id"] and current[1:4] == (item, field, testing),
          "project_card_identity_changed")
    check(current[4] not in {"Done", "Release"}, "open_draft_marked_done_or_release")
    if current[4] == "Testing":
        return "already_testing"
    if current[4] != "Ready":
        return "preserved_non_ready"
    client.set_single_select(project["id"], item, field, testing, project_schema=current[0])
    observed = observe_card(client, number, schema_fingerprint)
    check(observed[0]["id"] == project["id"] and observed[1] == item
          and observed[4] == "Testing", "project_lifecycle_readback_mismatch")
    return "moved_ready_to_testing"


def main():
    # Lazy imports: the exact reviewed private runtime is mounted read-only by CI.
    from tools.agent_protocol.github_http import fetch_github_get
    from tools.agent_runtime.lease_v2_manager import GitHubContentsLeaseStoreV2
    from tools.agent_runtime.lease_record_v2 import validate_lease_v2_record
    from tools.agent_runtime.task_registry import (
        eligible_tasks, fetch_task_registry, fetch_baseline_commit_sha,
    )
    from tools.agent_runtime.run_lease_v2_workflow_finalizer import (
        _json_response, _verify_pipeline_definition, _build_request,
    )
    from tools.agent_runtime.project_reconciliation_store import (
        GitHubContentsProjectLedgerStore, ProjectLedgerCAS,
    )
    from tools.ci.reconcile_private_project_ledger import build_observation
    import hashlib
    check(os.environ.get("GITHUB_REPOSITORY") == PUBLIC
          and os.environ.get("GITHUB_REF") == "refs/heads/main"
          and os.environ.get("GITHUB_EVENT_NAME") == "push", "runner_context_untrusted")
    req = json.loads(Path("tools/ci/public-agent-pipeline-request.json").read_text())
    validate_request(req)
    check(req["source_sha"] == os.environ.get("EXPECTED_PRIVATE_SOURCE_SHA"), "source_pin_mismatch")
    schema = os.environ.get("EXPECTED_PROJECT_SCHEMA_FINGERPRINT", "")
    check(bool(_SHA256.fullmatch(schema)), "schema_pin_invalid")
    check(os.environ.get("ALLOW_PROJECT_WRITE") in {"true", "false"}, "write_gate_invalid")
    apply = os.environ["ALLOW_PROJECT_WRITE"] == "true"
    source_token, pr_token, build_token, project_token = (
        os.environ.get(k, "") for k in ("HUMSHRI_SOURCE_READ_TOKEN", "HUMSHRI_PRIVATE_WRITE_TOKEN",
                                        "BUILD_READ_TOKEN", "HUMSHRI_PROJECTS_TOKEN")
    )
    check(all((source_token, pr_token, build_token, project_token)), "required_credentials_missing")
    check(fetch_baseline_commit_sha(fetch_github_get, source_token) == req["application_baseline_sha"],
          "current_baseline_changed")
    registry, registry_sha = fetch_task_registry(fetch_github_get, source_token,
                                                 content_ref=req["application_baseline_sha"])
    tasks = eligible_tasks(registry)
    leases = GitHubContentsLeaseStoreV2(source_token)
    projects = ProjectsV2Client(project_token)
    counters = {"eligible":len(tasks), "published_drafts":0, "would_move":0, "moved":0,
                "already_testing":0, "preserved_non_ready":0, "ledger_writes":0}
    for task in tasks:
        number = task["issue_number"]
        lease, blob = leases.read(number)
        if lease is None or lease.get("phase") != "PR_OPEN":
            continue
        counters["published_drafts"] += 1

        def fresh():
            current, current_blob = leases.read(number)
            check(current_blob == blob and current == lease, "lease_changed_since_observation")
            verified = validate_lease_v2_record(current, issue_number=number)
            check(verified["task_identity"]["registry_blob_sha"] == registry_sha,
                  "registry_blob_mismatch")
            check(fetch_baseline_commit_sha(fetch_github_get, source_token) == req["application_baseline_sha"],
                  "current_baseline_changed")
            run = _json_response(fetch_github_get, f"/repos/{PUBLIC}/actions/runs/{verified['run_id']}", build_token)
            build_sha = run.get("head_sha")
            check(isinstance(build_sha, str) and bool(_SHA40.fullmatch(build_sha)), "run_head_invalid")
            _verify_pipeline_definition(fetch_github_get, build_token, build_sha=build_sha)
            original = _build_request(fetch_github_get, build_token, build_sha=build_sha)
            check(original == req and original.get("execute") is True, "historical_pipeline_request_changed")
            pr = _json_response(fetch_github_get, f"/repos/{PRIVATE}/pulls/{verified['pr_number']}", pr_token)
            issue = _json_response(fetch_github_get, f"/repos/{PRIVATE}/issues/{number}", source_token)
            validate_publication(verified, task, run, pr, issue, req)
            return issue

        issue = fresh()
        result = reconcile_testing(projects, number, schema, apply=apply, verify_fresh=lambda: fresh()["number"])
        key = {"would_move_ready_to_testing":"would_move", "moved_ready_to_testing":"moved",
               "already_testing":"already_testing", "preserved_non_ready":"preserved_non_ready"}[result]
        counters[key] += 1
        if apply and result in {"moved_ready_to_testing", "already_testing"}:
            issue = fresh()
            current = observe_card(projects, number, schema)
            check(current[4] == "Testing", "project_changed_before_ledger")
            freshness = hashlib.sha256(json.dumps({"issue_state":issue["state"], "issue_title":issue["title"],
                "issue_updated_at":issue["updated_at"]}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            store = GitHubContentsProjectLedgerStore(pr_token)
            ledger, _ = store.read()
            check(ledger is not None and ledger.get("schema_fingerprint") == schema, "ledger_schema_changed")
            previous = next((e for e in ledger["entries"] if e["canonical_issue_node_id"] == issue["node_id"]), None)
            if previous and previous["project_item_id"] == current[1] and previous["last_lifecycle"] == "Testing" and previous["issue_freshness_sha256"] == freshness:
                continue
            entry = build_observation(canonical_issue_node_id=issue["node_id"], project_item_id=current[1],
                issue_freshness_sha256=freshness, lifecycle="Testing", schema_fingerprint=schema,
                last_synced_at=datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z"))
            if ProjectLedgerCAS(store).upsert(entry).get("written"):
                counters["ledger_writes"] += 1
    print(json.dumps({"result":"verified","mode":"apply" if apply else "observe",**counters},sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ReconcileBlocked as exc:
        print(json.dumps({"result":"blocked","reason":str(exc)},sort_keys=True))
        raise SystemExit(2) from None
    except Exception as exc:
        print(json.dumps({"result":"blocked","reason":"bounded_transport_or_contract_error",
                          "error_type":type(exc).__name__},sort_keys=True))
        raise SystemExit(2) from None
