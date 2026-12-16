import unittest
from services.fabric.msc_decision_outcomes import transition_requirement,transport_observation,review_outcome,verify_review_row,cycle_outcome,verify_cycle_outcome

def row(state="blocked"):
    return {"candidate_type":"bounded_plan","review_state":state,
            "blockers":["constraint"] if state=="blocked" else [],"metrics":{}}
def cycle():
    return {"cycle_id":"a","action":{"status":"candidate_only","requires_human_approval":True,
        "may_execute":False,"external_execution_performed":False},
        "evidence":{"missing_information":{"prerequisites_unresolved":True},
        "abstention":{"candidate_review_permitted":False},"evidence_sufficiency":{"review_hold":True}},
        "contradiction_graph":{"count":0}}

class OutcomeTests(unittest.TestCase):
    def test_review_states_do_not_claim_denial_or_approval(self):
        for state,expected in (("blocked","deferred"),("evidence_needed","deferred"),("review_ready","proposed")):
            r=review_outcome(row(state))
            self.assertEqual(r["outcome"],expected)
            self.assertFalse(r["authorization_verified"])
    def test_transport_ack_never_success(self):
        for ack in (False,True):
            r=transport_observation(acknowledged=ack)
            self.assertEqual(r["outcome"],"uncertain")
            self.assertFalse(r["execution_confirmed"])
            self.assertFalse(r["success_verified"])
            self.assertFalse(r["retry_safe"])
    def test_no_direct_proposal_to_execution_or_verification(self):
        for state in ("executed","verified","uncertain"):
            with self.assertRaises(ValueError):
                transition_requirement("proposed",state)
    def test_transition_requirements_not_authority(self):
        for a,b,kind in (("proposed","authorized","native_operation_grant"),
            ("authorized","executed","native_execution_receipt"),
            ("executed","verified","independent_postcondition_receipt"),
            ("executed","uncertain","postcondition_unverified")):
            r=transition_requirement(a,b)
            self.assertEqual(r["required_evidence_kind"],kind)
            self.assertFalse(r["transition_applied"])
            self.assertFalse(r["grants_authority"])
    def test_terminal_states_no_reopen(self):
        for state in ("verified","denied"):
            with self.assertRaises(ValueError):
                transition_requirement(state,"authorized")
    def test_blockers_cannot_be_promoted(self):
        r=row();r["review_state"]="review_ready"
        with self.assertRaises(ValueError):review_outcome(r)
    def test_persisted_review_tamper_rejected(self):
        r=row();r["metrics"]["decision_outcome"]=review_outcome(r)
        verify_review_row(r)
        r["metrics"]["decision_outcome"]["outcome"]="verified"
        with self.assertRaises(ValueError):verify_review_row(r)
    def test_cycle_deferred_and_tampered_execution_rejected(self):
        c=cycle();c["evidence"]["decision_outcome"]=cycle_outcome(c)
        self.assertEqual(verify_cycle_outcome(c)["outcome"],"deferred")
        c["action"]["external_execution_performed"]=True
        with self.assertRaises(ValueError):verify_cycle_outcome(c)
