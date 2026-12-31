"""Trusted entrypoint for the disabled one-shot infrastructure draft runner."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    try:
        private_root = Path(os.environ["HUMSHRI_PRIVATE_SOURCE_PATH"]).resolve(strict=True)
        request_path = Path("tools/ci/infrastructure-draft-runner-request.json")
        request = json.loads(request_path.read_text(encoding="utf-8"))
        if not isinstance(request, dict) or set(request) != {"request_id", "enabled", "zero_cost_confirmed", "issue_number", "source_sha"}:
            raise ValueError("request shape invalid")
        if request["enabled"] is not True:
            raise ValueError("one-shot request is disabled")
        if request["zero_cost_confirmed"] is not True:
            raise ValueError("explicit zero-cost gate is not enabled")
        if not isinstance(request["request_id"], str) or not request["request_id"].startswith("infra-draft-once-"):
            raise ValueError("request ID invalid")
        if type(request["issue_number"]) is not int or request["issue_number"] < 1:
            raise ValueError("exact issue number invalid")
        source_sha = request["source_sha"]
        if not isinstance(source_sha, str) or len(source_sha) != 40 or any(ch not in "0123456789abcdef" for ch in source_sha):
            raise ValueError("exact source SHA invalid")
        actual = subprocess.run(
            ["git", "-C", str(private_root), "rev-parse", "--verify", "HEAD"],
            capture_output=True, check=True, timeout=10,
        ).stdout.decode("ascii").strip()
        if actual != source_sha:
            raise ValueError("private source checkout differs from request pin")
        if os.environ.get("GITHUB_REF") != "refs/heads/main" or os.environ.get("GITHUB_REPOSITORY") != "RelictSNG/Humshri-Build":
            raise ValueError("trusted main execution context required")

        # Resolve public trusted-host code before adding the exact private source.
        from tools.ci.infrastructure_developer_host import run_checked_out_source_pipeline
        from tools.ci.infrastructure_draft_runner import run_exact_task_draft

        # Import pure contracts from the exact private checkout. The checkout
        # has no persisted Git credentials and is never writable by the worker.
        sys.path.insert(0, str(private_root))
        from tools.agent_runtime.cloudflare_workers_ai import CloudflareWorkersAI
        from tools.agent_runtime.infrastructure_issue_intake import (
            fetch_infrastructure_issue, revalidate_infrastructure_issue,
        )
        from tools.agent_runtime.infrastructure_planner import plan_infrastructure_task

        def model_factory(values, model_id):
            return CloudflareWorkersAI.from_env(
                environ=values, model_id=model_id, max_tokens=1024, timeout_seconds=30,
            )

        result = run_exact_task_draft(
            issue_number=request["issue_number"],
            source_sha=source_sha,
            environment=os.environ,
            source_dir=private_root,
            image="python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2",
            fetch_exact_issue=fetch_infrastructure_issue,
            revalidate_issue=revalidate_infrastructure_issue,
            plan_task=plan_infrastructure_task,
            host_pipeline=run_checked_out_source_pipeline,
            model_factory=model_factory,
            workflow_run_id=os.environ["GITHUB_RUN_ID"],
            workflow_run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),
            job_id=os.environ["GITHUB_JOB"],
        )
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > 16 * 1024:
            raise ValueError("draft metadata exceeds output bound")
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write("## Infrastructure one-shot draft result\\n\\n")
            stream.write("- Result: **draft_ready**\\n")
            stream.write(f"- Exact issue: #{result['issue_number']}\\n")
            stream.write(f"- Exact private source: `{result['source_sha']}`\\n")
            stream.write(f"- Planner / Developer / Reviewer requests: {result['planner_inference_calls']} / {result['developer_inference_calls']} / {result['reviewer_inference_calls']}\\n")
            stream.write(f"- Candidate tests: {result['candidate_tests_run']}\\n")
            stream.write("- Draft: true; auto-merge: false; task acceptance: false.\\n")
            stream.write("- External gates pending: " + ", ".join(result["pending_external_gate_ids"]) + "\\n")
            stream.write("- No lease, issue comment, branch, PR, merge, private sink write, patch application, Developer command, Android build or APK.\\n")
        print("INFRA_DRAFT_RUNNER=PASS")
        print("DRAFT=true AUTO_MERGE=false TASK_ACCEPTANCE_COMPLETE=false")
        return 0
    except Exception as exc:
        code = getattr(exc, "diagnostic_code", None)
        if not isinstance(code, str) or len(code) > 48:
            code = "draft_runner_entrypoint_failed"
        print("INFRA_DRAFT_RUNNER=FAIL")
        print("DIAGNOSTIC_CODE=" + code, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
