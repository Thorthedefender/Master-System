import unittest
from services.fabric.msc_reasoning_uncertainty import initial_support,propagate,decision_bound

def fixture():
    return initial_support({"items":[{"retrieval_score":.9,"confidence":.9,"source_ref":"fixture"}]}, {},0)

class UncertaintyDenials(unittest.TestCase):
    def test_invalid_world_error_cannot_raise_support(self):
        for error in (None,False,float("nan"),-1,2):
            with self.assertRaisesRegex(ValueError,"invalid_uncertainty_world_error"):
                initial_support({"items":[{"retrieval_score":.9,"confidence":.9}]},{},error)

    def test_invalid_initial_or_gap_metadata_held(self):
        initial=fixture()
        for bad in ({**initial,"initial_planning_score_ceiling":.9},
                    {**initial,"grants_authority":True},
                    {**initial,"source_repetition_credit":True}):
            with self.assertRaisesRegex(ValueError,"invalid_uncertainty_receipt"):
                propagate(bad,gaps=[],conflict_count=0,derivations_held=False)
        for gaps,count,held in ((None,0,False),([],False,False),([],-1,False),([],0,"no")):
            with self.assertRaisesRegex(ValueError,"invalid_uncertainty_projection"):
                propagate(initial,gaps=gaps,conflict_count=count,derivations_held=held)

    def test_later_receipt_cannot_exceed_initial_ceiling(self):
        initial=initial_support({"items":[{"retrieval_score":.1,"confidence":.1}]},{},0)
        receipt=propagate(initial,gaps=[],conflict_count=0,derivations_held=False)
        self.assertEqual(decision_bound({"confidence":.9,"uncertainty":receipt}),.1)
        changed={**receipt,"planning_score_ceiling":.35}
        with self.assertRaisesRegex(ValueError,"invalid_uncertainty_receipt"):
            decision_bound({"confidence":.9,"uncertainty":changed})
