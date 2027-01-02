"""Project lifecycle after a verified, published draft."""
import copy
import unittest

from tools.project_schema_fingerprint import build_project_schema_fingerprint
from tools.project_published_reconcile import (
    ReconcileBlocked, validate_publication, observe_card,
    reconcile_testing,
)

PRIVATE = "RelictSNG/Humshri-GPT"
PUBLIC = "RelictSNG/Humshri-Build"
BASE = "b" * 40
SOURCE = "a" * 40
HEAD = "c" * 40
DIGESTS = {"patch_sha256": "d" * 64, "test_evidence_sha256": "e" * 64, "review_evidence_sha256": "f" * 64}
FINGERPRINT = "1" * 64
STAMP = "2027-01-02T04:00:00Z"


def evidence():
    lease = {"phase": "PR_OPEN", "issue_number": 45, "repository": PRIVATE,
             "run_id": "123456", "run_attempt": 1, "pr_number": 417,
             "pr_url": f"https://github.com/{PRIVATE}/pull/417", "pr_head_sha": HEAD,
             "task_fingerprint": FINGERPRINT, **DIGESTS,
             "task_identity": {"issue_number": 45, "source_commit_sha": SOURCE,
                               "baseline_ref": "ci/humshri-0045-baseline", "baseline_commit_sha": BASE,
                               "issue_updated_at": STAMP, "task_id": "HUM-045",
                               "registry_blob_sha": "2" * 40}}
    task = {"issue_number": 45, "task_id": "HUM-045", "title": "Canonical issue"}
    run = {"id": 123456, "run_attempt": 1, "workflow_id": 469439580,
           "path": ".github/workflows/public-agent-pipeline.yml",
           "name": "Humshri private agent pipeline (single-runner, no private artifacts)",
           "event": "push", "head_branch": "main", "head_sha": "3" * 40,
           "status": "completed", "conclusion": "success",
           "repository": {"full_name": PUBLIC}, "head_repository": {"full_name": PUBLIC}}
    body = "\n".join(f"<!-- humshri-{tag}: {value} -->" for tag, value in (
        ("agent-fingerprint", FINGERPRINT), ("task-id", "HUM-045"),
        ("registry-sha", "2"*40), ("base-sha", BASE), ("base-ref", "ci/humshri-0045-baseline"),
        ("patch-sha256", DIGESTS["patch_sha256"]), ("test-evidence-sha256", DIGESTS["test_evidence_sha256"]),
        ("review-evidence-sha256", DIGESTS["review_evidence_sha256"]),
    ))
    pr = {"number":417,"html_url":lease["pr_url"],"state":"open","draft":True,"merged":False,
          "head":{"sha":HEAD,"repo":{"full_name":PRIVATE}},
          "base":{"sha":BASE,"ref":"ci/humshri-0045-baseline","repo":{"full_name":PRIVATE}},
          "body":body}
    issue = {"number":45,"state":"open","updated_at":STAMP,"title":"Canonical issue","node_id":"I_45"}
    request = {"source_sha":SOURCE,"application_baseline_sha":BASE,
               "application_baseline_ref":"ci/humshri-0045-baseline","source_ref":"main","execute":True}
    return lease, task, run, pr, issue, request


def project():
    statuses = ["Backlog","Ready","In Progress","Review","Testing","Done","Release"]
    return {"id":"PVT_project","title":"Humshri Development","closed":False,"public":False,
        "viewerCanUpdate":True,"fields":{"nodes":[{"__typename":"ProjectV2SingleSelectField","id":"PVT_lifecycle","name":"Lifecycle",
          "options":[{"id":f"opt{i}","name":name} for i,name in enumerate(statuses)]}]}}


def card(number=45, lifecycle="Ready"):
    option = {"Backlog":"opt0","Ready":"opt1","In Progress":"opt2","Review":"opt3","Testing":"opt4","Done":"opt5","Release":"opt6"}
    return {"id":f"PVTI_{number}","content":{"__typename":"DraftIssue","body":f"humshri_dispatch_schema=1\nsource_issue={PRIVATE}#{number}"},
            "fieldValues":{"nodes":[{"name":lifecycle,"optionId":option[lifecycle],"field":{"id":"PVT_lifecycle","name":"Lifecycle"}}]}}


class FakeClient:
    def __init__(self, status="Ready"):
        self.p=project();self.items=[card(45,status),card(47,"Testing")];self.writes=0
    def get_project(self,*args):return copy.deepcopy(self.p)
    def list_project_items(self,*args):return copy.deepcopy(self.items)
    def set_single_select(self,project_id,item_id,field_id,option_id,**kw):
        assert (project_id,item_id,field_id,option_id)==("PVT_project","PVTI_45","PVT_lifecycle","opt4")
        self.items[0]=card(45,"Testing");self.writes+=1


class PublishedDraftReconcileTests(unittest.TestCase):
    def test_exact_publication_is_accepted(self):
        self.assertEqual(validate_publication(*evidence()),45)

    def test_wrong_head_not_accepted(self):
        e=list(evidence());e[3]["head"]["sha"]="0"*40
        with self.assertRaises(ReconcileBlocked):validate_publication(*e)

    def test_not_draft_not_accepted(self):
        e=list(evidence());e[3]["draft"]=False
        with self.assertRaises(ReconcileBlocked):validate_publication(*e)

    def test_changed_issue_not_accepted(self):
        e=list(evidence());e[4]["updated_at"]="2027-01-02T04:01:00Z"
        with self.assertRaises(ReconcileBlocked):validate_publication(*e)

    def test_missing_review_digest_not_accepted(self):
        e=list(evidence());e[3]["body"]=e[3]["body"].replace("f"*64,"0"*64)
        with self.assertRaises(ReconcileBlocked):validate_publication(*e)

    def test_failed_run_not_accepted(self):
        e=list(evidence());e[2]["conclusion"]="failure"
        with self.assertRaises(ReconcileBlocked):validate_publication(*e)

    def test_duplicate_evidence_marker_not_accepted(self):
        e=list(evidence());e[3]["body"]+=f"\n<!-- humshri-patch-sha256: {'0'*64} -->"
        with self.assertRaises(ReconcileBlocked):validate_publication(*e)

    def run_card(self, client, apply, verify=None):
        return reconcile_testing(client,45,build_project_schema_fingerprint(client.p),apply=apply,
            verify_fresh=verify or (lambda:45))

    def test_observation_has_no_writes(self):
        client=FakeClient()
        self.assertEqual(self.run_card(client,False),"would_move_ready_to_testing")
        self.assertEqual(client.writes,0)

    def test_apply_then_idempotent_replay(self):
        client=FakeClient()
        self.assertEqual(self.run_card(client,True),"moved_ready_to_testing")
        self.assertEqual(self.run_card(client,True),"already_testing")
        self.assertEqual(client.writes,1)

    def test_preserve_human_non_ready_lifecycle(self):
        client=FakeClient("Review")
        self.assertEqual(self.run_card(client,True),"preserved_non_ready")
        self.assertEqual(client.writes,0)

    def test_done_or_release_with_open_draft_is_blocked(self):
        for lifecycle in ("Done", "Release"):
            with self.subTest(lifecycle=lifecycle):
                client=FakeClient(lifecycle)
                with self.assertRaises(ReconcileBlocked): self.run_card(client,True)
                self.assertEqual(client.writes,0)

    def test_duplicate_pointer_fails_closed(self):
        client=FakeClient();client.items.append(dict(card(),id="PVTI_duplicate"))
        with self.assertRaises(ReconcileBlocked): self.run_card(client,True)
        self.assertEqual(client.writes,0)

    def test_fresh_evidence_gate_blocks_mutation(self):
        client=FakeClient()
        with self.assertRaises(ReconcileBlocked): self.run_card(client,True,verify=lambda:47)
        self.assertEqual(client.writes,0)

    def test_changed_card_during_recheck_blocks_write(self):
        client=FakeClient()
        def changed():
            client.items[0]=card(45,"Review");return 45
        self.assertEqual(self.run_card(client,True,verify=changed),"preserved_non_ready")
        self.assertEqual(client.writes,0)

if __name__=="__main__":unittest.main()
