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
        "task_fingerprint", "source_sha", "scope_paths", "source_paths",
        "source_manifest", "source_manifest_sha256", "patch", "patch_sha256",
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
