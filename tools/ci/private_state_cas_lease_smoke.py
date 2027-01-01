"""One-shot live CAS smoke test for the private Lease v2 Contents store.

Uses only a reserved synthetic issue number, exercises create/renew/terminal
transition, then deletes the exact record and verifies 404 readback. Never
touches a canonical task, Project, model, candidate, or application source.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from tools.agent_runtime.agent_lease import API_ORIGIN, STATE_BRANCH
from tools.agent_runtime.lease_approval_descriptor_v2 import (
    build_lease_approval_descriptor,
    build_lease_v2_grant,
)
from tools.agent_runtime.lease_identity_v2 import lease_identity_fingerprint
from tools.agent_runtime.lease_run_index_v2 import (\n    GitHubContentsRunIndexStoreV2, publish_run_index, run_index_path,\n)\nfrom tools.agent_runtime.lease_v2_manager import (
    GitHubContentsLeaseStoreV2,
    LeaseConflict,
    LeaseV2Manager,
)

REPOSITORY = "RelictSNG/Humshri-GPT"
ISSUE_NUMBER = 2147483647
SOURCE_SHA = "c8d20402777eedb31daffac1589cc829aee2f8ce"
BASELINE_SHA = "99119ac4d13f13afc7cb0933f6337ff72c625dc2"
PATH = f".humshri/leases/issue-{ISSUE_NUMBER}.json"
_SHA40 = re.compile(r"^[0-9a-f]{40}$")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _delete_exact_contents_record(token: str, *, path: str, blob_sha: str,
                                  message: str, user_agent: str) -> None:
    url = f"{API_ORIGIN}/repos/{REPOSITORY}/contents/{path}"
    payload = {"message": message, "sha": blob_sha, "branch": STATE_BRANCH}
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": user_agent,
        },
        method="DELETE",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        response = opener.open(request, timeout=15)
        try:
            if response.geturl() != url or response.getcode() != 200:
                raise RuntimeError("synthetic state record delete response invalid")
            response.read(65537)
        finally:
            response.close()
    except urllib.error.HTTPError as exc:
        exc.close()
        raise RuntimeError("synthetic state record delete failed") from None


def delete_exact_record(token: str, store: GitHubContentsLeaseStoreV2,
                        run_index_store: GitHubContentsRunIndexStoreV2, *,
                        run_id: str, run_attempt: int,
                        fingerprint: str) -> None:
    record, blob_sha = store.read(ISSUE_NUMBER)
    if record is not None:
        if (
            record.get("repository") != REPOSITORY
            or record.get("issue_number") != ISSUE_NUMBER
            or record.get("run_id") != run_id
            or record.get("run_attempt") != run_attempt
            or record.get("task_fingerprint") != fingerprint
            or not isinstance(blob_sha, str)
            or not _SHA40.fullmatch(blob_sha)
        ):
            raise RuntimeError("synthetic lease cleanup identity mismatch; refusing deletion")
        _delete_exact_contents_record(
            token, path=PATH, blob_sha=blob_sha,
            message="chore(agent-state): remove synthetic Lease v2 CAS smoke record",
            user_agent="Humshri-LeaseV2-CAS-Smoke/1.0",
        )
    observed, observed_sha = store.read(ISSUE_NUMBER)
    if observed is not None or observed_sha is not None:
        raise RuntimeError("synthetic lease cleanup readback did not return 404")
    print("SYNTHETIC_LEASE_CLEANUP=PASS")

    index, index_sha = run_index_store.read(run_id, run_attempt)
    if index is not None:
        if (
            index.get("repository") != REPOSITORY
            or index.get("run_id") != run_id
            or index.get("run_attempt") != run_attempt
            or index.get("issue_number") != ISSUE_NUMBER
            or index.get("task_fingerprint") != fingerprint
            or index.get("private_source_sha") != SOURCE_SHA
            or index.get("baseline_sha") != BASELINE_SHA
            or index.get("workflow_ref") != "refs/heads/main"
            or not isinstance(index_sha, str)
            or not _SHA40.fullmatch(index_sha)
        ):
            raise RuntimeError("synthetic run-index cleanup identity mismatch; refusing deletion")
        index_path = run_index_path(run_id, run_attempt).split("?", 1)[0].split("/contents/", 1)[1]
        _delete_exact_contents_record(
            token, path=index_path, blob_sha=index_sha,
            message="chore(agent-state): remove synthetic Lease v2 run index",
            user_agent="Humshri-LeaseRunIndex-CAS-Smoke/1.0",
        )
    observed_index, observed_index_sha = run_index_store.read(run_id, run_attempt)
    if observed_index is not None or observed_index_sha is not None:
        raise RuntimeError("synthetic run-index cleanup readback did not return 404")
    print("RUN_INDEX_CLEANUP=PASS")


def main() -> int:
    token = os.environ.get("HUMSHRI_PRIVATE_WRITE_TOKEN", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    run_attempt_raw = os.environ.get("GITHUB_RUN_ATTEMPT", "")
    workflow_ref = os.environ.get("GITHUB_REF", "")
    if not token or len(token) > 4096:
        raise SystemExit("PRIVATE_WRITE_TOKEN_MISSING")
    if not re.fullmatch(r"[1-9][0-9]{0,23}", run_id):
        raise SystemExit("WORKFLOW_RUN_ID_INVALID")
    if not run_attempt_raw.isdigit() or run_attempt_raw.startswith("0"):
        raise SystemExit("WORKFLOW_RUN_ATTEMPT_INVALID")
    run_attempt = int(run_attempt_raw)
    if not 1 <= run_attempt <= 1_000_000 or workflow_ref != "refs/heads/main":
        raise SystemExit("WORKFLOW_CONTEXT_UNTRUSTED")

    store = GitHubContentsLeaseStoreV2(token)
    manager = LeaseV2Manager(store)
    now = datetime.now(timezone.utc)
    identity = {
        "schema_version": 2,
        "repository": REPOSITORY,
        "issue_number": ISSUE_NUMBER,
        "issue_updated_at": now.isoformat(timespec="microseconds").replace("+00:00", "Z"),
        "task_id": "SYNTHETIC-CAS-LEASE-SMOKE",
        "priority": "P3",
        "target_build": "next",
        "registry_blob_sha": "a" * 40,
        "manifest_sha256": "b" * 64,
        "source_commit_sha": SOURCE_SHA,
        "baseline_ref": "ci/humshri-0045-baseline",
        "baseline_commit_sha": BASELINE_SHA,
        "source_file_count": 1,
        "source_files_sha256": "c" * 64,
        "candidate_write_path_count": 1,
        "candidate_write_paths_sha256": "d" * 64,
        "non_goals_sha256": "e" * 64,
        "acceptance_gates_sha256": "f" * 64,
        "requires_physical_device": False,
    }
    fingerprint = lease_identity_fingerprint(identity)
    current, _ = store.read(ISSUE_NUMBER)
    if current is not None:
        raise SystemExit("SYNTHETIC_LEASE_PATH_ALREADY_EXISTS; refusing to overwrite")

    descriptor = build_lease_approval_descriptor(
        identity, run_id=run_id, run_attempt=run_attempt,
        workflow_ref=workflow_ref,
    )
    grant = build_lease_v2_grant(descriptor["descriptor"], now=now, ttl_seconds=600)
    run_index_store = GitHubContentsRunIndexStoreV2(token)
    run_index = {
        "schema_version": 1,
        "repository": REPOSITORY,
        "run_id": run_id,
        "run_attempt": run_attempt,
        "issue_number": ISSUE_NUMBER,
        "task_fingerprint": fingerprint,
        "private_source_sha": SOURCE_SHA,
        "baseline_sha": BASELINE_SHA,
        "workflow_ref": workflow_ref,
    }
    existing_index, _ = run_index_store.read(run_id, run_attempt)
    if existing_index is not None:
        raise SystemExit("SYNTHETIC_RUN_INDEX_PATH_ALREADY_EXISTS; refusing to overwrite")
    try:
        published_index = publish_run_index(run_index_store, run_index)
        if published_index.get("published") is not True:
            raise RuntimeError("synthetic run-index publication was not a new exact write")
        observed_index, observed_index_sha = run_index_store.read(run_id, run_attempt)
        if observed_index != run_index or observed_index_sha != published_index["sha"]:
            raise RuntimeError("synthetic run-index durable readback mismatch")
        print("RUN_INDEX_PUBLISHED=PASS")
        print("RUN_INDEX_READBACK=PASS")

        acquired = manager.acquire(
            issue_number=ISSUE_NUMBER,
            task_identity=identity,
            grant=grant,
            run_id=run_id,
            run_attempt=run_attempt,
            now=now,
            lease_seconds=900,
        )
        if acquired.get("acquired") is not True or acquired["record"]["phase"] != "PLANNING":
            raise RuntimeError("synthetic lease acquisition result invalid")
        print("CAS_ACQUIRE=PASS")

        renewed = manager.renew(
            issue_number=ISSUE_NUMBER,
            run_id=run_id,
            run_attempt=run_attempt,
            task_fingerprint_value=fingerprint,
            now=now + timedelta(seconds=5),
            lease_seconds=900,
        )
        if renewed["record"]["phase"] != "PLANNING":
            raise RuntimeError("synthetic lease renewal changed phase")
        print("CAS_RENEW=PASS")

        # A stale Contents blob SHA must lose without changing the durable
        # record. This exercises the real GitHub CAS conflict path, not a mock.
        before_conflict, before_conflict_sha = store.read(ISSUE_NUMBER)
        stale_success, stale_sha = store.compare_and_swap(
            ISSUE_NUMBER, acquired["sha"], before_conflict,
        )
        after_conflict, after_conflict_sha = store.read(ISSUE_NUMBER)
        if (
            stale_success is not False
            or stale_sha is not None
            or after_conflict != before_conflict
            or after_conflict_sha != before_conflict_sha
        ):
            raise RuntimeError("stale CAS did not fail without mutating the lease")
        print("CAS_STALE_WRITE_REJECTED=PASS")

        patch = manager.transition(
            issue_number=ISSUE_NUMBER, run_id=run_id, run_attempt=run_attempt,
            task_fingerprint_value=fingerprint, target_phase="PATCH_PROPOSED",
            now=now + timedelta(seconds=10), evidence_sha256="1" * 64,
        )
        if patch["record"]["phase"] != "PATCH_PROPOSED":
            raise RuntimeError("synthetic PATCH_PROPOSED transition failed")
        print("CAS_PATCH_PROPOSED=PASS")

        tested = manager.transition(
            issue_number=ISSUE_NUMBER, run_id=run_id, run_attempt=run_attempt,
            task_fingerprint_value=fingerprint, target_phase="TESTED",
            now=now + timedelta(seconds=15), evidence_sha256="2" * 64,
        )
        if tested["record"]["phase"] != "TESTED":
            raise RuntimeError("synthetic TESTED transition failed")
        print("CAS_TESTED=PASS")

        reviewed = manager.transition(
            issue_number=ISSUE_NUMBER, run_id=run_id, run_attempt=run_attempt,
            task_fingerprint_value=fingerprint, target_phase="REVIEWED",
            now=now + timedelta(seconds=20), evidence_sha256="3" * 64,
        )
        if reviewed["record"]["phase"] != "REVIEWED":
            raise RuntimeError("synthetic REVIEWED transition failed")
        observed, observed_sha = store.read(ISSUE_NUMBER)
        if observed != reviewed["record"] or observed_sha != reviewed["sha"]:
            raise RuntimeError("synthetic lease durable readback mismatch")
        print("CAS_REVIEWED=PASS")
    finally:
        delete_exact_record(
            token, store, run_index_store,
            run_id=run_id, run_attempt=run_attempt, fingerprint=fingerprint,
        )

    print("CAS_READBACK=PASS")
    print("SYNTHETIC_LEASE_CLEANUP=PASS")
    print("CANONICAL_TASKS_TOUCHED=0")
    print("PROJECT_MUTATIONS=0")
    print("MODEL_REQUESTS=0")
    print("APPLICATION_FILES_CHANGED=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
