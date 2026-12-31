"""Offline contract tests for the private issue-comment proposal sink."""
import hashlib
import unittest

from tools.ci.private_issue_comment_sink import (
    PrivateSinkError, encode_private_proposal_comment,
    make_private_issue_comment_sink,
)


def proposal():
    patch = "diff --git a/tests/agent_runtime/example.py b/tests/agent_runtime/example.py\n"
    criteria = []
    candidate_rows = [{"path": "tests/agent_runtime/example.py", "size": 20, "sha256": "d" * 64}]
    criteria_digest = hashlib.sha256(
        __import__("json").dumps(criteria, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    candidate_digest = hashlib.sha256(
        __import__("json").dumps(candidate_rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": 1, "domain": "infrastructure",
        "repository": "RelictSNG/Humshri-GPT", "issue_number": 271,
        "issue_updated_at": "2026-12-31T00:00:00Z",
        "task_fingerprint": "a" * 64, "source_sha": "b" * 40,
        "task_manifest_version": 1, "acceptance_criteria": criteria,
        "acceptance_criteria_sha256": criteria_digest, "external_gate_ids": [],
        "scope_paths": ["tests/agent_runtime/example.py"],
        "source_paths": ["tools/agent_runtime/example.py"],
        "source_manifest": [], "source_manifest_sha256": "c" * 64,
        "candidate_snapshot_sha256": candidate_digest,
        "patch": patch, "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
        "validation": {
            "files": ["tests/agent_runtime/example.py"],
            "changed_files": 1,
            "preflight": {"applied_in_memory": True, "files": candidate_rows},
        },
        "applied": False, "commands_run": False, "tests_run": False,
    }



class PrivateIssueCommentSinkTests(unittest.TestCase):
    def test_encodes_exact_private_issue_and_unapplied_proposal(self):
        body = encode_private_proposal_comment(
            proposal(), expected_repository="RelictSNG/Humshri-GPT",
            expected_issue_number=271,
        )
        self.assertIn("HUMSHRI_PRIVATE_INFRA_PROPOSAL_V1", body)
        self.assertIn('"issue_number":271', body)
        self.assertIn('"applied":false', body)
        self.assertIn("diff --git", body)

    def test_rejects_cross_repository_or_issue_binding_before_writer(self):
        for kwargs in (
            {"expected_repository": "RelictSNG/Humshri-Build", "expected_issue_number": 271},
            {"expected_repository": "RelictSNG/Humshri-GPT", "expected_issue_number": 272},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(PrivateSinkError):
                encode_private_proposal_comment(proposal(), **kwargs)

    def test_rejects_candidate_or_criteria_digest_mismatch(self):
        for changed in (
            dict(proposal(), candidate_snapshot_sha256="0" * 64),
            dict(proposal(), acceptance_criteria_sha256="0" * 64),
        ):
            with self.subTest(changed=changed), self.assertRaises(PrivateSinkError):
                encode_private_proposal_comment(
                    changed, expected_repository="RelictSNG/Humshri-GPT",
                    expected_issue_number=271,
                )

    def test_rejects_applied_or_tampered_proposal(self):
        changed = dict(proposal(), applied=True)
        with self.assertRaises(PrivateSinkError):
            encode_private_proposal_comment(
                changed, expected_repository="RelictSNG/Humshri-GPT",
                expected_issue_number=271,
            )
        changed = dict(proposal(), patch="tampered")
        with self.assertRaises(PrivateSinkError):
            encode_private_proposal_comment(
                changed, expected_repository="RelictSNG/Humshri-GPT",
                expected_issue_number=271,
            )

    def test_writer_is_called_once_and_receipt_is_bound_to_issue(self):
        calls = []
        def writer(repo, issue, body):
            calls.append((repo, issue, body))
            return {"id": 1234, "html_url": f"https://github.com/{repo}/issues/{issue}#issuecomment-1234"}
        sink = make_private_issue_comment_sink(
            writer, expected_repository="RelictSNG/Humshri-GPT",
            expected_issue_number=271,
        )
        receipt = sink(proposal())
        self.assertEqual(len(calls), 1)
        self.assertEqual(receipt, {"receipt_id": "1234"})

    def test_rejects_malformed_receipt(self):
        sink = make_private_issue_comment_sink(
            lambda *_: {"id": 1234, "html_url": "https://example.invalid"},
            expected_repository="RelictSNG/Humshri-GPT",
            expected_issue_number=271,
        )
        with self.assertRaises(PrivateSinkError):
            sink(proposal())

    def test_rejects_oversized_comment_before_writer(self):
        calls = []
        sink = make_private_issue_comment_sink(
            lambda *args: calls.append(args),
            expected_repository="RelictSNG/Humshri-GPT",
            expected_issue_number=271,
        )
        patch = "x" * (64 * 1024)
        oversized = dict(
            proposal(),
            patch=patch,
            patch_sha256=hashlib.sha256(patch.encode()).hexdigest(),
        )
        with self.assertRaises(PrivateSinkError):
            sink(oversized)
        self.assertEqual(calls, [])

    def test_rejects_invalid_unicode_patch_as_safe_sink_error(self):
        invalid = dict(proposal(), patch=chr(0xD800))
        with self.assertRaises(PrivateSinkError):
            encode_private_proposal_comment(
                invalid,
                expected_repository="RelictSNG/Humshri-GPT",
                expected_issue_number=271,
            )

    def test_wraps_writer_failure_without_leaking_callback_error(self):
        def failing_writer(*_):
            raise RuntimeError("sensitive transport detail")
        sink = make_private_issue_comment_sink(
            failing_writer,
            expected_repository="RelictSNG/Humshri-GPT",
            expected_issue_number=271,
        )
        with self.assertRaises(PrivateSinkError) as raised:
            sink(proposal())
        self.assertNotIn("sensitive transport detail", str(raised.exception))

    def test_never_calls_writer_for_invalid_proposal(self):
        calls = []
        sink = make_private_issue_comment_sink(
            lambda *args: calls.append(args),
            expected_repository="RelictSNG/Humshri-GPT",
            expected_issue_number=271,
        )
        changed = dict(proposal(), issue_number=272)
        with self.assertRaises(PrivateSinkError):
            sink(changed)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
