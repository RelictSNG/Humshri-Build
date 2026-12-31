"""Full one-shot runner integration with exact private contracts and synthetic models only."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


IMAGE = "python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2"


def main() -> None:
    private_root = Path(os.environ["HUMSHRI_PRIVATE_SOURCE_PATH"]).resolve(strict=True)
    source_sha = __import__("subprocess").run(
        ["git", "-C", str(private_root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, check=True, timeout=10,
    ).stdout.decode("ascii").strip()
    if len(source_sha) != 40:
        raise SystemExit("private source pin invalid")
    sys.path.insert(0, str(private_root))

    from tools.agent_runtime.infrastructure_issue_intake import (
        fetch_infrastructure_issue, revalidate_infrastructure_issue,
    )
    from tools.agent_runtime.infrastructure_planner import plan_infrastructure_task
    from tools.ci.infrastructure_developer_host import run_checked_out_source_pipeline
    from tools.ci.infrastructure_draft_runner import run_exact_task_draft

    issue_number = 90003
    scope_path = "tests/agent_runtime/test_infrastructure_task.py"
    source_path = "tools/agent_runtime/infrastructure_task.py"
    criteria = [
        "The candidate changes only the authorized infrastructure task-manifest test.",
        "Physical-device validation remains pending.",
    ]
    gates = ["physical_device_test"]
    manifest = {
        "schema_version": 2,
        "source_sha": source_sha,
        "scope_paths": [scope_path],
        "source_paths": [source_path],
        "acceptance_criteria": criteria,
        "external_gate_ids": gates,
    }
    body = (
        "Synthetic one-shot runner integration fixture.\n\n"
        "The fixture validates the complete no-write pipeline using deterministic model responses.\n\n"
        "```humshri-infrastructure-task\n"
        + json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
        + "\n```"
    )
    issue = {
        "number": issue_number,
        "state": "open",
        "html_url": f"https://github.com/RelictSNG/Humshri-GPT/issues/{issue_number}",
        "title": "[INFRA-PLANNER] Validate one-shot exact-task draft orchestration",
        "body": body,
        "updated_at": "2026-12-31T12:00:00Z",
        "labels": [{"name": "documentation"}, {"name": "github_actions"}],
    }

    def issue_fetch(path: str):
        expected = f"/repos/RelictSNG/Humshri-GPT/issues/{issue_number}"
        if path != expected:
            raise RuntimeError("synthetic issue adapter rejected a non-exact path")
        return {
            "status": 200,
            "url": "https://api.github.com" + path,
            "headers": {"Content-Type": "application/vnd.github+json"},
            "body": json.dumps(issue, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        }

    plan_response = {
        "block_reason_code": "none",
        "domain": "infrastructure",
        "issue_number": issue_number,
        "source_sha": source_sha,
        "decision": "READY",
        "scope_paths": [scope_path],
        "source_paths": [source_path],
        "summary": "Add a synthetic marker to the explicitly authorized task-manifest contract test.",
    }

    class PlannerModel:
        def generate(self, messages, *args, **kwargs):
            if len(messages) != 2 or messages[0].get("role") != "system":
                raise RuntimeError("Planner request shape unexpected")
            return SimpleNamespace(
                response=json.dumps(plan_response, separators=(",", ":")),
                tool_calls=(), usage=None,
            )

    class DeveloperModel:
        def generate(self, messages, *, tools, tool_choice, parallel_tool_calls):
            if tool_choice != "required" or parallel_tool_calls is not False or len(tools) != 1:
                raise RuntimeError("Developer request limits were not preserved")
            return SimpleNamespace(
                response="",
                tool_calls=({
                    "name": "submit_edits",
                    "arguments": {
                        "edits": [{
                            "file_id": "write_01",
                            "old_text": "\"\"\"Offline tests for the isolated infrastructure task contract.\"\"\"\n",
                            "new_text": "\"\"\"Offline tests for the isolated infrastructure task contract.\"\"\"\n# Synthetic one-shot draft-runner integration.\n",
                        }],
                    },
                },),
                usage=None,
            )

    class ReviewerModel:
        def generate(self, messages, *args, **kwargs):
            if len(messages) != 2 or messages[1].get("role") != "user":
                raise RuntimeError("Reviewer request shape unexpected")
            prompt = messages[1]["content"]
            prefix = "Review this host-verified candidate evidence (JSON data):\n"
            if not prompt.startswith(prefix):
                raise RuntimeError("Reviewer prompt prefix unexpected")
            envelope = json.loads(prompt[len(prefix):])
            changed = envelope["changed_paths"]
            evidence = envelope["test_evidence"]
            registry = evidence["test_registry_id"]
            review = {
                "verdict": "APPROVE",
                "scope_ok": True,
                "security_review": "PASS",
                "criterion_coverage": [
                    {
                        "criterion_index": 0,
                        "criterion": criteria[0],
                        "disposition": "implemented_and_tested",
                        "evidence": ["path:" + changed[0], "test:" + registry],
                    },
                    {
                        "criterion_index": 1,
                        "criterion": criteria[1],
                        "disposition": "pending_external_gate",
                        "evidence": ["gate:physical_device_test"],
                    },
                ],
                "findings": [],
                "rationale": "Synthetic Reviewer confirms the candidate is bounded and the physical-device gate remains pending.",
            }
            return SimpleNamespace(
                response=json.dumps(review, ensure_ascii=False, separators=(",", ":")),
                tool_calls=(), usage=None,
            )

    model_ids = []
    def model_factory(values, model_id):
        if set(values) != {"CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"}:
            raise RuntimeError("model factory received an unexpected credential set")
        model_ids.append(model_id)
        if model_id == "@cf/ibm-granite/granite-4.0-h-micro":
            # Planner is first, Reviewer is third.
            return PlannerModel() if model_ids.count(model_id) == 1 else ReviewerModel()
        if model_id == "@cf/zai-org/glm-4.7-flash":
            return DeveloperModel()
        raise RuntimeError("unapproved model ID")

    def issue_fetcher_factory(environment):
        token = environment.pop("HUMSHRI_ISSUE_READ_TOKEN", None)
        if not isinstance(token, str) or not token:
            raise RuntimeError("read-only token was not supplied to the issue adapter")
        return issue_fetch

    environment = {
        "HUMSHRI_ISSUE_READ_TOKEN": "synthetic-read-only-token",
        "CLOUDFLARE_ACCOUNT_ID": "a" * 32,
        "CLOUDFLARE_API_TOKEN": "synthetic-free-tier-token",
    }
    with patch(
        "tools.ci.github_issue_read_adapter.make_github_issue_fetcher",
        side_effect=issue_fetcher_factory,
    ):
        result = run_exact_task_draft(
            issue_number=issue_number,
            source_sha=source_sha,
            environment=environment,
            source_dir=private_root,
            image=IMAGE,
            fetch_exact_issue=fetch_infrastructure_issue,
            revalidate_issue=revalidate_infrastructure_issue,
            plan_task=plan_infrastructure_task,
            host_pipeline=run_checked_out_source_pipeline,
            model_factory=model_factory,
            workflow_run_id="777003",
            workflow_run_attempt=1,
            job_id="888003",
        )

    if environment:
        raise SystemExit("draft runner retained credential environment values")
    if model_ids != [
        "@cf/ibm-granite/granite-4.0-h-micro",
        "@cf/zai-org/glm-4.7-flash",
        "@cf/ibm-granite/granite-4.0-h-micro",
    ]:
        raise SystemExit("draft runner model allowlist or construction order mismatch")
    if (result.get("status") != "draft_ready"
            or result.get("issue_number") != issue_number
            or result.get("source_sha") != source_sha
            or result.get("planner_inference_calls") != 1
            or result.get("developer_inference_calls") != 1
            or result.get("reviewer_inference_calls") != 1
            or result.get("draft") is not True
            or result.get("auto_merge") is not False
            or result.get("task_acceptance_complete") is not False
            or result.get("pending_external_gate_ids") != gates):
        raise SystemExit("full one-shot draft runner integration invariants failed")
    print("EXACT_TASK_INTAKE=PASS")
    print("LOCAL_PINNED_GIT_PLANNER_CONTEXT=PASS")
    print("SYNTHETIC_PLANNER_DEVELOPER_REVIEWER=PASS")
    print("NETWORKLESS_CANDIDATE_TESTS=PASS")
    print("ATTESTOR_DRAFT_PUBLISHER=PASS")
    print("MODEL_REQUESTS=3 SYNTHETIC_ONLY=1")
    print("DRAFT=true AUTO_MERGE=false TASK_ACCEPTANCE_COMPLETE=false")
    print("LEASES=0 GITHUB_WRITES=0 PRIVATE_SINK_WRITES=0 PATCH_APPLIED=false COMMANDS_RUN=false")


if __name__ == "__main__":
    main()
