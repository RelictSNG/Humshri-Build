import hashlib
import unittest
from pathlib import Path

from tools.project_ledger_reconcile import ReconcileError, _cas_exact_snapshot, build_exact_ledger_snapshot, build_reconciliation_plan
from tools.project_schema_fingerprint import build_project_schema_fingerprint


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class LedgerModule:
    @staticmethod
    def build_observation(**kwargs):
        return kwargs


def report(issue_number, node_id, item_id, freshness, lifecycle="Ready"):
    return {
        "result": "read_only_preflight_complete",
        "project_schema_fingerprint": "a" * 64,
        "lifecycle_reconciliation": "complete",
        "project_private": True,
        "lifecycle_schema": "valid",
        "execution_authorized": False,
        "malformed_draft_count": 0,
        "duplicate_project_pointer_count": 0,
        "missing_lifecycle_count": 0,
        "invalid_lifecycle_count": 0,
        "source_issue_unavailable_count": 0,
        "lifecycle_conflict_count": 0,
        "canonical_pointer_card_count": 1,
        "registry_eligible_task_count": 1,
        "ready_registry_candidate_count": 1,
        "ready_manifest_validated_count": 1,
        "ready_issue_identity_validated_count": 1,
        "duplicate_ready_pointer_count": 0,
        "ready_closed_issue_count": 0,
        "ready_unavailable_issue_count": 0,
        "ready_registry_blocked_count": 0,
        "ready_manifest_blocked_count": 0,
        "ready_issue_identity_blocked_count": 0,
        "ready_registry_blocked_issue_fingerprints": [],
        "ready_manifest_blocked_issue_fingerprints": [],
        "closed_issue_not_done_count": 0,
        "open_issue_marked_done_count": 0,
        "ledger_observations": [{
            "issue_number": issue_number,
            "canonical_issue_node_id_sha256": digest(node_id),
            "project_item_id_sha256": digest(item_id),
            "issue_freshness_sha256": freshness,
            "lifecycle": lifecycle,
        }],
    }


class FakeStore:
    def __init__(self, ledger):
        self.ledger = ledger
        self.sha = "a" * 40
        self.writes = 0

    def read(self):
        return self.ledger, self.sha

    def compare_and_swap(self, expected_sha, proposed):
        if expected_sha != self.sha:
            return False, None
        self.ledger = proposed
        self.sha = "b" * 40
        self.writes += 1
        return True, self.sha


class LedgerReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.node_id = "I_kwDOExample"
        self.item_id = "PVTI_example"
        self.freshness = "b" * 64
        self.project = {
            "id": "PVT_project", "title": "Humshri Development", "closed": False,
            "public": False, "viewerCanUpdate": True,
            "fields": {"nodes": [{
                "__typename": "ProjectV2SingleSelectField", "id": "PVT_lifecycle",
                "name": "Lifecycle", "options": [
                    {"id": "opt-backlog", "name": "Backlog"},
                    {"id": "opt-ready", "name": "Ready"},
                    {"id": "opt-progress", "name": "In Progress"},
                    {"id": "opt-review", "name": "Review"},
                    {"id": "opt-testing", "name": "Testing"},
                    {"id": "opt-done", "name": "Done"},
                    {"id": "opt-release", "name": "Release"},
                ],
            }]},
        }
        self.fingerprint = build_project_schema_fingerprint(self.project)
        self.items = [{
            "id": self.item_id,
            "content": {
                "__typename": "DraftIssue",
                "body": "humshri_dispatch_schema=1\nsource_issue=RelictSNG/Humshri-GPT#45",
            },
            "fieldValues": {"nodes": [{
                "name": "Ready", "field": {"name": "Lifecycle"},
            }]},
        }]
        self.issue = {
            "state": "open", "node_id": self.node_id,
            "issue_freshness_sha256": self.freshness,
        }
        self.expected = report(45, self.node_id, self.item_id, self.freshness)
        self.expected["project_schema_fingerprint"] = self.fingerprint

    def plan(self, *, items=None, project_report=None, issue=None):
        return build_reconciliation_plan(
            self.project, self.items if items is None else items,
            lambda _number: self.issue if issue is None else issue,
            self.expected if project_report is None else project_report,
            self.fingerprint, "2027-01-01T00:00:00Z", LedgerModule,
        )

    def _ledger(self, entries):
        return {
            "schema_version": 1, "repository": "RelictSNG/Humshri-GPT",
            "project_number": 1, "schema_fingerprint": "a" * 64,
            "entries": entries,
        }

    @staticmethod
    def _validate(value):
        return value

    def _entry(self, issue_id, item_id):
        return {
            "canonical_issue_node_id": issue_id,
            "project_item_id": item_id,
            "idempotency_key": "1" * 64,
            "issue_freshness_sha256": "2" * 64,
            "last_lifecycle": "Ready",
            "last_synced_at": "2027-01-01T00:00:00Z",
            "outcome": "observed",
        }

    def test_unchanged_snapshot_preserves_timestamp_and_avoids_cas_delta(self):
        previous = self._entry("I_kwDOExample", "PVTI_current")
        previous["outcome"] = "unchanged"
        expected = dict(previous, last_synced_at="2027-01-02T00:00:00Z", outcome="observed")
        result = build_exact_ledger_snapshot(
            self._ledger([previous]), [expected], {"PVTI_current"},
            "a" * 64, self._validate,
        )
        self.assertEqual(result["entries"], [previous])

    def test_cas_snapshot_writes_once_and_reads_back_exact_state(self):
        old = self._entry("I_kwDOExample", "PVTI_old")
        new = self._entry("I_kwDOExample", "PVTI_new")
        store = FakeStore(self._ledger([old]))
        result = _cas_exact_snapshot(
            store, [new], {"PVTI_new"}, "a" * 64, self._validate,
        )
        self.assertEqual(result["entries"], [new])
        self.assertEqual(store.writes, 1)
        self.assertEqual(store.sha, "b" * 40)

    def test_cas_snapshot_is_noop_when_exact_state_already_matches(self):
        current = self._entry("I_kwDOExample", "PVTI_current")
        current["outcome"] = "unchanged"
        store = FakeStore(self._ledger([current]))
        result = _cas_exact_snapshot(
            store, [dict(current, last_synced_at="2027-01-02T00:00:00Z", outcome="observed")],
            {"PVTI_current"}, "a" * 64, self._validate,
        )
        self.assertEqual(result["entries"], [current])
        self.assertEqual(store.writes, 0)

    def test_rebinds_recreated_projection_only_when_old_item_is_absent(self):
        old = self._entry("I_kwDOExample", "PVTI_old")
        new = self._entry("I_kwDOExample", "PVTI_new")
        result = build_exact_ledger_snapshot(
            self._ledger([old]), [new], {"PVTI_new", "PVTI_unrelated"},
            "a" * 64, self._validate,
        )
        self.assertEqual(result["entries"], [new])

    def test_rejects_rebind_when_old_project_item_still_exists(self):
        old = self._entry("I_kwDOExample", "PVTI_old")
        new = self._entry("I_kwDOExample", "PVTI_new")
        with self.assertRaisesRegex(ReconcileError, "old_project_item_identity_still_present"):
            build_exact_ledger_snapshot(
                self._ledger([old]), [new], {"PVTI_old", "PVTI_new"},
                "a" * 64, self._validate,
            )

    def test_prunes_stale_ledger_entry_only_when_item_is_absent(self):
        stale = self._entry("I_kwDOStale", "PVTI_removed")
        current = self._entry("I_kwDOExample", "PVTI_current")
        result = build_exact_ledger_snapshot(
            self._ledger([stale]), [current], {"PVTI_current"},
            "a" * 64, self._validate,
        )
        self.assertEqual(result["entries"], [current])

    def test_rejects_pruning_when_stale_item_remains_in_project(self):
        stale = self._entry("I_kwDOStale", "PVTI_present")
        current = self._entry("I_kwDOExample", "PVTI_current")
        with self.assertRaisesRegex(ReconcileError, "stale_ledger_item_still_present"):
            build_exact_ledger_snapshot(
                self._ledger([stale]), [current], {"PVTI_present", "PVTI_current"},
                "a" * 64, self._validate,
            )

    def test_rejects_project_item_identity_reassignment_to_another_issue(self):
        old = self._entry("I_kwDOOther", "PVTI_new")
        new = self._entry("I_kwDOExample", "PVTI_new")
        with self.assertRaisesRegex(ReconcileError, "project_item_identity_remap_rejected"):
            build_exact_ledger_snapshot(
                self._ledger([old]), [new], {"PVTI_new"},
                "a" * 64, self._validate,
            )

    def test_reconciler_is_ledger_only_and_uses_fixed_cas_store(self):
        source = Path("tools/project_ledger_reconcile.py").read_text(encoding="utf-8")
        self.assertIn("GitHubContentsProjectLedgerStore", source)
        self.assertIn("compare_and_swap", source)
        self.assertIn("_NoRedirect", source)
        self.assertIn("ProxyHandler({})", source)
        self.assertIn("HUMSHRI_PRIVATE_WRITE_TOKEN", source)
        for forbidden in ("set_single_select(", "add_draft_projection(", "delete_draft_projection("):
            self.assertNotIn(forbidden, source)

    def test_exact_verified_snapshot_builds_one_observation(self):
        entries = self.plan()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["canonical_issue_node_id"], self.node_id)
        self.assertEqual(entries[0]["project_item_id"], self.item_id)
        self.assertEqual(entries[0]["lifecycle"], "Ready")

    def test_project_schema_change_since_preflight_fails_closed(self):
        changed = dict(self.project)
        changed["fields"] = {"nodes": []}
        with self.assertRaisesRegex(ReconcileError, "current_project_schema_invalid"):
            build_reconciliation_plan(
                changed, self.items, lambda _number: self.issue, self.expected,
                self.fingerprint, "2027-01-01T00:00:00Z", LedgerModule,
            )

    def test_issue_identity_mismatch_fails_closed(self):
        wrong = dict(self.issue, node_id="I_kwDOOther")
        with self.assertRaisesRegex(ReconcileError, "raw_project_observation"):
            self.plan(issue=wrong)

    def test_issue_freshness_mismatch_fails_closed(self):
        wrong = dict(self.issue, issue_freshness_sha256="c" * 64)
        with self.assertRaisesRegex(ReconcileError, "raw_project_observation"):
            self.plan(issue=wrong)

    def test_item_identity_mismatch_fails_closed(self):
        changed = [dict(self.items[0], id="PVTI_other")]
        with self.assertRaisesRegex(ReconcileError, "raw_project_observation"):
            self.plan(items=changed)

    def test_lifecycle_mismatch_fails_closed(self):
        changed = [dict(self.items[0], fieldValues={"nodes": [{
            "name": "Backlog", "field": {"name": "Lifecycle"},
        }]})]
        with self.assertRaisesRegex(ReconcileError, "raw_project_observation"):
            self.plan(items=changed)

    def test_duplicate_pointer_fails_closed(self):
        duplicate = self.items + [dict(self.items[0], id="PVTI_second")]
        with self.assertRaisesRegex(ReconcileError, "snapshot_observation_set_mismatch|duplicate_pointer"):
            self.plan(items=duplicate)

    def test_blocked_ready_card_diagnostic_uses_hashed_issue_identity(self):
        blocked = dict(
            self.expected,
            ready_registry_blocked_count=1,
            ready_manifest_blocked_count=1,
            ready_registry_blocked_issue_fingerprints=["31489056e091"],
            ready_manifest_blocked_issue_fingerprints=["31489056e091"],
        )
        with self.assertRaisesRegex(ReconcileError, "ready_registry_fp_31489056e091"):
            self.plan(project_report=blocked)

    def test_registry_manifest_must_be_fully_validated_before_ledger_write(self):
        blocked = dict(self.expected, ready_issue_identity_validated_count=0)
        with self.assertRaisesRegex(ReconcileError, "registry_task_readiness_not_fully_validated"):
            self.plan(project_report=blocked)

    def test_malformed_draft_pointer_fails_closed(self):
        malformed = [dict(self.items[0], content={
            "__typename": "DraftIssue", "body": "not-a-canonical-pointer",
        })]
        with self.assertRaisesRegex(ReconcileError, "project_pointer_malformed"):
            self.plan(items=malformed)

    def test_blocking_preflight_counters_prevent_any_observation(self):
        blocked = dict(self.expected, duplicate_project_pointer_count=1)
        with self.assertRaisesRegex(ReconcileError, "project_snapshot_blocked_duplicate_project_pointer_1"):
            self.plan(project_report=blocked)


if __name__ == "__main__":
    unittest.main()
