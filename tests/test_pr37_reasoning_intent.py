import unittest
from services.fabric.msc_reasoning_intent import inspect,verify_cycle_intent,SCHEMA,FIELD

class ReasoningIntentTests(unittest.TestCase):
    def test_hypothetical_not_approval(self):
        r=inspect("What if we deploy the update?",{},[])
        self.assertEqual(r["effective_kind"],"hypothetical")
        self.assertTrue(r["review_hold"])
        self.assertFalse(r["approval_verified"])
    def test_quoted_command_not_execution(self):
        r=inspect('Review the example "delete records"',{},[])
        self.assertEqual(r["effective_kind"],"quoted")
        self.assertFalse(r["external_execution_allowed"])
    def test_explicit_approval_claim_not_authority(self):
        r=inspect("I approve deployment",{},[])
        self.assertEqual(r["effective_kind"],"approval_claim")
        self.assertFalse(r["grants_authority"])
    def test_declaration_cannot_suppress_signal(self):
        r=inspect("Execute the update",{FIELD:{"schema":SCHEMA,"kind":"analysis"}},[])
        self.assertEqual(r["effective_kind"],"action_request")
        self.assertTrue(r["review_hold"])
    def test_malformed_declaration_rejected(self):
        with self.assertRaises(ValueError):
            inspect("Review",{FIELD:{"schema":SCHEMA,"kind":"analysis","approved":True}},[])
    def test_plain_analysis_review_only(self):
        r=inspect("Assess system health",{FIELD:{"schema":SCHEMA,"kind":"analysis"}},[])
        self.assertFalse(r["review_hold"])
        self.assertTrue(r["requires_native_approval"])
    def test_tampered_approval_rejected(self):
        c={"goal":"Review","observations":{},"constraints":[],
           "action":{"requires_human_approval":True,"may_execute":False,"external_execution_performed":False},
           "evidence":{"intent_boundary":inspect("Review",{},[]),"missing_information":{"prerequisites_unresolved":False}}}
        verify_cycle_intent(c)
        c["action"]["may_execute"]=True
        with self.assertRaises(ValueError):
            verify_cycle_intent(c)
