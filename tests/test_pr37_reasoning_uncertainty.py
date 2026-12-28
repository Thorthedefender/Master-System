import tempfile
import unittest
from pathlib import Path
from services.fabric.msc_reasoning_uncertainty import initial_support,propagate,decision_bound
from services.fabric.msc_decision_matrix import DecisionEvidenceStore

def memory(*scores):
    return {"items":[{"retrieval_score":x,"confidence":x,"source_ref":"same-source"} for x in scores]}

class UncertaintyTests(unittest.TestCase):
    def test_duplicate_source_never_increases_bound(self):
        one=initial_support(memory(.8),{},0)
        repeated=initial_support(memory(*([.8]*10)),{"associations":[{"score":.99}]*10},0)
        self.assertEqual(one["initial_planning_score_ceiling"],repeated["initial_planning_score_ceiling"])
        self.assertEqual(repeated["possible_dependency_groups"],1)
        self.assertEqual(repeated["independent_authenticated_sources"],0)

    def test_weak_record_not_diluted_by_repetition(self):
        one=initial_support(memory(.1),{},0)
        many=initial_support(memory(.1,*([.99]*9)),{},0)
        self.assertEqual(one["initial_planning_score_ceiling"],many["initial_planning_score_ceiling"])

    def test_missing_and_conflicting_evidence_only_lower_support(self):
        initial=initial_support(memory(.9),{},0)
        gap=propagate(initial,gaps=["missing"],conflict_count=0,derivations_held=False)
        conflict=propagate(initial,gaps=["missing"],conflict_count=1,derivations_held=True)
        self.assertLessEqual(conflict["planning_score_ceiling"],gap["planning_score_ceiling"])
        self.assertLessEqual(gap["planning_score_ceiling"],initial["initial_planning_score_ceiling"])
        self.assertEqual(conflict["status"],"unresolved")
        self.assertFalse(gap["missing_evidence_is_negative_evidence"])
        self.assertIsNone(gap["calibrated_probability_interval"])

    def test_no_records_or_bad_metadata_not_positive_support(self):
        for m in ({},memory(float("nan")),memory(2)):
            initial=initial_support(m,{},0)
            self.assertEqual(initial["initial_planning_score_ceiling"],0)

    def test_native_decision_count_boost_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=DecisionEvidenceStore(Path(tmp)/"decision.sqlite3")
            receipt=propagate(initial_support(memory(.9),{},0),gaps=["missing"],conflict_count=0,derivations_held=False)
            cycle={"cycle_id":"one","goal":"fixture","confidence":receipt["planning_score_ceiling"],"uncertainty":receipt,
                   "candidate_plan":["review"],"memory_recall":{"count":1}}
            a=store.build(cycle)
            b=store.build({**cycle,"cycle_id":"two","memory_recall":{"count":100},"logic":{"fired_rules":100}})
            first=next(x for x in a["candidates"] if x["candidate_type"]=="bounded_plan")
            second=next(x for x in b["candidates"] if x["candidate_type"]=="bounded_plan")
            self.assertEqual(first["review_score"],second["review_score"])
            self.assertLessEqual(second["review_score"],receipt["planning_score_ceiling"])
