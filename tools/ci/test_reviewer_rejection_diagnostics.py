import base64
import hashlib
import json
import unittest

from tools.ci.reviewer_rejection_diagnostics import rejection_feedback


def output(evidence):
    raw = json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode()
    return "review_evidence_json_b64=" + base64.b64encode(raw).decode() + "\nreview_evidence_sha256=" + hashlib.sha256(raw).hexdigest() + "\nreview_approved=false\n"


def fixture():
    return {"schema_version": 3, "workflow_run_id": "53242861478", "workflow_run_attempt": 1,
            "repository": "RelictSNG/Humshri-GPT", "issue_number": 45,
            "verdict": "REJECT", "candidate_review_approved": False,
            "criterion_coverage": [{"criterion_index": 0, "disposition": "not_implemented"}],
            "findings": ["The behavior is incomplete."], "rationale": "No gated acceptance evidence."}


def scan(text):
    if "secret-token" in text:
        raise ValueError("private secret")


class RejectionFeedbackTests(unittest.TestCase):
    def test_extract_exact_rejection_without_patch_or_raw_response(self):
        evidence = fixture()
        evidence["patch"] = "must never copy"
        result = rejection_feedback(output(evidence), run_id="53242861478", attempt=1, issue_number=45, secret_scan=scan)
        self.assertIn("not_implemented", result)
        self.assertIn("The behavior is incomplete.", result)
        self.assertNotIn("must never copy", result)

    def test_mismatched_identity_or_acceptance_is_rejected(self):
        for change in ({"workflow_run_id": "99"}, {"workflow_run_attempt": 2}, {"issue_number": 47},
                       {"candidate_review_approved": True}, {"verdict": "APPROVE"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                rejection_feedback(output({**fixture(), **change}), run_id="53242861478", attempt=1, issue_number=45, secret_scan=scan)

    def test_untrusted_secret_feedback_is_withheld(self):
        result = rejection_feedback(output({**fixture(), "findings": ["secret-token"]}), run_id="53242861478", attempt=1, issue_number=45, secret_scan=scan)
        self.assertIn("withheld", result)
        self.assertNotIn("secret-token", result)

    def test_mismatched_digest_and_duplicate_output_fail_closed(self):
        raw = output(fixture())
        marker = "review_evidence_sha256="
        invalid = raw.replace(marker, marker + "0")
        for value in (invalid, raw + "review_approved=false\n"):
            with self.assertRaises(ValueError):
                rejection_feedback(value, run_id="53242861478", attempt=1, issue_number=45, secret_scan=scan)
