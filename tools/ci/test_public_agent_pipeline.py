import json
import os
from pathlib import Path
import re
import unittest
import textwrap
import subprocess
import tempfile

from tools.ci.agent_request import validate_request
from tools.ci.test_project_queue_promotion import PromotionTests
from tools.ci.test_project_ledger_reconcile import LedgerReconciliationTests
from tools.ci.test_project_lifecycle_reconcile import KnownValidatingLifecycleTests
from tools.ci.test_reviewer_rejection_diagnostics import RejectionFeedbackTests


WORKFLOW = Path(".github/workflows/public-agent-pipeline.yml").read_text(encoding="utf-8")
VALIDATION_WORKFLOW = Path(".github/workflows/private-control-plane-validation.yml").read_text(encoding="utf-8")
FIXTURE_WORKFLOW = Path(".github/workflows/automation-fixture.yml").read_text(encoding="utf-8")
MANUAL_PREFLIGHT_WORKFLOW = Path(".github/workflows/manual-agent-no-write-preflight.yml").read_text(encoding="utf-8")


def canonical_baseline_sha():
    source = Path("tools/ci/agent_request.py").read_text(encoding="utf-8")
    match = re.search(r'^BASELINE_SHA = "([0-9a-f]{40})"$', source, re.MULTILINE)
    if match is None:
        raise AssertionError("canonical baseline pin is missing")
    return match.group(1)


def step_block(title):
    start = WORKFLOW.index("- name: " + title)
    end = WORKFLOW.find("\n      - name:", start + 1)
    return WORKFLOW[start:] if end < 0 else WORKFLOW[start:end]


class PublicAgentPipelineContractTests(unittest.TestCase):
    def _terminal_handoff_namespace(self, workflow, marker):
        block = workflow.split(marker, 1)[1]
        script = block.split("python3 - <<'PY'\n", 1)[1].split("\n          PY", 1)[0]
        namespace = {"__name__": "terminal_handoff_contract_test"}
        exec(compile(textwrap.dedent(script), "handoff", "exec"), namespace)
        return namespace

    def test_terminal_handoff_uses_trusted_pipeline_failure_job_without_new_trigger(self):
        self.assertFalse(Path(".github/workflows/lease-v2-finalizer-auto-dispatch.yml").exists())
        block = WORKFLOW.split("  dispatch_failed_lease_finalizer:\n", 1)[1]
        self.assertIn("needs: [gate, agent]", block)
        self.assertIn("always()", block)
        self.assertIn("needs.agent.result == 'failure'", block)
        self.assertIn("needs.agent.result == 'cancelled'", block)
        self.assertIn("actions: write", block)
        self.assertNotIn("actions/checkout", block)
        self.assertNotIn("secrets.", block)
        self.assertNotIn("workflow_run:", WORKFLOW)
        ns = self._terminal_handoff_namespace(WORKFLOW, "Dispatch finalizer after the agent job fails")
        self.assertEqual(ns["dispatch_payload"]("53240720802", "1"),
                         {"ref": "main", "inputs": {"request_id": "after-pipeline-53240720802-1"}, "return_run_details": True})
        for bad in ("foo", "0", "001", "-1", "1;echo", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ns["dispatch_payload"](bad, "1")

    def test_finalizer_waits_for_exact_terminal_attempt_before_private_write(self):
        workflow = Path(".github/workflows/lease-v2-workflow-finalizer.yml").read_text()
        self.assertNotIn("workflow_run:", workflow)
        self.assertLess(workflow.index("Wait for exact upstream pipeline completion"),
                        workflow.index("HUMSHRI_PRIVATE_WRITE_TOKEN"))
        block = workflow.split("Wait for exact upstream pipeline completion", 1)[1].split("Checkout exact private finalizer source", 1)[0]
        self.assertNotIn("secrets.", block)
        ns = self._terminal_handoff_namespace(workflow, "Wait for exact upstream pipeline completion")
        repo = {"full_name": "RelictSNG/Humshri-Build"}
        run = {
            "id": 53240720802, "run_attempt": 1,
            "name": "Humshri private agent pipeline (single-runner, no private artifacts)",
            "workflow_id": 469439580, "path": ".github/workflows/public-agent-pipeline.yml",
            "event": "push", "status": "completed", "conclusion": "failure",
            "head_branch": "main", "head_sha": "a" * 40,
            "repository": repo, "head_repository": repo,
        }
        values = iter([{**run, "status": "in_progress", "conclusion": None}, run])
        calls = []
        def fetch(path):
            calls.append(path)
            return next(values)
        self.assertEqual(ns["wait_for_terminal"]("after-pipeline-53240720802-1", fetch, lambda _: None, tries=2), (53240720802, 1))
        self.assertEqual(len(calls), 2)
        for change in (
            {"workflow_id": 42}, {"event": "pull_request"}, {"head_branch": "attacker"},
            {"head_repository": {"full_name": "attacker/fork"}}, {"conclusion": "success"},
            {"run_attempt": 2}, {"id": True}, {"head_sha": "bad"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                ns["wait_for_terminal"]("after-pipeline-53240720802-1", lambda _: {**run, **change}, lambda _: None, tries=1)
        with self.assertRaises(ValueError):
            ns["wait_for_terminal"]("after-pipeline-53240720802-1",
                                     lambda _: {**run, "status": "in_progress", "conclusion": None}, lambda _: None, tries=1)

    def test_leased_run_without_publication_fails_and_dispatches_cleanup(self):
        block = step_block("Require publication for an acquired lease")
        self.assertIn("always() && steps.lease.outputs.lease_acquired == 'true'", block)
        self.assertIn("exit 1", block)
        script = textwrap.dedent(block.split("run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as tmp:
            status = Path(tmp) / "status"
            for state in ("published", "blocked", "review_rejected", "leased_v2", "unknown"):
                status.write_text(state)
                result = subprocess.run(["bash", "-c", script], env={**os.environ, "STATE_DIR": tmp},
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0 if state == "published" else 1, state)
        self.assertIn("needs.agent.result == 'failure'", WORKFLOW)

    def test_valid_negative_review_records_bounded_private_feedback(self):
        block = step_block("Record safe Reviewer failure code in private checkpoint")
        self.assertIn("steps.reviewer.outcome == 'success'", block)
        self.assertIn("reviewer_semantic_rejection", block)
        self.assertIn("reviewer_rejection_diagnostics", block)
        self.assertIn("assert_no_secret_material", block)

    def test_private_reviewer_checkpoint_accepts_allowlisted_reviewer_error(self):
        block = step_block("Record safe Reviewer failure code in private checkpoint")
        self.assertIn("(ValueError|ReviewerError)", block)
        self.assertIn("reviewer_[a-z0-9_]{1,64}", block)

    def test_private_finalizer_invocation_remains_schedule_or_workflow_dispatch(self):
        self.assertFalse(Path(".github/workflows/lease-v2-finalizer-push-dispatch.yml").exists())
        finalizer = Path(".github/workflows/lease-v2-workflow-finalizer.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", finalizer)
        self.assertNotIn("push:", finalizer)

    def test_finalizer_one_shot_request_is_disabled_and_exactly_pinned(self):
        request = json.loads(Path("tools/ci/lease-v2-finalizer-request.json").read_text(encoding="utf-8"))
        pipeline = json.loads(Path("tools/ci/public-agent-pipeline-request.json").read_text(encoding="utf-8"))
        self.assertEqual(set(request), {"request_id", "enabled", "private_source_sha"})
        self.assertIs(request["enabled"], False)
        self.assertRegex(request["request_id"], r"^lease-v2-finalizer-[0-9]{8}-[0-9]{3}$")
        self.assertEqual(request["private_source_sha"], pipeline["source_sha"])
        finalizer = Path(".github/workflows/lease-v2-workflow-finalizer.yml").read_text(encoding="utf-8")
        dispatcher = Path(".github/workflows/lease-v2-finalizer-dispatcher.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", finalizer)
        self.assertNotIn("push:", finalizer)
        self.assertIn("actions: write", dispatcher)
        self.assertIn('"tools/ci/lease-v2-finalizer-request.json"', dispatcher)
        self.assertIn('WORKFLOW_ID: "473834716"', dispatcher)
        self.assertIn("disabled_inactivity", dispatcher)
        self.assertIn('"return_run_details": True', dispatcher)
        self.assertIn("/dispatches", dispatcher)
        self.assertIn("FINALIZER_DISPATCH_RUN_ID=", dispatcher)
        self.assertIn("ref: " + pipeline["source_sha"], finalizer)
        self.assertIn("EXPECTED_PRIVATE_SOURCE_SHA: " + pipeline["source_sha"], finalizer)

    def test_execution_request_requires_explicit_boolean_and_fails_closed(self):
        base = {
            "source_ref": "main",
            "source_sha": "a" * 40,
            "application_baseline_ref": "ci/humshri-0045-baseline",
            "application_baseline_sha": canonical_baseline_sha(),
        }
        disabled = dict(base, execute=False)
        enabled = dict(base, execute=True)
        self.assertFalse(validate_request(disabled))
        self.assertTrue(validate_request(enabled))
        for invalid in (
            dict(base),
            dict(base, execute=None),
            dict(base, execute="false"),
            dict(base, execute=0),
            {**disabled, "unexpected": True},
            {**disabled, "source_sha": "not-a-sha"},
            {**disabled, "application_baseline_sha": "30ac49c57c9575a587b18b5d167bfddacacdcece"},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_request(invalid)


    def test_live_pipeline_and_validation_share_source_sha_and_fixture_is_independent(self):
        def read_request(name):
            return json.loads((Path("tools/ci") / name).read_text(encoding="utf-8"))

        pipeline = read_request("public-agent-pipeline-request.json")
        validation = read_request("control-plane-validation-request.json")
        fixture = read_request("automation-fixture-request.json")
        queue = read_request("public-queue-dry-run-request.json")

        self.assertIs(type(pipeline.get("execute")), bool)
        expected_sha = pipeline["source_sha"]
        manual_preflight = Path(".github/workflows/manual-agent-no-write-preflight.yml").read_text(encoding="utf-8")
        self.assertIn('"source_sha": "' + expected_sha + '"', manual_preflight)
        self.assertRegex(expected_sha, r"^[0-9a-f]{40}$")
        baseline_sha = canonical_baseline_sha()
        self.assertEqual(pipeline["source_sha"], expected_sha)
        validation_ref = validation.get("source_ref")
        if validation_ref == pipeline.get("source_ref") == "main":
            # Production validation and the live pipeline must share the same
            # trusted main commit.
            self.assertEqual(validation["expected_sha"], expected_sha)
        else:
            # An explicitly named validation/* ref is a one-off offline test
            # candidate; it must never move the live pipeline or queue source pin.
            self.assertIsInstance(validation_ref, str)
            self.assertRegex(validation_ref, r"^validation/[A-Za-z0-9._/-]+$")
            self.assertRegex(validation["expected_sha"], r"^[0-9a-f]{40}$")
            self.assertNotEqual(validation["expected_sha"], expected_sha)
        # The offline fixture intentionally validates an arbitrary candidate SHA;
        # it must not rewrite the live pipeline's trusted source pin.
        self.assertRegex(fixture["private_source_sha"], r"^[0-9a-f]{40}$")
        self.assertIsInstance(queue["source_sha"], str)
        self.assertRegex(queue["source_sha"], r"^[0-9a-f]{40}$")
        if pipeline["execute"]:
            self.assertEqual(queue["source_sha"], expected_sha)
            self.assertEqual(queue["application_baseline_sha"], baseline_sha)
        else:
            # The read-only queue dry-run retains its own exact historical
            # source/baseline validation attestation while live execution is disabled.
            self.assertRegex(queue["application_baseline_sha"], r"^[0-9a-f]{40}$")
            self.assertRegex(queue["validation_run_id"], r"^[1-9][0-9]{0,19}$")
            self.assertFalse(queue["validation_pending"])
        self.assertIsInstance(queue.get("validation_pending"), bool)
        self.assertEqual(pipeline["application_baseline_sha"], baseline_sha)
        self.assertEqual(validation["application_baseline_sha"], baseline_sha)
        self.assertRegex(queue["validation_run_id"], r"^[1-9][0-9]{0,19}$")
        self.assertRegex(queue["validation_workflow_sha"], r"^[0-9a-f]{40}$")
        self.assertTrue(queue["validation_artifact_name"].startswith("Humshri-Control-Plane-Validation-"))

    def test_dispatcher_pin_matches_exact_production_source(self):
        from tools.project_dispatcher_preflight import EXPECTED_PRIVATE_SOURCE_SHA
        from tools.repository_guardian import extract_sync_shas

        pipeline = json.loads(Path("tools/ci/public-agent-pipeline-request.json").read_text())
        self.assertEqual(EXPECTED_PRIVATE_SOURCE_SHA, pipeline["source_sha"])
        self.assertEqual(
            extract_sync_shas(Path("README.md").read_text()),
            (pipeline["source_sha"], pipeline["application_baseline_sha"]),
        )

    def test_queue_workflow_baseline_guard_matches_canonical_pin(self):
        workflow = Path(".github/workflows/public-queue-dry-run.yml").read_text(encoding="utf-8")
        self.assertIn('if request["application_baseline_sha"] != "' + canonical_baseline_sha() + '":', workflow)

    def test_live_pipeline_baseline_guard_matches_canonical_pin(self):
        self.assertIn('if request["application_baseline_sha"] != "' + canonical_baseline_sha() + '":', WORKFLOW)
    def test_all_preflight_source_pins_match_canonical_pipeline_pin(self):
        def read_request(name):
            return json.loads((Path("tools/ci") / name).read_text(encoding="utf-8"))

        pipeline = read_request("public-agent-pipeline-request.json")
        validation = read_request("control-plane-validation-request.json")
        planner = read_request("planner-only-preflight-request.json")
        queue = read_request("public-queue-dry-run-request.json")
        expected_sha = pipeline["source_sha"]

        validation_ref = validation.get("source_ref")
        if validation_ref == "main":
            self.assertEqual(validation["expected_sha"], expected_sha)
        else:
            # Explicit validation/* refs are one-off offline candidates and
            # must not move production pins or authorize live queue execution.
            self.assertIsInstance(validation_ref, str)
            self.assertRegex(validation_ref, r"^validation/[A-Za-z0-9._/-]+$")
            self.assertRegex(validation["expected_sha"], r"^[0-9a-f]{40}$")
            self.assertNotEqual(validation["expected_sha"], expected_sha)
        if planner["enabled"]:
            self.assertEqual(planner["source_sha"], expected_sha)
        else:
            self.assertRegex(planner["source_sha"], r"^[0-9a-f]{40}$")
        if pipeline["execute"]:
            self.assertEqual(queue["source_sha"], expected_sha)
        else:
            self.assertRegex(queue["source_sha"], r"^[0-9a-f]{40}$")
            self.assertFalse(queue["validation_pending"])
        if planner["enabled"]:
            self.assertTrue(
                os.environ.get("GITHUB_HEAD_REF", "").startswith("run/planner-only-no-write-"),
                "only a dedicated one-shot Planner authorization branch may enable Planner",
            )
            self.assertRegex(
                planner["request_id"],
                r"^planner-only-[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]{4,}$",
            )
            self.assertEqual(planner["mode"], "planner_only_no_write")
        else:
            self.assertFalse(planner["enabled"], "Planner request must be disabled at rest")

        match = re.search(r'"source_sha":\s*"([0-9a-f]{40})"', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIsNotNone(match, "manual preflight must contain one explicit reviewed source pin")
        self.assertEqual(match.group(1), expected_sha)

    def test_manual_preflight_extracts_only_allowlisted_safe_diagnostic_codes(self):
        for code in (
            "http_[1-5][0-9]{2}", "http_error", "transport_failure",
            "request_invalid", "response_too_large", "malformed_json",
            "unsuccessful_envelope", "invalid_result", "invalid_choices",
            "invalid_message", "invalid_tool_call_list", "invalid_function_shape", "invalid_function_name",
            "tool_arguments_too_large", "malformed_tool_arguments", "invalid_tool_arguments",
            "missing_tool_arguments", "null_tool_arguments",
            "non_object_tool_arguments_array", "non_object_tool_arguments_scalar",
            "openai_compatible_tool_arguments_string_scalar",
            "openai_compatible_tool_arguments_number_scalar",
            "openai_compatible_tool_arguments_boolean_scalar",
            "invalid_native_tool_call_shape", "invalid_native_tool_call_fields", "invalid_response",
            "invalid_usage", "empty_response",
            "post_read_tool_call_count_invalid", "post_read_tool_call_shape_invalid",
            "post_read_tool_name_invalid",
        ):
            with self.subTest(code=code):
                self.assertIn(code, MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("private diagnostics withheld", MANUAL_PREFLIGHT_WORKFLOW)

    def test_preflight_uploads_sanitized_artifact_even_after_failure(self):
        create_step = MANUAL_PREFLIGHT_WORKFLOW.split(
            "- name: Create sanitized diagnostic artifact", 1
        )[1].split("- name: Upload sanitized diagnostic artifact", 1)[0]
        upload_step = MANUAL_PREFLIGHT_WORKFLOW.split(
            "- name: Upload sanitized diagnostic artifact", 1
        )[1]
        self.assertIn("if: always()", create_step)
        self.assertIn('"schema_version": 1', create_step)
        self.assertIn('"planner_safe_diagnostic": diagnostic', create_step)
        self.assertIn('"developer_ran": False', create_step)
        self.assertIn('"lease_acquired": False', create_step)
        self.assertIn('"private_write_token_used": False', create_step)
        self.assertIn("actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02", upload_step)
        self.assertIn("retention-days: 14", upload_step)
        self.assertIn("if: always()", upload_step)
        for forbidden_key in ('"issue_number":', '"task_id":', '"model_output":', '"tool_arguments":', '"private_stderr":'):
            with self.subTest(forbidden_key=forbidden_key):
                self.assertNotIn(forbidden_key, create_step)

    def test_manual_preflight_exposes_only_allowlisted_planner_block_reasons(self):
        for reason in (
            "empty_write_scope", "empty_source_context", "scope_outside_agent_allowlist",
            "protected_path_in_scope", "source_path_outside_agent_allowlist",
            "protected_source_path", "high_risk_requires_infrastructure_gate",
            "infrastructure_task_requires_dedicated_gate", "model_decision_blocked",
        ):
            with self.subTest(reason=reason):
                self.assertIn(reason, MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('base64.b64decode(values["plan_json_b64"], validate=True)', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('output.write("planner_decision=" + decision + "\\n")', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('output.write("planner_block_reasons="', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("planner_source_context_recovery_selected_count", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('"planner_decision": os.environ.get("PLANNER_DECISION", "not_available")', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('"planner_block_reasons": os.environ.get("PLANNER_BLOCK_REASONS", "not_available")', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("Planner block reasons (safe enum)", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertNotIn('plan.get("summary")', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertNotIn('plan.get("scope_paths")', MANUAL_PREFLIGHT_WORKFLOW)

    def test_manual_preflight_requires_explicit_enabled_request_before_private_checkout(self):
        self.assertIn("workflow_dispatch:", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("push:", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("branches: [main]", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('"tools/ci/planner-only-preflight-request.json"', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('request["source_sha"] != os.environ["PINNED_SOURCE_SHA"]', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("authorize_planner_only:", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("AUTHORIZE_PLANNER_ONLY: ${{ inputs.authorize_planner_only }}", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('GITHUB_EVENT_NAME: ${{ github.event_name }}', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('if event_name == "push":', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('if not request["enabled"]:', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn('if request["enabled"]:', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("run_planner=false", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("run_planner=true", MANUAL_PREFLIGHT_WORKFLOW)
        push_noop = MANUAL_PREFLIGHT_WORKFLOW.split('if event_name == "push":', 1)[1].split('if request["enabled"]:', 1)[0]
        self.assertIn('if not request["enabled"]:', push_noop)
        self.assertIn("run_planner=false", push_noop)
        self.assertLess(push_noop.index('if not request["enabled"]:'), push_noop.index('if os.environ.get("FIXTURE_ACCEPTED") != "true":'))
        self.assertIn('FIXTURE_ACCEPTED: ${{ vars.HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED }}', MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("vars.HUMSHRI_AGENT_PIPELINE_ENABLED != 'true'", MANUAL_PREFLIGHT_WORKFLOW)
        lines = MANUAL_PREFLIGHT_WORKFLOW.splitlines()
        for step in (
            "Initialize private ephemeral workspace",
            "Set up Python 3.12",
            "Checkout exact private process source (read-only)",
            "Checkout exact application baseline (read-only)",
            "Verify exact checkouts and credential cleanup",
        ):
            with self.subTest(step=step):
                step_start = lines.index("      - name: " + step)
                step_end = next((i for i in range(step_start + 1, len(lines)) if lines[i].startswith("      - name:")), len(lines))
                block = chr(10).join(lines[step_start:step_end])
                self.assertIn("if: steps.intent.outputs.run_planner == 'true'", block)
        self.assertIn("if: steps.queue.outputs.task_ready == 'true'", MANUAL_PREFLIGHT_WORKFLOW)

    def test_manual_preflight_is_planner_only_and_never_invokes_developer(self):
        for forbidden in (
            "run_developer_agent",
            "run_candidate_bundle",
            "prepare_candidate",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("immediately after Planner", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("Developer: **not run**", MANUAL_PREFLIGHT_WORKFLOW)
        self.assertIn("Lease acquired: **false**", MANUAL_PREFLIGHT_WORKFLOW)
    def test_trusted_runner_and_global_serialization(self):
        self.assertIn("workflow_dispatch:", WORKFLOW)
        self.assertIn("schedule:", WORKFLOW)
        self.assertIn('cron: "7,22,37,52 * * * *"', WORKFLOW)
        self.assertIn("  gate:", WORKFLOW)
        self.assertIn("needs: gate", WORKFLOW)
        self.assertIn("needs.gate.outputs.execute == 'true'", WORKFLOW)
        self.assertLess(WORKFLOW.index("Validate execution intent before any agent work"), WORKFLOW.index("Checkout exact private process source (read-only)"))
        self.assertIn("github.event_name == 'workflow_dispatch'", WORKFLOW)
        self.assertIn("github.event_name == 'schedule'", WORKFLOW)
        self.assertIn("github.repository == 'RelictSNG/Humshri-Build'", WORKFLOW)
        self.assertIn("github.ref == 'refs/heads/main'", WORKFLOW)
        self.assertIn("vars.HUMSHRI_ZERO_COST_CONFIRMED == 'true'", WORKFLOW)
        self.assertIn("vars.HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED == 'true'", WORKFLOW)
        self.assertIn("vars.HUMSHRI_AGENT_PIPELINE_ENABLED == 'true'", WORKFLOW)
        self.assertIn("group: humshri-agent-global", WORKFLOW)
        self.assertIn("cancel-in-progress: false", WORKFLOW)
        self.assertNotRegex(WORKFLOW, r"(?m)^\s+(pull_request|pull_request_target|issues):")


    def test_v2_pipeline_stages_no_longer_require_migration_flag(self):
        self.assertNotIn("HUMSHRI_LEASE_V2_DOWNSTREAM_ENABLED", WORKFLOW)
        for entrypoint in (
            "run_issue_lease_v2",
            "run_issue_lease_renew",
            "run_developer_agent",
            "run_agent_attestor",
            "run_draft_pr_publisher",
        ):
            with self.subTest(entrypoint=entrypoint):
                self.assertIn(entrypoint, WORKFLOW)

    def test_required_credentials_are_checked_before_private_checkout_and_lease(self):
        credentials = step_block("Verify required agent credentials are present (never print values)")
        for name in (
            "HUMSHRI_SOURCE_READ_TOKEN",
            "HUMSHRI_PRIVATE_WRITE_TOKEN",
            "HUMSHRI_PROJECTS_TOKEN",
            "CLOUDFLARE_ACCOUNT_ID",
            "CLOUDFLARE_API_TOKEN",
        ):
            with self.subTest(name=name):
                self.assertIn(name, credentials)
        self.assertIn("Required agent credential is missing", credentials)
        self.assertIn("values were not printed", credentials)
        self.assertLess(WORKFLOW.index("Verify required agent credentials"), WORKFLOW.index("Checkout trusted public workflow helpers"))
        self.assertLess(WORKFLOW.index("Verify required agent credentials"), WORKFLOW.index("Acquire task-bound schema-v2 lease before Planner"))

    def test_offline_control_plane_tests_run_before_task_selection(self):
        tests = step_block("Run trusted offline control-plane and Project reconciliation tests")
        self.assertIn("python3 -m compileall", tests)
        self.assertIn("python3 -m unittest tools.ci.test_public_agent_pipeline", tests)
        self.assertNotIn("HUMSHRI_PRIVATE_WRITE_TOKEN", tests)
        self.assertNotIn("CLOUDFLARE_API_TOKEN", tests)
        self.assertLess(
            WORKFLOW.index("Run trusted offline control-plane and Project reconciliation tests"),
            WORKFLOW.index("Select one canonical registry-approved task"),
        )

    def test_project_ready_gate_precedes_lease_acquisition(self):
        preflight = step_block("Prepare canonical Project Ready card and run read-only preflight")
        reconcile = step_block("Reconcile private Project ledger with exact CAS snapshot")
        project_gate = step_block("Attest private Project ledger and schedule task")
        lease = step_block("Acquire task-bound schema-v2 lease before Planner")
        self.assertIn("project_dispatch_registry", preflight)
        self.assertIn("project_queue_promotion", preflight)
        self.assertIn("project_lifecycle_reconcile", preflight)
        self.assertIn("project_dispatcher_preflight.py", preflight)
        self.assertIn("project_ledger_reconcile", reconcile)
        self.assertIn("HUMSHRI_PRIVATE_WRITE_TOKEN", reconcile)
        self.assertNotIn("HUMSHRI_PRIVATE_WRITE_TOKEN", preflight)
        self.assertNotIn("HUMSHRI_PRIVATE_WRITE_TOKEN", project_gate)
        self.assertIn("project_ledger_attestation", project_gate)
        self.assertIn("HUMSHRI_PROJECT_LEDGER_ATTESTATION_PATH", project_gate)
        self.assertIn("project_orchestrator_preflight", project_gate)
        self.assertIn('report.get("execution_authorized") is not False', project_gate)
        self.assertIn('report["project_gate_open"] is True', project_gate)
        self.assertIn('report["ledger_gate_open"] is True', project_gate)
        self.assertIn('report["ledger_match_count"] == report["eligible_task_count"]', project_gate)
        self.assertIn('report["ledger_blocked_count"] == 0', project_gate)
        self.assertIn("HUMSHRI_PROJECTS_TOKEN", reconcile)
        self.assertIn("if: steps.queue.outputs.task_ready == 'true'", preflight)
        self.assertIn("if: steps.queue.outputs.task_ready == 'true'", reconcile)
        self.assertIn("steps.project_gate.outputs.project_ready == 'true'", lease)
        self.assertIn("project_dispatcher_preflight", lease)
        self.assertIn("project_ledger_attestation", lease)
        self.assertIn("project_orchestrator_preflight", lease)
        self.assertIn("LEASE_PRECHECK_PROJECT_LEDGER_GATE=PASS", lease)
        self.assertIn("EXPECTED_PRIVATE_SOURCE_SHA: ${{ steps.request.outputs.source_sha }}", lease)
        self.assertIn("project_dispatch_registry_diagnostic", lease)
        self.assertIn("project_ledger_attestation_diagnostic", lease)
        self.assertIn("HUMSHRI_PRIVATE_SOURCE_PATH", lease)
        self.assertLess(WORKFLOW.index("Prepare canonical Project Ready card"), WORKFLOW.index("Reconcile private Project ledger"))
        self.assertLess(WORKFLOW.index("Reconcile private Project ledger"), WORKFLOW.index("Attest private Project ledger"))
        self.assertLess(WORKFLOW.index("Attest private Project ledger"), WORKFLOW.index("Acquire task-bound schema-v2 lease before Planner"))

    def test_ledger_reconciliation_reports_only_sanitized_counter_codes(self):
        source = Path("tools/project_ledger_reconcile.py").read_text(encoding="utf-8")
        self.assertIn("project_snapshot_blocked_", source)
        self.assertIn("safe_value = str(value)", source)
        self.assertNotIn("issue[\"title\"]", source.split("def main()", 1)[1])

    def test_checked_in_execution_request_matches_exact_pinned_schema(self):
        request = json.loads(Path("tools/ci/public-agent-pipeline-request.json").read_text(encoding="utf-8"))
        # Both an explicit maintenance pause and active intent are valid; malformed
        # pins/flags are still rejected by the exact fail-closed validator.
        self.assertIs(type(request["execute"]), bool)
        self.assertIs(validate_request(request), request["execute"])

    def test_live_agent_pipeline_requires_fixture_acceptance(self):
        self.assertIn("vars.HUMSHRI_AUTOMATION_FIXTURE_ACCEPTED == 'true'", WORKFLOW)
        self.assertIn("HUMSHRI_ZERO_COST_CONFIRMED", WORKFLOW)
        self.assertIn("HUMSHRI_AGENT_PIPELINE_ENABLED", WORKFLOW)

    def test_offline_fixture_has_no_real_build_or_provider_credentials(self):
        for forbidden in (
            "gradle", "gradlew", "setup-android", "setup-java",
            "HUMSHRI_PRIVATE_WRITE_TOKEN", "CLOUDFLARE_API_TOKEN", "GEMINI_API_KEY",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden.lower(), FIXTURE_WORKFLOW.lower())
        self.assertIn("--network none", FIXTURE_WORKFLOW)
        self.assertIn("--read-only", FIXTURE_WORKFLOW)
        self.assertIn("persist-credentials: false", FIXTURE_WORKFLOW)
        self.assertIn("simulated_draft_pr", FIXTURE_WORKFLOW)
        self.assertIn("real_github_writes", FIXTURE_WORKFLOW)
        self.assertIn("android_build_invoked", FIXTURE_WORKFLOW)
        self.assertIn("python -m unittest discover -s tests -v", FIXTURE_WORKFLOW)
        self.assertIn("Confirm private automation diff skips Android smoke", FIXTURE_WORKFLOW)
        self.assertIn("fetch-depth: 0", FIXTURE_WORKFLOW)

    def test_pipeline_summary_exports_only_allowlisted_planner_diagnostics(self):
        summary = step_block("Public-safe pipeline summary")
        for code in (
            "insufficient_verified_context", "requirements_ambiguous", "requirements_conflict",
            "unsafe_scope", "missing_dependency", "external_dependency", "empty_write_scope",
            "empty_source_context", "scope_outside_agent_allowlist", "protected_path_in_scope",
            "source_path_outside_agent_allowlist", "protected_source_path",
            "high_risk_requires_infrastructure_gate", "infrastructure_task_requires_dedicated_gate",
            "model_decision_blocked",
        ):
            with self.subTest(code=code):
                self.assertIn(code, summary)
        self.assertIn('base64.b64decode(values["plan_json_b64"], validate=True)', summary)
        self.assertIn('plan.get("block_reason_code")', summary)
        self.assertIn('plan.get("block_reasons")', summary)
        self.assertIn("not isinstance(plan, dict)", summary)
        self.assertIn("not isinstance(decision, str)", summary)
        self.assertNotIn('plan.get("summary")', summary)
        self.assertNotIn('plan.get("scope_paths")', summary)
        self.assertNotIn('plan.get("source_paths")', summary)
        self.assertIn('plan.get("source_context_diagnostic", "not_available")', summary)
        self.assertIn('plan.get("source_context_read_diagnostic", "not_available")', summary)
        self.assertIn('plan.get("source_context_recovery_diagnostic", "not_available")', summary)
        self.assertIn("allowed_source_context", summary)
        self.assertIn("allowed_source_read", summary)
        self.assertIn("allowed_recovery", summary)
        self.assertIn("counts[0] > 20", summary)
        self.assertIn("counts[1] > 20", summary)
        self.assertIn("counts[2] > 4", summary)
        self.assertIn("source_context_recovery_attempted", summary)
        self.assertIn("source_context_recovery_root_category", summary)
        self.assertIn("source_context_recovery_root_source", summary)
        self.assertIn("source_context_recovery_listing_count", summary)
        self.assertIn("source_context_recovery_scope_match_count", summary)
        self.assertIn("allowed_root_categories", summary)
        self.assertIn("allowed_root_sources", summary)

    def test_private_artifacts_are_never_uploaded(self):
        self.assertNotIn("actions/upload-artifact", WORKFLOW)
        self.assertNotIn("candidate_artifact", WORKFLOW)
        self.assertNotIn("test_evidence_artifact", WORKFLOW)
        self.assertIn("actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333", WORKFLOW)
        self.assertIn("Humshri-Control-Plane-Validation", WORKFLOW)
        self.assertIn("No private candidate, issue text, plan, test evidence or raw logs were uploaded", WORKFLOW)

    def test_private_process_and_baseline_are_pinned_to_attestation(self):
        self.assertIn("public-agent-pipeline-request.json", WORKFLOW)
        self.assertIn("private-control-plane-validation.yml", WORKFLOW)
        self.assertIn("CONTROL_PLANE_VALIDATION.json", WORKFLOW)
        self.assertIn('report.get("private_source_sha") == os.environ["EXPECTED_SOURCE_SHA"]', WORKFLOW)
        self.assertIn('report.get("application_baseline_sha") == os.environ["EXPECTED_BASELINE_SHA"]', WORKFLOW)
        self.assertIn('report.get("network") == "disabled"', WORKFLOW)
        self.assertIn('report.get("secrets_mounted") is False', WORKFLOW)
        self.assertIn("persist-credentials: false", WORKFLOW)

    def test_validation_attestation_is_refreshed_and_freshness_bounded(self):
        self.assertIn('cron: "31 2 * * *"', VALIDATION_WORKFLOW)
        self.assertIn('if [[ "$GITHUB_EVENT_NAME" == "push" || "$GITHUB_EVENT_NAME" == "schedule" ]]; then', VALIDATION_WORKFLOW)
        self.assertIn("retention-days: 30", VALIDATION_WORKFLOW)
        self.assertIn("status=success&per_page=20", WORKFLOW)
        self.assertIn('run.get("event") not in {"push", "schedule"}', WORKFLOW)
        self.assertIn("timedelta(hours=48)", WORKFLOW)
        self.assertIn('item.get("expired") is False', WORKFLOW)

    def test_sensitive_outputs_stay_under_runner_temp(self):
        self.assertIn('STATE_DIR=$RUNNER_TEMP/humshri-private-state', WORKFLOW)
        self.assertIn('chmod 700 "$RUNNER_TEMP/humshri-private-state"', WORKFLOW)
        self.assertEqual(WORKFLOW.count("GITHUB_STEP_SUMMARY"), 5)
        self.assertIn('head -c 2048 "$STATE_DIR/developer.summary"', WORKFLOW)
        developer_failure = step_block("Generate bounded Developer proposal (Cloudflare only)")
        self.assertIn('printf \'Developer safe diagnostic: \'', developer_failure)
        self.assertIn('head -c 512 "$STATE_DIR/developer.summary"', developer_failure)
        self.assertIn('echo "Developer safe diagnostic: unavailable"', developer_failure)
        planner_failure = step_block("Create bounded plan (Cloudflare only)")
        self.assertIn('printf \'Planner safe diagnostic: \'', planner_failure)
        self.assertIn('tail -c 512 "$STATE_DIR/plan.summary"', planner_failure)
        self.assertIn('echo "Planner safe diagnostic: unavailable"', planner_failure)
        self.assertIn('echo "task_ready=false" >> "$GITHUB_OUTPUT"', WORKFLOW)
        self.assertIn('echo "task_ready=true" >> "$GITHUB_OUTPUT"', WORKFLOW)
        self.assertNotRegex(WORKFLOW, r'echo "(?:issue_number|plan_json_b64|proposal_json_b64|review_evidence_json_b64)=')
        self.assertNotIn("HUMSHRI_OUTPUT_PATH: ${{ github", WORKFLOW)
        self.assertIn("HUMSHRI_OUTPUT_PATH: ${{ runner.temp }}/humshri-private-state", WORKFLOW)
        self.assertIn("HUMSHRI_SUMMARY_PATH: ${{ runner.temp }}/humshri-private-state", WORKFLOW)

    def test_provider_and_write_credentials_are_stage_scoped(self):
        self.assertEqual(WORKFLOW.count("CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}"), 4)
        self.assertNotIn("GEMINI_API_KEY", WORKFLOW)
        self.assertEqual(WORKFLOW.count("GITHUB_TOKEN: ${{ secrets.HUMSHRI_PRIVATE_WRITE_TOKEN }}"), 6)
        self.assertIn("GITHUB_TOKEN: ${{ secrets.HUMSHRI_SOURCE_READ_TOKEN }}", WORKFLOW)
        planner = step_block("Create bounded plan (Cloudflare only)")
        developer = step_block("Generate bounded Developer proposal (Cloudflare only)")
        reviewer = step_block("Review candidate with independent Granite model via Cloudflare Workers AI")
        candidate = step_block("Run exact candidate Android unit tests offline (no secrets)")
        for block in (planner, developer):
            self.assertIn("CLOUDFLARE_API_TOKEN", block)
            self.assertNotIn("GEMINI_API_KEY", block)
            self.assertNotIn("HUMSHRI_PRIVATE_WRITE_TOKEN", block)
        self.assertIn("CLOUDFLARE_API_TOKEN", reviewer)
        self.assertIn("CLOUDFLARE_ACCOUNT_ID", reviewer)
        self.assertNotIn("GEMINI_API_KEY", reviewer)
        self.assertNotIn("HUMSHRI_PRIVATE_WRITE_TOKEN", reviewer)
        self.assertNotIn("HUMSHRI_SOURCE_READ_TOKEN", reviewer)
        for block in (candidate,):
            for credential in ("HUMSHRI_PRIVATE_WRITE_TOKEN", "HUMSHRI_SOURCE_READ_TOKEN", "CLOUDFLARE_API_TOKEN", "GEMINI_API_KEY"):
                self.assertNotIn(credential, block)
        write_stages = (
            "Acquire task-bound schema-v2 lease before Planner",
            "Renew lease before candidate environment setup",
            "Renew lease before candidate tests",
            "Renew lease before independent review",
            "Attest exact test and review evidence (private write token only)",
            "Publish only the exact reviewed candidate as a private Draft PR",
        )
        for title in write_stages:
            block = step_block(title)
            self.assertIn("HUMSHRI_PRIVATE_WRITE_TOKEN", block)
            self.assertNotIn("CLOUDFLARE_API_TOKEN", block)
            self.assertNotIn("GEMINI_API_KEY", block)

    def test_secret_bearing_stages_are_skipped_when_upstream_gate_is_false(self):
        required_gates = (
            "if: steps.queue.outputs.task_ready == 'true'",
            "if: steps.queue.outputs.task_ready == 'true' && steps.project_gate.outputs.project_ready == 'true'",
            "if: steps.plan.outputs.plan_ready == 'true'",
            "if: steps.lease.outputs.lease_acquired == 'true'",
            "if: steps.developer.outputs.proposal_ready == 'true'",
            "if: steps.bundle.outputs.bundle_ready == 'true'",
            "if: steps.renew_setup.outputs.lease_renewed == 'true'",
            "if: steps.renew_test.outputs.lease_renewed == 'true'",
            "if: steps.candidate_tests.outputs.tests_passed == 'true'",
            "if: steps.renew_review.outputs.lease_renewed == 'true'",
            "if: steps.reviewer.outputs.review_approved == 'true'",
            "if: steps.attestor.outputs.attested == 'true'",
        )
        for gate in required_gates:
            with self.subTest(gate=gate):
                self.assertIn(gate, WORKFLOW)

    def test_candidate_execution_is_networkless_and_credential_free(self):
        candidate = WORKFLOW.split("Run exact candidate Android unit tests offline (no secrets)")[1].split("Renew lease before independent review")[0]
        self.assertIn("--network none", candidate)
        self.assertIn("--read-only", candidate)
        self.assertIn("--cap-drop ALL", candidate)
        self.assertIn("secrets_mounted", candidate)
        self.assertIn('"secrets_mounted": False', candidate)
        self.assertNotIn('tee "$STATE_DIR/candidate-gradle.log"', candidate)
        self.assertIn('> "$STATE_DIR/candidate-gradle.log" 2>&1', candidate)
        self.assertNotIn("GITHUB_TOKEN", candidate)
        self.assertNotIn("CLOUDFLARE_API_TOKEN", candidate)
        self.assertNotIn("GEMINI_API_KEY", candidate)

    def test_only_canonical_queue_can_choose_task(self):
        self.assertIn("python3 -m tools.agent_runtime.run_issue_queue", WORKFLOW)
        lease_v2 = step_block("Acquire task-bound schema-v2 lease before Planner")
        planner = step_block("Create bounded plan (Cloudflare only)")
        self.assertIn("python3 -m tools.agent_runtime.run_issue_lease_v2", lease_v2)
        self.assertIn("HUMSHRI_PRIVATE_WRITE_TOKEN", lease_v2)
        self.assertLess(WORKFLOW.index("Acquire task-bound schema-v2 lease before Planner"), WORKFLOW.index("Create bounded plan (Cloudflare only)"))
        self.assertNotIn("HUMSHRI_LEASE_V2_DOWNSTREAM_ENABLED", WORKFLOW)
        self.assertIn("if: steps.lease.outputs.lease_acquired == 'true'", planner)
        self.assertIn('!= "leased_v2"', planner)
        self.assertIn("leased_v2", planner)
        self.assertNotIn("python3 -m tools.agent_runtime.run_issue_lease ", WORKFLOW)
        self.assertIn('HUMSHRI_TRIGGER_ISSUE_NUMBER: ""', WORKFLOW)
        self.assertNotIn("workflow_dispatch.inputs", WORKFLOW)
        self.assertNotIn("issue_number:", WORKFLOW)

    def test_v2_planner_to_developer_status_handoff_is_consistent(self):
        planner = step_block("Create bounded plan (Cloudflare only)")
        developer = step_block("Generate bounded Developer proposal (Cloudflare only)")
        self.assertIn("printf 'planned\\n' > \"$STATE_DIR/status\"", planner)
        self.assertIn('if [[ "$(cat "$STATE_DIR/status")" != "planned" ]]; then exit 0; fi', developer)
        self.assertNotIn('!= "leased"', developer)
        # Lease v2 renewal, attestation and publication are now integrated;
        # Developer follows a READY plan under the global execution gates.
        self.assertNotIn("HUMSHRI_LEASE_V2_DOWNSTREAM_ENABLED", developer)

    def test_ordered_stages_and_draft_only_publication(self):
        stages = [
            "Select one canonical registry-approved task",
            "Acquire task-bound schema-v2 lease before Planner",
            "Create bounded plan",
            "Generate bounded Developer proposal",
            "Package bounded candidate",
            "Renew lease before candidate environment setup",
            "Renew lease before candidate tests",
            "Run exact candidate Android unit tests offline",
            "Renew lease before independent review",
            "Review candidate with independent Granite model via Cloudflare Workers AI",
            "Attest exact test and review evidence",
            "Publish only the exact reviewed candidate as a private Draft PR",
        ]
        positions = [WORKFLOW.index(stage) for stage in stages]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("run_draft_pr_publisher", WORKFLOW)
        preparation = WORKFLOW.split("Prepare candidate and resolve trusted offline dependencies")[1].split("Run exact candidate Android unit tests offline")[0]
        self.assertIn('> "$STATE_DIR/prepare-candidate.log" 2>&1', preparation)
        self.assertNotIn("gh pr merge", WORKFLOW)
        self.assertNotIn("merge_pull_request", WORKFLOW)
        self.assertNotIn("workflow_run:", WORKFLOW)

    def test_planner_only_push_trigger_is_path_scoped_and_request_gated(self):
        workflow = MANUAL_PREFLIGHT_WORKFLOW
        self.assertIn("push:", workflow)
        self.assertIn("branches: [main]", workflow)
        self.assertIn('"tools/ci/planner-only-preflight-request.json"', workflow)
        self.assertIn("github.event_name == 'push'", workflow)
        self.assertIn('if event_name == "push":', workflow)
        self.assertIn('if not request["enabled"]:', workflow)
        self.assertIn('if request["enabled"]:', workflow)
        self.assertIn('FIXTURE_ACCEPTED', workflow)
        self.assertIn("vars.HUMSHRI_ZERO_COST_CONFIRMED == 'true'", workflow)
        self.assertIn("vars.HUMSHRI_AGENT_PIPELINE_ENABLED != 'true'", workflow)
        self.assertNotIn("issue_comment", workflow)
        self.assertNotIn("pull_request_target", workflow)
        self.assertRegex(workflow, r"(?m)^permissions:\n  contents: read$")


    def test_planner_recovery_root_metadata_is_finite_and_bounded(self):
        workflow = MANUAL_PREFLIGHT_WORKFLOW
        self.assertIn("allowed_root_categories", workflow)
        self.assertIn('"app_main"', workflow)
        self.assertIn('"app_test"', workflow)
        self.assertIn('"project_memory"', workflow)
        self.assertIn("allowed_root_sources", workflow)
        self.assertIn('{"not_available", "scope", "candidate", "task_default"}', workflow)
        self.assertIn("0 <= listing_count <= 50", workflow)
        self.assertIn("planner_source_context_recovery_root_category", workflow)
        self.assertIn("planner_source_context_recovery_root_source", workflow)
        self.assertIn("planner_source_context_recovery_listing_count", workflow)
        self.assertIn("source_context_recovery_scope_match_count", workflow)
        self.assertIn("0 <= scope_match_count <= 20", workflow)
        self.assertIn("planner_source_context_recovery_scope_match_count", workflow)
        self.assertIn('"discovery_selected_over_byte_budget"', workflow)


    def test_live_synthetic_lease_smoke_covers_real_cas_and_full_prepublication_lifecycle(self):
        request = json.loads(Path("tools/ci/private-state-cas-smoke-request.json").read_text(encoding="utf-8"))
        smoke = Path("tools/ci/private_state_cas_lease_smoke.py").read_text(encoding="utf-8")
        workflow = Path(".github/workflows/private-state-cas-lease-smoke.yml").read_text(encoding="utf-8")
        self.assertIs(request["enabled"], False)
        self.assertEqual(request["source_sha"], "7197665064b4def8c9a57b9aa93f587d8b751717")
        self.assertIn('ISSUE_NUMBER = 2147483647', smoke)
        self.assertIn('SOURCE_SHA = "' + request["source_sha"] + '"', smoke)
        self.assertIn('expected_source_sha = "' + request["source_sha"] + '"', workflow)
        for marker in (
            "CAS_ACQUIRE=PASS",
            "CAS_RENEW=PASS",
            "CAS_STALE_WRITE_REJECTED=PASS",
            "CAS_PATCH_PROPOSED=PASS",
            "CAS_TESTED=PASS",
            "CAS_REVIEWED=PASS",
            "RUN_INDEX_PUBLISHED=PASS",
            "RUN_INDEX_READBACK=PASS",
            "RUN_INDEX_CLEANUP=PASS",
            "SYNTHETIC_LEASE_CLEANUP=PASS",
            "CANONICAL_TASKS_TOUCHED=0",
            "PROJECT_MUTATIONS=0",
            "MODEL_REQUESTS=0",
            "APPLICATION_FILES_CHANGED=0",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, smoke)
        self.assertIn("delete_exact_record(", smoke)
        self.assertIn("publish_run_index(", smoke)
        self.assertIn("GitHubContentsRunIndexStoreV2", smoke)
        self.assertIn("observed_sha is not None", smoke)
        self.assertIn("SYNTHETIC_LEASE_PATH_ALREADY_EXISTS; refusing to overwrite", smoke)
        self.assertIn("private_state_cas_lease_smoke.py", workflow)
        self.assertIn("persist-credentials: false", workflow)


if __name__ == "__main__":
    unittest.main()
