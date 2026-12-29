"""Read-only verifier for the public task-bound approval GitHub Environment."""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any, Callable
from urllib.parse import quote

REPOSITORY = "RelictSNG/Humshri-Build"
ENVIRONMENT = "humshri-agent-approval"
API = "https://api.github.com"
_SHA = re.compile(r"^[0-9a-f]{40}$")


class EnvironmentVerificationError(ValueError):
    """Raised when approval Environment protections cannot be proven."""


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _decode(response: Any, expected_url: str) -> dict[str, Any]:
    if not isinstance(response, dict) or response.get("status") != 200:
        raise EnvironmentVerificationError("environment_api_read_failed")
    if response.get("url") != expected_url:
        raise EnvironmentVerificationError("environment_api_identity_mismatch")
    headers = response.get("headers")
    content_type = next((v for k, v in headers.items()
                         if isinstance(k, str) and k.lower() == "content-type"), None) if isinstance(headers, dict) else None
    if not isinstance(content_type, str) or content_type.split(";", 1)[0].strip().lower() not in {
        "application/json", "application/vnd.github+json"
    }:
        raise EnvironmentVerificationError("environment_api_content_type_invalid")
    body = response.get("body")
    if not isinstance(body, bytes) or len(body) > 256_000:
        raise EnvironmentVerificationError("environment_api_body_invalid")
    try:
        value = json.loads(body.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, ValueError, RecursionError):
        raise EnvironmentVerificationError("environment_api_json_invalid") from None
    if not isinstance(value, dict):
        raise EnvironmentVerificationError("environment_api_root_invalid")
    return value


def validate_environment(environment: Any) -> dict[str, Any]:
    if not isinstance(environment, dict) or environment.get("name") != ENVIRONMENT:
        raise EnvironmentVerificationError("approval_environment_missing_or_mismatched")
    rules = environment.get("protection_rules")
    if not isinstance(rules, list) or len(rules) > 20:
        raise EnvironmentVerificationError("approval_environment_rules_invalid")
    reviewers = [rule for rule in rules if isinstance(rule, dict) and rule.get("type") == "required_reviewers"]
    if len(reviewers) != 1:
        raise EnvironmentVerificationError("required_reviewer_rule_missing_or_ambiguous")
    rule = reviewers[0]
    people = rule.get("reviewers")
    if not isinstance(people, list) or not 1 <= len(people) <= 6:
        raise EnvironmentVerificationError("required_reviewer_list_invalid")
    for item in people:
        if not isinstance(item, dict) or item.get("type") not in {"User", "Team"}:
            raise EnvironmentVerificationError("required_reviewer_identity_invalid")
        identity = item.get("reviewer")
        if not isinstance(identity, dict) or type(identity.get("id")) is not int or identity["id"] <= 0:
            raise EnvironmentVerificationError("required_reviewer_identity_invalid")
        if item["type"] == "User" and not isinstance(identity.get("login"), str):
            raise EnvironmentVerificationError("required_reviewer_identity_invalid")
        if item["type"] == "Team" and not isinstance(identity.get("slug"), str):
            raise EnvironmentVerificationError("required_reviewer_identity_invalid")
    if rule.get("prevent_self_review") is not True:
        raise EnvironmentVerificationError("required_reviewer_self_review_not_prevented")
    branch_policy = environment.get("deployment_branch_policy")
    if (not isinstance(branch_policy, dict)
        or branch_policy.get("protected_branches") is not False
        or branch_policy.get("custom_branch_policies") is not True):
        raise EnvironmentVerificationError("environment_branch_policy_not_restricted")
    return {
        "environment": ENVIRONMENT,
        "required_reviewer_count": len(people),
        "prevent_self_review": True,
        "custom_branch_policy_required": True,
    }


def validate_branch_policies(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise EnvironmentVerificationError("environment_branch_policy_response_invalid")
    policies = value.get("branch_policies")
    if not isinstance(policies, list) or len(policies) != 1:
        raise EnvironmentVerificationError("environment_branch_policy_not_exactly_main")
    item = policies[0]
    if not isinstance(item, dict) or item.get("name") != "main":
        raise EnvironmentVerificationError("environment_branch_policy_not_exactly_main")
    return {"allowed_branch": "main", "branch_policy_count": 1}


def verify_environment(fetch_json: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    env_path = f"/repos/{REPOSITORY}/environments/{quote(ENVIRONMENT, safe='')}"
    env_url = API + env_path
    environment = _decode(fetch_json(env_path), env_url)
    result = validate_environment(environment)
    policy_path = env_path + "/deployment-branch-policies"
    policy_url = API + policy_path
    policy = _decode(fetch_json(policy_path), policy_url)
    result.update(validate_branch_policies(policy))
    result["result"] = "approval_environment_protection_verified"
    return result


def github_fetch(path: str, token: str) -> dict[str, Any]:
    if not isinstance(path, str) or not path.startswith(f"/repos/{REPOSITORY}/environments/"):
        raise EnvironmentVerificationError("environment_api_path_not_allowlisted")
    request = urllib.request.Request(
        API + path,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Humshri-Approval-Environment-ReadOnly",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read(256_001)
            return {"url": API + path, "status": response.status,
                    "headers": dict(response.headers.items()), "body": raw}
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise EnvironmentVerificationError("approval_environment_not_found") from None
        if exc.code == 403:
            raise EnvironmentVerificationError("environment_api_permission_denied") from None
        raise EnvironmentVerificationError("environment_api_http_error") from None
    except (urllib.error.URLError, TimeoutError):
        raise EnvironmentVerificationError("environment_api_transport_failed") from None


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    if repository != REPOSITORY or not token.strip():
        print(json.dumps({"result": "blocked", "reason": "environment_audit_context_invalid"}, sort_keys=True))
        return 2
    try:
        result = verify_environment(lambda path: github_fetch(path, token))
    except EnvironmentVerificationError as exc:
        print(json.dumps({"result": "blocked", "reason": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
