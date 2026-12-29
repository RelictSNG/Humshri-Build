"""Offline tests for required-reviewer Environment protection verification."""
from __future__ import annotations

import json
import unittest

from tools.ci.verify_humshri_approval_environment import (
    API,
    ENVIRONMENT,
    REPOSITORY,
    EnvironmentVerificationError,
    verify_environment,
)


def environment():
    return {
        "name": ENVIRONMENT,
        "protection_rules": [{
            "type": "required_reviewers",
            "prevent_self_review": True,
            "reviewers": [{"type": "User", "reviewer": {"id": 123, "login": "reviewer"}}],
        }],
        "deployment_branch_policy": {
            "protected_branches": False,
            "custom_branch_policies": True,
        },
    }


def policies(names=("main",)):
    return {"branch_policies": [{"id": i + 1, "name": name} for i, name in enumerate(names)]}


class ApprovalEnvironmentVerificationTests(unittest.TestCase):
    def fetcher(self, env=None, branch=None):
        env = environment() if env is None else env
        branch = policies() if branch is None else branch
        env_path = f"/repos/{REPOSITORY}/environments/{ENVIRONMENT}"
        branch_path = env_path + "/deployment-branch-policies"
        payloads = {env_path: env, branch_path: branch}
        calls = []
        def fetch(path):
            calls.append(path)
            value = payloads[path]
            return {
                "url": API + path,
                "status": 200,
                "headers": {"Content-Type": "application/vnd.github+json"},
                "body": json.dumps(value).encode("utf-8"),
            }
        return fetch, calls

    def test_exact_required_reviewer_and_main_branch_policy_pass(self):
        fetch, calls = self.fetcher()
        result = verify_environment(fetch)
        self.assertEqual(result["result"], "approval_environment_protection_verified")
        self.assertEqual(result["required_reviewer_count"], 1)
        self.assertTrue(result["prevent_self_review"])
        self.assertEqual(result["allowed_branch"], "main")
        self.assertEqual(len(calls), 2)
        self.assertNotIn('"login"', json.dumps(result))
        self.assertNotIn("123", json.dumps(result))

    def test_missing_or_ambiguous_reviewer_rule_fails_closed(self):
        value = environment()
        value["protection_rules"] = []
        with self.assertRaisesRegex(EnvironmentVerificationError, "required_reviewer_rule_missing"):
            fetch, _ = self.fetcher(env=value)
            verify_environment(fetch)
        value = environment()
        value["protection_rules"].append(value["protection_rules"][0])
        with self.assertRaisesRegex(EnvironmentVerificationError, "required_reviewer_rule_missing"):
            fetch, _ = self.fetcher(env=value)
            verify_environment(fetch)

    def test_self_review_must_be_prevented(self):
        value = environment()
        value["protection_rules"][0]["prevent_self_review"] = False
        with self.assertRaisesRegex(EnvironmentVerificationError, "self_review_not_prevented"):
            fetch, _ = self.fetcher(env=value)
            verify_environment(fetch)

    def test_environment_must_restrict_deployments_to_exactly_main(self):
        for names in (("main", "release/*"), ("release/*",), ()):
            with self.subTest(names=names):
                fetch, _ = self.fetcher(branch=policies(names))
                with self.assertRaisesRegex(EnvironmentVerificationError, "not_exactly_main"):
                    verify_environment(fetch)

    def test_missing_custom_branch_policy_fails_closed(self):
        value = environment()
        value["deployment_branch_policy"]["custom_branch_policies"] = False
        with self.assertRaisesRegex(EnvironmentVerificationError, "branch_policy_not_restricted"):
            fetch, _ = self.fetcher(env=value)
            verify_environment(fetch)


if __name__ == "__main__":
    unittest.main()
