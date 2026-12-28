import unittest
from types import SimpleNamespace
from services.fabric.msc_plan_rollback import verify_model,assess_step,parse,SCHEMA

def fixture():
    return {"initial":1,"forward":{"expected":1,"replacement":2},
            "compensation":{"expected":2,"replacement":1}}
def report():
    return {"step_id":"a","compensation_capability_id":"test.restore","compensation_revision":1,"fixture":fixture()}
def risk(reversible="reversible_claimed",effect="potential_mutation",scope="same_project"):
    return {"step_id":"a","required":True,"catalog_effect":effect,
            "reported_reversibility":reversible,"reported_scope":scope}
def registry(method="POST",revision=1):
    return SimpleNamespace(by_id={"test.restore":SimpleNamespace(lifecycle="active",revision=revision,method=method)})

class RollbackTests(unittest.TestCase):
    def test_isolated_restoration_and_stale_rejection(self):
        r=verify_model(fixture())
        self.assertTrue(r["isolated_model_passed"])
        self.assertTrue(r["checks"]["stale_compensation_rejected"])
        self.assertFalse(r["native_compensation_tested"])
    def test_nonrestoring_compensation_fails(self):
        f=fixture();f["compensation"]["replacement"]=3
        self.assertFalse(verify_model(f)["isolated_model_passed"])
    def test_wrong_expected_value_fails(self):
        f=fixture();f["compensation"]["expected"]=4
        self.assertFalse(verify_model(f)["isolated_model_passed"])
    def test_irreversible_never_described_as_verified(self):
        r=assess_step(risk("irreversible"),report(),registry())
        self.assertEqual(r["status"],"reported_irreversible")
        self.assertFalse(r["reversible_verified"])
    def test_model_only_even_matching_catalog(self):
        r=assess_step(risk(),report(),registry())
        self.assertEqual(r["status"],"isolated_model_only")
        self.assertFalse(r["native_rollback_verified"])
        self.assertTrue(r["review_hold"])
    def test_wrong_revision_or_read_compensation_held(self):
        for reg in (registry(revision=2),registry(method="GET")):
            self.assertEqual(assess_step(risk(),report(),reg)["status"],"compensation_held")
    def test_external_scope_held(self):
        self.assertEqual(assess_step(risk(scope="external"),report(),registry())["status"],"compensation_held")
    def test_missing_report_does_not_infer_reversibility(self):
        self.assertEqual(assess_step(risk(),None,registry())["status"],"compensation_missing")
    def test_invalid_fixture_and_duplicate_rejected(self):
        graph={"declared":True,"steps":[{"id":"a"}]}
        invalid=report();invalid["fixture"]["initial"]=True
        for rows in ([invalid],[report(),report()]):
            with self.assertRaises(ValueError):parse({"plan_rollback":{"schema":SCHEMA,"steps":rows}},graph)

    def test_fault_prefix_rehearsal_compensates_reverse_order(self):
        from services.fabric.msc_plan_rollback import rehearse_variant
        reports={"a":report(),"b":{**report(),"step_id":"b","fixture":{"initial":8,
            "forward":{"expected":8,"replacement":9},
            "compensation":{"expected":9,"replacement":8}}}}
        steps={"a":assess_step(risk(),reports["a"],registry()),
               "b":assess_step({**risk(),"step_id":"b"},reports["b"],registry())}
        r=rehearse_variant(["a","b"],reports,steps)
        self.assertTrue(r["isolated_model_passed"])
        self.assertEqual(r["tested_prefix_count"],3)
        self.assertFalse(r["native_compensation_validated"])
        self.assertFalse(r["execution_allowed"])
    def test_irreversible_and_missing_compensation_cannot_pass_rehearsal(self):
        from services.fabric.msc_plan_rollback import rehearse_variant
        steps={"a":assess_step(risk("irreversible"),report(),registry()),
               "b":assess_step({**risk(),"step_id":"b"},None,registry())}
        r=rehearse_variant(["a","b"],{"a":report()},steps)
        self.assertFalse(r["isolated_model_passed"])
        self.assertEqual(r["unrehearsable_step_ids"],["a","b"])
    def test_invalid_compensation_allows_no_rollback_certification(self):
        from services.fabric.msc_plan_rollback import rehearse_variant
        defective=report()
        defective["fixture"]["compensation"]["replacement"]=7
        steps={"a":assess_step(risk(),defective,registry())}
        r=rehearse_variant(["a"],{"a":defective},steps)
        self.assertFalse(r["isolated_model_passed"])
