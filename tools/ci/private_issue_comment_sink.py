"""Private GitHub issue-comment sink adapter for unapplied infrastructure proposals.

The adapter is deliberately callback-based: callers inject an authenticated
GitHub writer on the trusted host. No credential is accepted or passed to the
sandbox. This module performs no network access itself.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable, Mapping

_EXPECTED_REPO = "RelictSNG/Humshri-GPT"
_MAX_COMMENT_BYTES = 60 * 1024
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SHA40 = re.compile(r"^[0-9a-f]{40}$")


class PrivateSinkError(RuntimeError):
    """Fail-closed private proposal sink error with a stable diagnostic."""


def _canonical_json(value: Any) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise PrivateSinkError("proposal is not serializable") from exc


def encode_private_proposal_comment(
    proposal: Mapping[str, Any], *, expected_repository: str, expected_issue_number: int,
) -> str:
    """Encode only a validated, unapplied proposal for its exact private issue."""
    if expected_repository != _EXPECTED_REPO:
        raise PrivateSinkError("private sink repository is not authorized")
    if isinstance(expected_issue_number, bool) or not isinstance(expected_issue_number, int) or expected_issue_number <= 0:
        raise PrivateSinkError("private sink issue number is invalid")
    required = {
        "schema_version", "domain", "repository", "issue_number", "issue_updated_at",
        "task_fingerprint", "source_sha", "task_manifest_version", "acceptance_criteria",
        "acceptance_criteria_sha256", "external_gate_ids", "scope_paths", "source_paths",
        "source_manifest", "source_manifest_sha256", "candidate_snapshot_sha256", "patch", "patch_sha256",
        "validation", "applied", "commands_run", "tests_run",
    }
    if not isinstance(proposal, Mapping) or set(proposal) != required:
        raise PrivateSinkError("proposal shape is invalid")
    patch = proposal.get("patch")
    try:
        patch_bytes = patch.encode("utf-8") if isinstance(patch, str) else b""
    except UnicodeEncodeError as exc:
        raise PrivateSinkError("proposal patch is not valid UTF-8") from exc
    if (proposal.get("schema_version") != 1
            or proposal.get("domain") != "infrastructure"
            or proposal.get("repository") != expected_repository
            or proposal.get("issue_number") != expected_issue_number
            or proposal.get("applied") is not False
            or proposal.get("commands_run") is not False
            or proposal.get("tests_run") is not False
            or not isinstance(proposal.get("task_fingerprint"), str)
            or not _SHA256.fullmatch(proposal["task_fingerprint"])
            or not isinstance(proposal.get("source_sha"), str)
            or not _SHA40.fullmatch(proposal["source_sha"])
            or not isinstance(proposal.get("source_manifest_sha256"), str)
            or not _SHA256.fullmatch(proposal["source_manifest_sha256"])
            or not isinstance(proposal.get("patch_sha256"), str)
            or not _SHA256.fullmatch(proposal["patch_sha256"])
            or not isinstance(patch, str)
            or hashlib.sha256(patch_bytes).hexdigest() != proposal["patch_sha256"]):
        raise PrivateSinkError("proposal identity or no-write invariant is invalid")

    version = proposal.get("task_manifest_version") if isinstance(proposal, Mapping) else None
    criteria = proposal.get("acceptance_criteria") if isinstance(proposal, Mapping) else None
    gates = proposal.get("external_gate_ids") if isinstance(proposal, Mapping) else None
    if (type(version) is not int or version not in {1, 2}
            or (version == 1 and (criteria != [] or gates != []))
            or (version == 2 and (
                not isinstance(criteria, list) or not 1 <= len(criteria) <= 20
                or any(not isinstance(item, str) or not 1 <= len(item) <= 500 or not item.strip()
                       or item.strip() != item for item in criteria)
                or len(set(criteria)) != len(criteria)
                or not isinstance(gates, list) or len(gates) > 10
                or any(not isinstance(item, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", item) for item in gates)
                or len(set(gates)) != len(gates)))):
        raise PrivateSinkError("proposal manifest metadata is invalid")
    if (not isinstance(proposal.get("acceptance_criteria_sha256"), str)
            or proposal["acceptance_criteria_sha256"] != hashlib.sha256(_canonical_json(criteria)).hexdigest()
            or not isinstance(proposal.get("candidate_snapshot_sha256"), str)
            or not _SHA256.fullmatch(proposal["candidate_snapshot_sha256"])):
        raise PrivateSinkError("proposal candidate or criteria digest is invalid")
    validation = proposal.get("validation")
    preflight = validation.get("preflight") if isinstance(validation, Mapping) else None
    rows = preflight.get("files") if isinstance(preflight, Mapping) else None
    if (not isinstance(validation, Mapping) or set(validation) != {"files", "changed_files", "preflight"}
            or not isinstance(preflight, Mapping) or set(preflight) != {"applied_in_memory", "files"}
            or preflight.get("applied_in_memory") is not True
            or not isinstance(rows, list) or not 1 <= len(rows) <= 20):
        raise PrivateSinkError("proposal candidate manifest is invalid")
    paths = []
    for row in rows:
        if (not isinstance(row, Mapping) or set(row) != {"path", "size", "sha256"}
                or not isinstance(row.get("path"), str)
                or not isinstance(row.get("size"), int) or isinstance(row.get("size"), bool)
                or not 0 <= row["size"] <= 128 * 1024
                or not isinstance(row.get("sha256"), str) or not _SHA256.fullmatch(row["sha256"])):
            raise PrivateSinkError("proposal candidate manifest row is invalid")
        paths.append(row["path"])
    if (paths != sorted(paths) or len(set(paths)) != len(paths)
            or validation.get("files") != paths
            or isinstance(validation.get("changed_files"), bool)
            or validation.get("changed_files") != len(paths)
            or not isinstance(proposal.get("scope_paths"), list)
            or not set(paths).issubset(set(proposal["scope_paths"]))
            or proposal["candidate_snapshot_sha256"] != hashlib.sha256(_canonical_json(rows)).hexdigest()):
        raise PrivateSinkError("proposal candidate snapshot binding is invalid")

    payload = {
        "schema_version": 1,
        "kind": "humshri.infrastructure.developer.proposal",
        "repository": expected_repository,
        "issue_number": expected_issue_number,
        "proposal": dict(proposal),
    }
    body = (
        "<!-- HUMSHRI_PRIVATE_INFRA_PROPOSAL_V1 -->\n"
        "Unapplied infrastructure Developer proposal. No commands or tests were run.\n\n"
        "```json\n" + _canonical_json(payload).decode("utf-8") + "\n```"
    )
    if len(body.encode("utf-8")) > _MAX_COMMENT_BYTES:
        raise PrivateSinkError("private proposal comment exceeds the byte limit")
    return body


def make_private_issue_comment_sink(
    post_comment: Callable[[str, int, str], Mapping[str, Any]],
    *, expected_repository: str, expected_issue_number: int,
) -> Callable[[Mapping[str, Any]], Mapping[str, str]]:
    """Create a fake-testable sink; post_comment runs only on the trusted host."""
    if not callable(post_comment):
        raise PrivateSinkError("private issue writer callback is required")
    if expected_repository != _EXPECTED_REPO:
        raise PrivateSinkError("private sink repository is not authorized")
    if isinstance(expected_issue_number, bool) or not isinstance(expected_issue_number, int) or expected_issue_number <= 0:
        raise PrivateSinkError("private sink issue number is invalid")

    def store(proposal: Mapping[str, Any]) -> Mapping[str, str]:
        body = encode_private_proposal_comment(
            proposal, expected_repository=expected_repository,
            expected_issue_number=expected_issue_number,
        )
        try:
            response = post_comment(expected_repository, expected_issue_number, body)
        except Exception as exc:
            raise PrivateSinkError("private GitHub comment write failed") from exc
        if not isinstance(response, Mapping):
            raise PrivateSinkError("private GitHub comment response is invalid")
        comment_id = response.get("id")
        html_url = response.get("html_url")
        expected_url = (
            f"https://github.com/{expected_repository}/issues/"
            f"{expected_issue_number}#issuecomment-{comment_id}"
        )
        if (isinstance(comment_id, bool) or not isinstance(comment_id, int) or comment_id <= 0
                or not isinstance(html_url, str) or html_url != expected_url):
            raise PrivateSinkError("private GitHub comment receipt is invalid")
        return {"receipt_id": str(comment_id)}

    return store
