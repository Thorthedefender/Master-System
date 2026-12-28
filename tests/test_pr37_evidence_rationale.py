import unittest
from services.fabric.msc_evidence_rationale import build,verify_cycle_rationale,history_preview,CHECKS
from services.fabric.msc_context_budget import canonical

SECRET="private-marker-94c"
def fixture():
    ev={k:{"review_hold":False} for k in CHECKS}
    ev.update(observations=[{"key":SECRET,"value":SECRET}],declarations=[],
        claim_verification={"claims":[{"status":"unverified_hypothesis","rule_id":SECRET}]},
        missing_information={"checklist":[{"category":"provenance","request":SECRET}]},
        abstention={"disposition":"abstain"},
        alternative_hypotheses={"review_hold":True,"groups":[{"distinct_value_count":2,"address":[SECRET]}],"retained_count":2,"omitted_count":0})
    c={"cycle_id":"12345678-1234-4234-8234-123456789abc","goal":SECRET,"trace":[SECRET],"candidate_plan":[SECRET],
       "confidence":.15,"evidence":ev,"context_manifest":{"items":[{"lane":"memory","reference":SECRET}]},
       "contradiction_graph":{"count":1}}
    ev["evidence_rationale"]=build(c)
    return c

class EvidenceRationaleTests(unittest.TestCase):
    def test_secret_marker_not_in_summary_or_history(self):
        c=fixture()
        r=history_preview(c,"2026-12-16T12:00:00+00:00",{})
        self.assertNotIn(SECRET.encode(),canonical(r))
        self.assertEqual(r["trace"],[])
    def test_alternatives_and_review_retained(self):
        r=build(fixture())
        self.assertEqual(r["alternatives"]["competing_value_groups"],1)
        self.assertEqual(r["review_categories"],["provenance"])
        self.assertEqual(r["retained_context_counts"]["memory"],1)
        self.assertFalse(r["external_execution_allowed"])
    def test_stale_rationale_rejected(self):
        c=fixture()
        c["evidence"]["evidence_rationale"]["summary"]=SECRET
        with self.assertRaises(ValueError):
            verify_cycle_rationale(c)
        self.assertNotIn(SECRET.encode(),canonical(history_preview(c,None,{})))
    def test_legacy_record_safe_unavailable(self):
        r=history_preview({"goal":SECRET,"trace":[SECRET]},None,{})
        self.assertEqual(r["evidence_rationale"]["status"],"unavailable")
        self.assertNotIn(SECRET.encode(),canonical(r))
    def test_inconsistent_review_rejected(self):
        c=fixture()
        c["evidence"]["abstention"]["disposition"]="candidate_review_only"
        with self.assertRaises(ValueError):
            build(c)
    def test_unknown_labels_never_echoed(self):
        c=fixture()
        c["context_manifest"]["items"].append({"lane":SECRET})
        c["evidence"]["missing_information"]["checklist"].append({"category":SECRET})
        c["evidence"]["evidence_rationale"]=build(c)
        self.assertNotIn(SECRET.encode(),canonical(history_preview(c,SECRET,{"core":{"stage":SECRET}})))
