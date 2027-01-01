"""Read-only diagnostic wrapper for the pinned private Project ledger attestation."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SAFE_STORE_ERRORS = {
    "project ledger read response identity is invalid": "ledger_read_identity_invalid",
    "project ledger read failed": "ledger_read_failed",
    "project ledger read body is invalid or oversized": "ledger_read_body_invalid",
    "project ledger response is malformed": "ledger_response_malformed",
    "project ledger file identity or encoding is invalid": "ledger_file_identity_invalid",
    "project ledger content is not strict base64": "ledger_content_encoding_invalid",
    "project ledger content SHA is invalid": "ledger_content_sha_invalid",
    "project ledger content does not match its Git blob identity": "ledger_blob_identity_mismatch",
}


def main() -> int:
    source_path = Path(os.environ.get("HUMSHRI_PRIVATE_SOURCE_PATH", "")).resolve()
    token = os.environ.get("HUMSHRI_SOURCE_READ_TOKEN", "")
    expected = os.environ.get("EXPECTED_PROJECT_SCHEMA_FINGERPRINT", "")
    if not source_path.is_dir() or not token or len(expected) != 64:
        print(json.dumps({"result": "blocked", "reason": "ledger_diagnostic_input_invalid"}, sort_keys=True))
        return 2
    sys.path.insert(0, str(source_path))
    import importlib
    importlib.invalidate_caches()
    try:
        from tools.agent_runtime.project_reconciliation_store import (
            GitHubContentsProjectLedgerStore, ProjectLedgerStoreError,
        )
        from tools.agent_runtime.project_reconciliation_ledger import validate_project_ledger
        from tools.agent_runtime.project_ledger_attestation import build_ledger_attestation
        ledger, _blob_sha = GitHubContentsProjectLedgerStore(token).read()
        if ledger is None:
            print(json.dumps({"result": "blocked", "reason": "project_ledger_missing"}, sort_keys=True))
            return 2
        validated = validate_project_ledger(ledger)
        if validated.get("schema_fingerprint") != expected:
            print(json.dumps({"result": "blocked", "reason": "project_ledger_schema_fingerprint_mismatch"}, sort_keys=True))
            return 2
        report = build_ledger_attestation(validated, expected_schema_fingerprint=expected)
    except Exception as exc:
        if type(exc).__name__ == "ProjectLedgerStoreError":
            reason = SAFE_STORE_ERRORS.get(str(exc), "project_ledger_store_error")
        elif type(exc).__name__ == "ProjectLedgerError":
            reason = "project_ledger_contract_" + str(exc)[:80]
        else:
            reason = "project_ledger_diagnostic_failed"
        print(json.dumps({"result": "blocked", "reason": reason}, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
