import unittest
from services.fabric.msc_evidence_sufficiency import assess

def fixture(effect="declared_read"):
    ev={"normalized_goal":{"effect":"read_only"},"plan_impact":{"declared":True,
        "steps":[{"declared_effect":effect,"reported_estimate":None}],"actual_effect_verified":False},
        "claim_verification":{"unsupported_applied_keys":[]},"constraint_verification":{"review_hold":False},
        "plan_feasibility":{"review_hold":False}}
    return ev,{"scope_admission_checked":True,"gaps":[],"items":[]},{"count":0},{"initial_planning_score_ceiling":.35}
class EvidenceSufficiencyTests(unittest.TestCase):
    def test_high_impact_held_even_maximum_support(self):
        r=assess(*fixture("potential_mutation"))
        self.assertEqual(r["impact_tier"],"high_impact")
        self.assertTrue(r["review_hold"])
        self.assertEqual(r["threshold"]["minimum_authenticated_sources"],2)
    def test_unknown_not_low_risk(self):
        self.assertEqual(assess(*fixture("unknown"))["impact_tier"],"unknown")
    def test_read_not_authenticated(self):
        r=assess(*fixture())
        self.assertEqual(r["impact_tier"],"declared_read")
        self.assertTrue(r["review_hold"])
    def test_high_reported_risk_raises_tier(self):
        e,m,g,s=fixture()
        e["plan_impact"]["steps"][0]["reported_estimate"]={"maximum_reported_risk":"critical"}
        self.assertEqual(assess(e,m,g,s)["impact_tier"],"high_impact")
    def test_repeated_source_or_preference_claim_not_evidence(self):
        e,m,g,s=fixture()
        s["independent_authenticated_sources"]=100
        e["preference_score"]=1
        r=assess(e,m,g,s)
        self.assertEqual(r["independent_authenticated_sources"],0)
        self.assertFalse(r["preference_score_used"])
    def test_hard_constraint_and_conflict(self):
        e,m,g,s=fixture()
        e["constraint_verification"]["review_hold"]=True
        g["count"]=1
        r=assess(e,m,g,s)
        self.assertIn("hard_constraints_held",r["evidence_reasons"])
        self.assertIn("conflicting_evidence",r["evidence_reasons"])
    def test_low_support_held(self):
        e,m,g,s=fixture();s["initial_planning_score_ceiling"]=.1
        self.assertIn("planning_support_below_minimum",assess(e,m,g,s)["evidence_reasons"])
    def test_no_execution_permission(self):
        r=assess(*fixture())
        self.assertFalse(r["execution_allowed"])
        self.assertFalse(r["grants_authority"])

    def test_one_source_repeated_across_lanes_never_counts_twice(self):
        from services.fabric.msc_evidence_sufficiency import source_diversity
        ref="a"*64
        m={"items":[{"lane":"memory","origin":"import","source_reference_sha256":ref},
                    {"lane":"association","origin":"import","source_reference_sha256":ref},
                    {"lane":"world_entity","origin":"import","source_reference_sha256":"b"*64}]}
        r=source_diversity(m)
        self.assertEqual(r["distinct_observed_origin_count"],2)
        self.assertEqual(r["duplicate_or_correlated_reference_rows"],1)
        self.assertEqual(r["authenticated_independent_source_count"],0)
    def test_unattributed_records_produce_explicit_hold(self):
        e,m,g,seed=fixture()
        m["items"]=[{"lane":"world_relation","origin":None,"source_reference_sha256":None}]
        r=assess(e,m,g,seed)
        self.assertIn("retained_source_provenance_unattributed",r["evidence_reasons"])
        self.assertTrue(r["review_hold"])
    def test_many_distinct_untrusted_origins_still_not_admitted(self):
        e,m,g,seed=fixture()
        m["items"]=[{"lane":"memory","origin":"reported","source_reference_sha256":format(i,"064x")} for i in range(80)]
        r=assess(e,m,g,seed)
        self.assertEqual(r["source_diversity"]["distinct_observed_origin_count"],80)
        self.assertEqual(r["independent_authenticated_sources"],0)
        self.assertFalse(r["preference_score_used"])
    def test_diversity_budget_and_unknown_high_impact_stay_held(self):
        from services.fabric.msc_evidence_sufficiency import source_diversity,MAX_SOURCE_ROWS
        with self.assertRaises(ValueError):
            source_diversity({"items":[{}]*(MAX_SOURCE_ROWS+1)})
        e,m,g,seed=fixture("potential_mutation")
        m["items"]=[{"lane":"memory","origin":"reported","source_reference_sha256":"a"*64}]
        r=assess(e,m,g,seed)
        self.assertEqual(r["impact_tier"],"high_impact")
        self.assertEqual(r["threshold"]["minimum_authenticated_sources"],2)
        self.assertTrue(r["review_hold"])

    def test_malformed_reference_is_unattributed_not_provenance(self):
        from services.fabric.msc_evidence_sufficiency import source_diversity
        r=source_diversity({"items":[{"lane":"memory","origin":"native","source_reference_sha256":"z"*64}]})
        self.assertEqual(r["unattributed_rows"],1)
        self.assertEqual(r["distinct_observed_origin_count"],0)
