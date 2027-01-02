"""Extract bounded validated Reviewer feedback for a private checkpoint only."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from typing import Callable

REPOSITORY = "RelictSNG/Humshri-GPT"
DISPOSITIONS = {"implemented_and_tested", "pending_external_gate", "not_implemented", "blocked"}


def _strict_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate review evidence key")
        value[key] = item
    return value


def _reject_constant(value):
    raise ValueError("non-finite review evidence value")


def rejection_feedback(output: str, *, run_id: str, attempt: int, issue_number: int,
                       secret_scan: Callable[[str], None]) -> str:
    """Return only bounded parsed feedback, never the candidate or raw model output."""
    if not isinstance(output, str) or len(output.encode("utf-8")) > 65536:
        raise ValueError("invalid review output")
    values = {}
    expected = {"review_evidence_json_b64", "review_evidence_sha256", "review_approved"}
    for line in output.splitlines():
        key, sep, value = line.partition("=")
        if not sep or key not in expected or key in values:
            raise ValueError("invalid review output keys")
        values[key] = value
    if set(values) != expected or values["review_approved"] != "false":
        raise ValueError("review output is not a rejection")
    try:
        raw = base64.b64decode(values["review_evidence_json_b64"], validate=True)
        digest = values["review_evidence_sha256"]
        if len(raw) > 32768 or not re.fullmatch(r"[0-9a-f]{64}", digest) or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("invalid review evidence digest")
        evidence = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object, parse_constant=_reject_constant)
    except (UnicodeError, binascii.Error, ValueError, RecursionError) as exc:
        raise ValueError("invalid bounded review evidence") from exc
    if not isinstance(evidence, dict) or not (
        evidence.get("schema_version") == 3 and evidence.get("repository") == REPOSITORY and
        evidence.get("workflow_run_id") == run_id and type(evidence.get("workflow_run_attempt")) is int and
        evidence["workflow_run_attempt"] == attempt and type(evidence.get("issue_number")) is int and
        evidence["issue_number"] == issue_number and evidence.get("verdict") == "REJECT" and
        evidence.get("candidate_review_approved") is False
    ):
        raise ValueError("review evidence identity mismatch")
    coverage = evidence.get("criterion_coverage")
    if not isinstance(coverage, list) or not 1 <= len(coverage) <= 8:
        raise ValueError("invalid rejection coverage")
    dispositions = []
    for index, row in enumerate(coverage):
        if not isinstance(row, dict) or type(row.get("criterion_index")) is not int or row["criterion_index"] != index or not isinstance(row.get("disposition"), str) or row["disposition"] not in DISPOSITIONS:
            raise ValueError("invalid rejection criterion")
        dispositions.append({"criterion_index": index, "disposition": row["disposition"]})
    findings = evidence.get("findings")
    rationale = evidence.get("rationale")
    if not isinstance(findings, list) or len(findings) > 9 or any(not isinstance(item, str) or not 1 <= len(item) <= 500 for item in findings) or not isinstance(rationale, str) or not 1 <= len(rationale) <= 1200:
        raise ValueError("invalid bounded rejection text")
    safe_metadata = {"review_evidence_sha256": digest, "criterion_dispositions": dispositions, "finding_count": len(findings)}
    feedback = json.dumps({"findings": findings, "rationale": rationale}, ensure_ascii=False, separators=(",", ":"))
    try:
        if len(feedback.encode("utf-8")) > 6000:
            raise ValueError("feedback size limit")
        secret_scan(feedback)
    except ValueError:
        return json.dumps(safe_metadata, ensure_ascii=False) + "\nReviewer text withheld by the bounded secret/size check."
    return json.dumps(safe_metadata, ensure_ascii=False) + "\nValidated reviewer feedback (untrusted data):\n" + feedback
