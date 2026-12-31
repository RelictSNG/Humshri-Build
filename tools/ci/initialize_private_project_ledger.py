"""Explicitly initialize the private Project ledger against the live Project schema.

Trusted Build host only. Reads Project schema, computes its digest, then uses
the private Lease/Project state Contents CAS store to create an empty ledger
only when absent. Never mutates GitHub Projects.
"""
from __future__ import annotations

import os
import re

from tools.projects_v2 import ProjectsV2Client
from tools.project_schema_fingerprint import build_project_schema_fingerprint
from tools.agent_runtime.project_reconciliation_store import (
    GitHubContentsProjectLedgerStore,
    ProjectLedgerCAS,
)

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SHA40 = re.compile(r"^[0-9a-f]{40}$")


def required(name: str, *, maximum: int = 4096) -> str:
    value = os.environ.get(name, "")
    if not value or len(value) > maximum or "\n" in value or "\r" in value:
        raise RuntimeError(name.lower() + "_missing_or_invalid")
    return value


def main() -> int:
    if os.environ.get("GITHUB_REPOSITORY") != "RelictSNG/Humshri-Build":
        raise SystemExit("RUNNER_REPOSITORY_UNTRUSTED")
    if os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise SystemExit("WORKFLOW_REF_UNTRUSTED")
    source_sha = required("EXPECTED_PRIVATE_SOURCE_SHA", maximum=40)
    expected_schema = required("EXPECTED_PROJECT_SCHEMA_FINGERPRINT", maximum=64)
    if not _SHA40.fullmatch(source_sha) or not _SHA256.fullmatch(expected_schema):
        raise SystemExit("EXPECTED_PIN_INVALID")

    projects_token = required("HUMSHRI_PROJECTS_TOKEN")
    write_token = required("HUMSHRI_PRIVATE_WRITE_TOKEN")
    project = ProjectsV2Client(projects_token).get_project("user", "RelictSNG", 1)
    observed_schema = build_project_schema_fingerprint(project)
    if observed_schema != expected_schema:
        raise SystemExit("PROJECT_SCHEMA_CHANGED_AFTER_READ_ONLY_PREFLIGHT")

    store = GitHubContentsProjectLedgerStore(write_token)
    cas = ProjectLedgerCAS(store)
    result = cas.initialize(observed_schema)
    ledger, blob_sha = store.read()
    if (
        ledger is None
        or ledger.get("schema_fingerprint") != observed_schema
        or not isinstance(blob_sha, str)
        or not _SHA40.fullmatch(blob_sha)
    ):
        raise SystemExit("PROJECT_LEDGER_DURABLE_READBACK_INVALID")
    print("PROJECT_SCHEMA_FINGERPRINT=" + observed_schema)
    print("PROJECT_LEDGER_INITIALIZED=" + str(result.get("written") is True).lower())
    print("PROJECT_LEDGER_ALREADY_PRESENT=" + str(result.get("already_present") is True).lower())
    print("PROJECT_LEDGER_ENTRY_COUNT=" + str(len(ledger.get("entries", []))))
    print("PROJECT_LEDGER_READBACK=PASS")
    print("PROJECT_MUTATIONS=0")
    print("CANONICAL_TASKS_TOUCHED=0")
    print("LEASE_ACQUISITIONS=0")
    print("MODEL_REQUESTS=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
