#!/usr/bin/env python3
"""Read-only, deterministic cross-repository drift audit for Humshri."""

from __future__ import annotations

import argparse
import base64
import json
import io
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

API_URL = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
PRIVATE_REPOSITORY = os.environ.get("HUMSHRI_PRIVATE_REPOSITORY", "RelictSNG/Humshri-GPT")
PUBLIC_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "RelictSNG/Humshri-Build")
BASELINE_REF = "ci/humshri-0045-baseline"
SHA40 = re.compile(r"^[0-9a-f]{40}$")


class AuditError(RuntimeError):
    """The audit could not obtain trustworthy evidence."""


def _api_json(repository: str, path: str, token: str) -> tuple[Any, dict[str, str]]:
    if not token:
        raise AuditError(f"missing read token for {repository}")
    request = urllib.request.Request(
        f"{API_URL}/repos/{repository}/{path.lstrip('/')}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Humshri-Repository-Guardian",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
            headers = {key.lower(): value for key, value in response.headers.items()}
            return payload, headers
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise AuditError(f"GitHub API read failed for {repository}/{path}: {type(error).__name__}") from error


def _read_file(repository: str, path: str, ref: str, token: str) -> str:
    encoded_path = urllib.parse.quote(path, safe="/")
    query = urllib.parse.urlencode({"ref": ref})
    payload, _ = _api_json(repository, f"contents/{encoded_path}?{query}", token)
    if not isinstance(payload, dict) or payload.get("encoding") != "base64":
        raise AuditError(f"unexpected GitHub content response for {repository}/{path}")
    try:
        return base64.b64decode(payload["content"], validate=False).decode("utf-8")
    except (KeyError, ValueError, UnicodeDecodeError) as error:
        raise AuditError(f"could not decode {repository}/{path}") from error


def _ref_sha(repository: str, ref: str, token: str) -> str:
    encoded_ref = urllib.parse.quote(ref, safe="/")
    payload, _ = _api_json(repository, f"git/ref/heads/{encoded_ref}", token)
    sha = payload.get("object", {}).get("sha") if isinstance(payload, dict) else None
    if not isinstance(sha, str) or not SHA40.fullmatch(sha):
        raise AuditError(f"invalid ref response for {repository}:{ref}")
    return sha


def _open_pr_count(repository: str, token: str) -> int:
    total = 0
    for page in range(1, 11):
        query = urllib.parse.urlencode({"state": "open", "per_page": 100, "page": page})
        # Pull requests are also Issues in GitHub's Issues API. This uses the
        # existing read-only Issues permission instead of requiring Pull requests: read.
        payload, _ = _api_json(repository, f"issues?{query}", token)
        if not isinstance(payload, list):
            raise AuditError(f"invalid open-Issue response for {repository}")
        total += sum(1 for item in payload if isinstance(item, dict) and "pull_request" in item)
        if len(payload) < 100:
            return total
    raise AuditError(f"open-PR inventory exceeded the 1,000-item safety bound for {repository}")


def _json_object(content: str, label: str) -> dict[str, Any]:
    try:
        value = json.loads(content)
    except json.JSONDecodeError as error:
        raise AuditError(f"{label} is not valid JSON") from error
    if not isinstance(value, dict):
        raise AuditError(f"{label} must contain a JSON object")
    return value


def _finding(code: str, detail: str, severity: str = "error") -> dict[str, str]:
    return {"code": code, "severity": severity, "detail": detail}


def extract_sync_shas(readme: str) -> tuple[str | None, str | None]:
    match = re.search(
        r"Current synchronization target[^\n]*?([0-9a-f]{40})[^\n]*?([0-9a-f]{40})",
        readme,
        re.IGNORECASE,
    )
    return (match.group(1), match.group(2)) if match else (None, None)


def _private_source_delta(source_sha: str, private_main: str, token: str) -> tuple[str, list[str]]:
    if not isinstance(source_sha, str) or not SHA40.fullmatch(source_sha):
        raise AuditError("approved private source pin is malformed")
    comparison, _ = _api_json(
        PRIVATE_REPOSITORY,
        f"compare/{urllib.parse.quote(source_sha, safe='')}...{urllib.parse.quote(private_main, safe='')}",
        token,
    )
    relation = comparison.get("status") if isinstance(comparison, dict) else None
    files = comparison.get("files") if isinstance(comparison, dict) else None
    if relation not in {"identical", "ahead", "behind", "diverged"}:
        raise AuditError("private source comparison returned an unknown relation")
    if not isinstance(files, list):
        raise AuditError("private source comparison omitted its changed-file inventory")
    if len(files) >= 300:
        raise AuditError("private source comparison reached GitHub's 300-file response limit")
    paths = []
    for item in files:
        path = item.get("filename") if isinstance(item, dict) else None
        if not isinstance(path, str) or not path:
            raise AuditError("private source comparison contains a malformed changed-file entry")
        paths.append(path)
    return relation, sorted(set(paths))



def _validation_attestation(validation_request: dict[str, Any], token: str, public_main_sha: str, now: datetime | None = None) -> dict[str, Any]:
    """Return exact-source evidence from a fresh successful metadata-only validation artifact."""
    expected_source = validation_request.get("expected_sha")
    expected_baseline = validation_request.get("application_baseline_sha")
    if (
        validation_request.get("source_ref") != "main"
        or not isinstance(expected_source, str) or not SHA40.fullmatch(expected_source)
        or not isinstance(expected_baseline, str) or not SHA40.fullmatch(expected_baseline)
    ):
        return {"valid": False}

    runs_payload, _ = _api_json(
        PUBLIC_REPOSITORY,
        "actions/workflows/private-control-plane-validation.yml/runs?"
        + urllib.parse.urlencode({"branch": "main", "head_sha": public_main_sha, "status": "success", "per_page": 20}),
        token,
    )
    runs = runs_payload.get("workflow_runs") if isinstance(runs_payload, dict) else None
    if not isinstance(runs, list):
        raise AuditError("control-plane validation workflow run list is malformed")
    current = now or datetime.now(timezone.utc)
    candidates = []
    for run in runs:
        if not isinstance(run, dict):
            continue
        if (
            run.get("path") != ".github/workflows/private-control-plane-validation.yml"
            or run.get("event") not in {"push", "schedule"}
            or run.get("status") != "completed"
            or run.get("conclusion") != "success"
            or run.get("head_branch") != "main"
            or run.get("head_sha") != public_main_sha
            or (run.get("repository") or {}).get("full_name") != PUBLIC_REPOSITORY
            or not isinstance(run.get("head_sha"), str)
            or not SHA40.fullmatch(run["head_sha"])
            or not isinstance(run.get("id"), int)
            or isinstance(run.get("id"), bool)
            or not isinstance(run.get("run_number"), int)
            or isinstance(run.get("run_number"), bool)
        ):
            continue
        try:
            created = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
        except (KeyError, AttributeError, ValueError):
            continue
        if created.tzinfo is None or created.utcoffset() is None:
            continue
        age = current - created
        if age < timedelta(minutes=-5) or age > timedelta(hours=48):
            continue
        candidates.append((created, run))
    candidates.sort(key=lambda item: item[0], reverse=True)

    for _created, run in candidates:
        artifacts_payload, _ = _api_json(
            PUBLIC_REPOSITORY,
            f"actions/runs/{run['id']}/artifacts?per_page=100",
            token,
        )
        artifacts = artifacts_payload.get("artifacts") if isinstance(artifacts_payload, dict) else None
        if not isinstance(artifacts, list):
            continue
        expected_name = f"Humshri-Control-Plane-Validation-{run['run_number']}"
        artifact = next((
            item for item in artifacts
            if isinstance(item, dict) and item.get("name") == expected_name and item.get("expired") is False
            and isinstance(item.get("id"), int)
        ), None)
        if artifact is None:
            continue

        request = urllib.request.Request(
            f"{API_URL}/repos/{PUBLIC_REPOSITORY}/actions/artifacts/{artifact['id']}/zip",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "User-Agent": "Humshri-Repository-Guardian",
            },
        )
        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, request, response, code, message, headers, new_url):
                return None

        no_redirect = urllib.request.build_opener(_NoRedirect())
        try:
            with no_redirect.open(request, timeout=25) as response:
                archive_bytes = response.read(5_000_001)
        except urllib.error.HTTPError as response:
            if response.code not in {301, 302, 303, 307, 308}:
                continue
            location = response.headers.get("Location")
            response.close()
            if not location or not location.startswith("https://"):
                continue
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(location, headers={"User-Agent": "Humshri-Repository-Guardian"}),
                    timeout=25,
                ) as download:
                    archive_bytes = download.read(5_000_001)
            except (urllib.error.URLError, TimeoutError):
                continue
        except (urllib.error.URLError, TimeoutError):
            continue
        if len(archive_bytes) > 5_000_000:
            continue
        try:
            with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
                info = archive.getinfo("CONTROL_PLANE_VALIDATION.json")
                if info.file_size > 1_000_000:
                    continue
                report = json.loads(archive.read(info).decode("utf-8"))
        except (KeyError, ValueError, UnicodeDecodeError, zipfile.BadZipFile):
            continue
        valid = (
            isinstance(report, dict)
            and report.get("result") == "success"
            and report.get("validation_stage") == "complete"
            and report.get("validator_status") == "passed"
            and report.get("workflow_validation") == "passed"
            and report.get("application_baseline_workflow_validation") == "passed"
            and report.get("task_registry_validation") == "passed"
            and report.get("workflow_commit") == run["head_sha"]
            and report.get("private_source_sha") == expected_source
            and report.get("application_baseline_sha") == expected_baseline
            and report.get("network") == "disabled"
            and report.get("secrets_mounted") is False
            and isinstance(report.get("test_count"), int)
            and not isinstance(report.get("test_count"), bool)
            and report["test_count"] >= 500
            and report.get("failed_tests") == []
        )
        if valid:
            return {
                "valid": True,
                "fresh": True,
                "private_source_sha": expected_source,
                "application_baseline_sha": expected_baseline,
                "workflow_commit": run["head_sha"],
                "run_id": run["id"],
            }
    return {"valid": False}


def evaluate_snapshot(
    *,
    private_main: str,
    public_main: str,
    baseline_head: str,
    pipeline_request: dict[str, Any],
    validation_request: dict[str, Any],
    project_state: dict[str, Any],
    public_readme: str,
    private_open_prs: int,
    private_source_relation: str | None = None,
    private_source_changed_paths: list[str] | None = None,
    validation_attestation: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    for label, value in (("private main", private_main), ("public main", public_main), ("application baseline", baseline_head)):
        if not isinstance(value, str) or not SHA40.fullmatch(value):
            raise AuditError(f"live {label} SHA is malformed")

    source_sha = pipeline_request.get("source_sha")
    if not isinstance(source_sha, str) or not SHA40.fullmatch(source_sha):
        findings.append(_finding("PIPELINE_SOURCE_PIN_INVALID", "agent pipeline source pin is not a valid commit SHA"))
    if private_source_relation not in {"identical", "ahead"}:
        findings.append(_finding("APPROVED_SOURCE_NOT_ANCESTOR", "approved execution source is not an ancestor of live private main"))
    else:
        allowed_post_validation_files = {
            "PROJECT_MEMORY/AGENT_AUTONOMY_STATUS.md",
            "PROJECT_MEMORY/NEXT_SESSION.md",
            "PROJECT_MEMORY/PLANNER_POST_READ_STRUCTURED_REPAIR_2026-12-28.md",
        }
        attestation = validation_attestation or {}
        exact_source_attestation = (
            attestation.get("valid") is True
            and attestation.get("fresh") is True
            and attestation.get("private_source_sha") == private_main
            and attestation.get("application_baseline_sha") == baseline_head
            and validation_request.get("source_ref") == "main"
            and validation_request.get("expected_sha") == private_main
            and validation_request.get("application_baseline_sha") == baseline_head
            and pipeline_request.get("application_baseline_sha") == baseline_head
        )
        if exact_source_attestation:
            allowed_post_validation_files |= {
                ".github/workflows/offline-agent-runtime-tests.yml",
                "tests/agent_runtime/test_run_infrastructure_planner.py",
                "tools/agent_runtime/run_infrastructure_planner.py",
                "tests/agent_runtime/test_run_issue_lease_renew.py",
                "tools/agent_runtime/run_issue_lease_renew.py",
            }
        changed_paths = private_source_changed_paths or []
        unexpected = sorted(set(changed_paths) - allowed_post_validation_files)
        if unexpected:
            findings.append(_finding(
                "PRIVATE_SOURCE_EXECUTION_DRIFT",
                "private main contains changes after the approved source pin outside the documentation-only continuity allowlist: "
                + ", ".join(unexpected),
            ))

    if pipeline_request.get("source_sha") != validation_request.get("expected_sha"):
        findings.append(_finding("SOURCE_VALIDATION_PIN_MISMATCH", "agent pipeline and control-plane validation use different private source SHAs"))

    for code, label, value in (
        ("PIPELINE_BASELINE_PIN_DRIFT", "agent pipeline", pipeline_request.get("application_baseline_sha")),
        ("VALIDATION_BASELINE_PIN_DRIFT", "control-plane validation", validation_request.get("application_baseline_sha")),
    ):
        if value != baseline_head:
            findings.append(_finding(code, f"{label} baseline pin does not match live {BASELINE_REF} {baseline_head}"))

    # README and status files describe the approved/validated synchronization
    # point, not an independently moving ref. Compare them with the exact pins
    # used by the public validation and agent pipeline.
    pipeline_source_sha = pipeline_request.get("source_sha")
    pipeline_baseline_sha = pipeline_request.get("application_baseline_sha")
    if pipeline_source_sha != validation_request.get("expected_sha"):
        findings.append(_finding("SOURCE_VALIDATION_PIN_MISMATCH", "agent pipeline and control-plane validation use different private source SHAs"))
    if pipeline_baseline_sha != validation_request.get("application_baseline_sha"):
        findings.append(_finding("BASELINE_VALIDATION_PIN_MISMATCH", "agent pipeline and control-plane validation use different application baseline SHAs"))

    readme_private_sha, readme_baseline_sha = extract_sync_shas(public_readme)
    if readme_private_sha is None or readme_baseline_sha is None:
        findings.append(_finding("PUBLIC_README_SYNC_PIN_MISSING", "public README has no parseable current synchronization target"))
    else:
        if readme_private_sha != pipeline_source_sha:
            findings.append(_finding("PUBLIC_README_PRIVATE_PIN_DRIFT", f"public README records {readme_private_sha}; approved pipeline source pin is {pipeline_source_sha}"))
        if readme_baseline_sha != pipeline_baseline_sha:
            findings.append(_finding("PUBLIC_README_BASELINE_PIN_DRIFT", f"public README records {readme_baseline_sha}; approved pipeline baseline pin is {pipeline_baseline_sha}"))

    # PROJECT_STATE.json explicitly declares itself a point-in-time snapshot.
    # Its refs, PR inventory and baseline metadata are historical observations;
    # comparing them with live refs creates false positives by design.
    try:
        observed = datetime.fromisoformat(str(project_state.get("observedAt")).replace("Z", "+00:00"))
        if observed.tzinfo is None or observed.utcoffset() is None:
            raise ValueError("timezone missing")
    except ValueError:
        findings.append(_finding("PROJECT_STATE_TIMESTAMP_INVALID", "PROJECT_STATE.json observedAt is not timezone-aware ISO-8601"))
    else:
        if (now or datetime.now(timezone.utc)) - observed > timedelta(hours=24):
            findings.append(_finding("PROJECT_STATE_SNAPSHOT_EXPIRED", f"point-in-time project-state snapshot is older than 24 hours (observedAt={observed.isoformat()}); refresh before decisions", severity="warning"))
    return findings


def run_audit() -> dict[str, Any]:
    public_token = os.environ.get("GITHUB_TOKEN", "")
    private_token = os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", "")
    if not private_token:
        raise AuditError("HUMSHRI_SOURCE_READ_TOKEN is not configured")

    # Capture immutable commit identities before reading any repository content.
    snapshot = {
        "private_main": _ref_sha(PRIVATE_REPOSITORY, "main", private_token),
        "public_main": _ref_sha(PUBLIC_REPOSITORY, "main", public_token),
        "application_baseline": _ref_sha(PRIVATE_REPOSITORY, BASELINE_REF, private_token),
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }
    private_main = snapshot["private_main"]
    public_main = snapshot["public_main"]
    baseline_head = snapshot["application_baseline"]

    # Every file read is pinned to the captured commit, never to a moving branch.
    pipeline_request = _json_object(_read_file(PUBLIC_REPOSITORY, "tools/ci/public-agent-pipeline-request.json", public_main, public_token), "public agent pipeline request")
    validation_request = _json_object(_read_file(PUBLIC_REPOSITORY, "tools/ci/control-plane-validation-request.json", public_main, public_token), "control-plane validation request")
    project_state = _json_object(_read_file(PRIVATE_REPOSITORY, "PROJECT_MEMORY/PROJECT_STATE.json", private_main, private_token), "private project-state snapshot")
    public_readme = _read_file(PUBLIC_REPOSITORY, "README.md", public_main, public_token)
    private_open_prs = _open_pr_count(PRIVATE_REPOSITORY, private_token)

    source_relation, source_changed_paths = _private_source_delta(
        pipeline_request.get("source_sha"), private_main, private_token
    )
    validation_attestation = _validation_attestation(validation_request, public_token, public_main)
    findings = evaluate_snapshot(
        private_main=private_main,
        public_main=public_main,
        baseline_head=baseline_head,
        pipeline_request=pipeline_request,
        validation_request=validation_request,
        project_state=project_state,
        public_readme=public_readme,
        private_open_prs=private_open_prs,
        private_source_relation=source_relation,
        private_source_changed_paths=source_changed_paths,
        validation_attestation=validation_attestation,
    )

    # Reject a report if any branch moved while evidence was being collected.
    final_refs = {
        "private_main": _ref_sha(PRIVATE_REPOSITORY, "main", private_token),
        "public_main": _ref_sha(PUBLIC_REPOSITORY, "main", public_token),
        "application_baseline": _ref_sha(PRIVATE_REPOSITORY, BASELINE_REF, private_token),
    }
    superseded = any(final_refs[key] != snapshot[key] for key in final_refs)
    snapshot["verified_at"] = datetime.now(timezone.utc).isoformat()
    snapshot["final_refs"] = final_refs
    if superseded:
        changed = [key for key in final_refs if final_refs[key] != snapshot[key]]
        findings.append(_finding(
            "SNAPSHOT_SUPERSEDED",
            "one or more repository refs moved during the audit; captured evidence is not published as a current snapshot: " + ", ".join(changed),
        ))

    result = (
        "snapshot_superseded" if superseded
        else ("drift_detected" if any(item["severity"] == "error" for item in findings)
              else ("warnings" if findings else "clean"))
    )
    return {
        "schema_version": 1,
        "kind": "humshri_repository_guardian_report",
        "observed_at": snapshot["verified_at"],
        "snapshot": snapshot,
        "repositories": {
            "private": {"name": PRIVATE_REPOSITORY, "main": private_main, "approved_source": pipeline_request.get("source_sha"), "source_relation": source_relation, "post_pin_changed_paths": source_changed_paths, "validation_attestation": validation_attestation, "application_baseline": baseline_head, "open_prs": private_open_prs},
            "public": {"name": PUBLIC_REPOSITORY, "main": public_main},
        },
        "findings": findings,
        "result": result,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run_audit()
    except AuditError as error:
        report = {
            "schema_version": 1,
            "kind": "humshri_repository_guardian_report",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "result": "audit_incomplete",
            "audit_error": str(error),
            "findings": [{"code": "AUDIT_INCOMPLETE", "severity": "error", "detail": str(error)}],
        }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["# Humshri Repository Guardian", "", f"**Result:** {report['result']}", f"**Observed:** {report['observed_at']}", ""]
    for key in ("private", "public"):
        item = report.get("repositories", {}).get(key)
        if item:
            lines.append(f"- **{item['name']}** main: `{item['main']}`")
            if key == "private":
                lines.append(f"  - Application baseline: `{item['application_baseline']}`; open PRs: {item['open_prs']}")
    snapshot = report.get("snapshot")
    if isinstance(snapshot, dict):
        lines.extend([
            "",
            "## Immutable snapshot",
            f"- Captured: `{snapshot.get('captured_at', 'unknown')}`; verified: `{snapshot.get('verified_at', 'unknown')}`",
            f"- Captured private main: `{snapshot.get('private_main', 'unknown')}`",
            f"- Captured public main: `{snapshot.get('public_main', 'unknown')}`",
            f"- Captured application baseline: `{snapshot.get('application_baseline', 'unknown')}`",
        ])
        final_refs = snapshot.get("final_refs")
        if isinstance(final_refs, dict):
            for key in ("private_main", "public_main", "application_baseline"):
                lines.append(f"- Final {key}: `{final_refs.get(key, 'unknown')}`")
    lines.extend(["", "## Findings", ""])
    findings = report.get("findings", [])
    if not findings:
        lines.append("No drift detected.")
    else:
        lines.extend(f"- **{item['severity']} — {item['code']}**: {item['detail']}" for item in findings)
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if any(item.get("severity") == "error" for item in report.get("findings", [])) or report["result"] in {"audit_incomplete", "snapshot_superseded"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
