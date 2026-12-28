import unittest
from test_pr37_evidence_rationale import fixture, SECRET
from services.fabric.msc_evidence_rationale import history_preview
from services.fabric.msc_context_budget import canonical

class MalformedHistoryTests(unittest.TestCase):
    def assert_redacted(self, report):
        self.assertNotIn(SECRET.encode(), canonical(report))
        self.assertEqual(report["trace"], [])
        self.assertFalse(report["action"]["may_execute"])

    def test_corrupt_record_unavailable(self):
        for raw in (None, [SECRET], SECRET):
            with self.subTest(raw=type(raw)):
                r=history_preview(raw,SECRET,{})
                self.assertEqual(r["evidence_rationale"]["status"],"unavailable")
                self.assert_redacted(r)

    def test_corrupt_stage_container_ignored(self):
        for stages in (None, [SECRET], {"core":SECRET}, {"executive":[SECRET]}, {"core":None}):
            with self.subTest(stages=type(stages)):
                r=history_preview(fixture(),SECRET,stages)
                self.assertEqual(r["cognitive_lifecycle"],{})
                self.assert_redacted(r)

    def test_invalid_alternative_count_does_not_render_as_valid(self):
        c=fixture()
        c["evidence"]["alternative_hypotheses"]["groups"][0]["distinct_value_count"]=True
        # This is a corrupt persisted receipt, even if its numbers match the projection.
        c["evidence"]["evidence_rationale"]["alternatives"]["competing_value_groups"]=0
        r=history_preview(c,None,{})
        self.assertEqual(r["evidence_rationale"]["status"],"unavailable")
        self.assert_redacted(r)
