"""Offline contract tests for the private issue-comment proposal sink."""
import hashlib
import unittest

from tools.ci.private_issue_comment_sink import (
    PrivateSinkError, encode_private_proposal_comment,
    make_private_issue_comment_sink,
)


def proposal():
    patch = "diff --git a/tests/agent_runtime/example.py b/tests/agent_runtime/example.py\n"
    return {
        "schema_version": 1, "domain": "infrastructure",
        "repository": "RelictSNG/Humshri-GPT", "issue_number": 271,
        "issue_updated_at": "2026-12-31T00:00:00Z",
        "task_fingerprint": "a" * 64, "source_sha": "b" * 40,
        "scope_paths": ["tests/agent_runtime/example.py"],
        "source_paths": ["tools/agent_runtime/example.py"],
        "source_manifest": [], "source_manifest_sha256": "c" * 64,
        "patch": patch, "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
        "validation": {"changed_files": 1},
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
        self.assertEqual(receipt, {
            "receipt_id": "1234",
            "receipt_url": "https://github.com/RelictSNG/Humshri-GPT/issues/271#issuecomment-1234",
        })

    def test_rejects_malformed_receipt(self):
        sink = make_private_issue_comment_sink(
            lambda *_: {"id": 1234, "html_url": "https://example.invalid"},
            expected_repository="RelictSNG/Humshri-GPT",
            expected_issue_number=271,
        )
        with self.assertRaises(PrivateSinkError):
            sink(proposal())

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
