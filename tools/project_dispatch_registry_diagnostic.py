"""Run the pinned private registry snapshot with allowlisted safe error codes."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SAFE_ERRORS = {
    "source read token is missing": "source_read_token_missing",
    "trusted source checkout SHA is invalid": "source_checkout_sha_invalid",
    "registry API transport error": "registry_api_transport_error",
    "canonical task registry could not be fetched": "registry_fetch_failed",
    "baseline ref could not be fetched": "baseline_ref_fetch_failed",
    "baseline branch moved after task selection": "baseline_moved_after_selection",
    "baseline branch moved while the task registry was being verified": "baseline_moved_during_verification",
    "canonical task registry changed after task selection": "registry_changed_after_selection",
    "issue is no longer ready in the canonical task registry": "issue_no_longer_ready",
    "task identity or approved priority changed after selection": "task_identity_or_priority_changed",
    "task manifest source file is unavailable at the pinned baseline": "manifest_source_unavailable",
    "task manifest source blob does not match the pinned baseline": "manifest_source_blob_mismatch",
    "eligible task is missing its canonical task manifest": "eligible_manifest_missing",
}


def main() -> int:
    source_path = Path(os.environ.get("HUMSHRI_PRIVATE_SOURCE_PATH", "")).resolve()
    token = os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", "")
    source_sha = os.environ.get("EXPECTED_PRIVATE_SOURCE_SHA", "")
    if not source_path.is_dir() or not token or len(source_sha) != 40:
        print(json.dumps({"result": "blocked", "reason": "registry_diagnostic_input_invalid"}, sort_keys=True))
        return 2
    sys.path.insert(0, str(source_path))
    import importlib
    importlib.invalidate_caches()
    try:
        from tools.agent_runtime.project_dispatch_registry import (
            build_dispatch_registry_snapshot, github_fetcher,
        )
        from tools.agent_runtime.task_registry import TaskRegistryError
        report = build_dispatch_registry_snapshot(
            github_fetcher, token, source_commit_sha=source_sha,
        )
    except TaskRegistryError as exc:
        reason = SAFE_ERRORS.get(str(exc), "registry_snapshot_invalid")
        print(json.dumps({"result": "blocked", "reason": reason}, sort_keys=True))
        return 2
    except Exception:
        print(json.dumps({"result": "blocked", "reason": "registry_diagnostic_failed"}, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
