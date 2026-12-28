import unittest
from services.fabric.msc_parallel_plan import waves,parse,SCHEMA
from services.fabric.msc_plan_resources import DIMENSIONS

def fixture():
    g={"declared":True,"order":["a","b","c"],"required_closure":["a","c"],
       "steps":[{"id":"a","depends_on":[]},{"id":"b","depends_on":[]},{"id":"c","depends_on":["a"]}]}
    a=(2,{"a":{"reads":set(),"writes":{"key"}},"b":{"reads":{"key"},"writes":set()},"c":{"reads":{"other"},"writes":set()}})
    b={"held_steps":[],"excluded_steps":[]}
    v=lambda n:{k:n for k in DIMENSIONS}
    return g,a,b,(v(10),{k:v(4) for k in g["order"]}),True
class ParallelTests(unittest.TestCase):
    def test_read_write_serialized(self):
        rows,held,conflicts=waves(*fixture())
        self.assertEqual(rows[0]["step_ids"],["a"])
        self.assertTrue(conflicts)
        self.assertFalse(held)
    def test_read_read_can_share_review_wave(self):
        g,a,b,r,s=fixture();a[1]["a"]={"reads":{"key"},"writes":set()}
        self.assertEqual(waves(g,a,b,r,s)[0][0]["step_ids"],["a","b"])
    def test_write_write_serialized(self):
        g,a,b,r,s=fixture();a[1]["b"]={"reads":set(),"writes":{"key"}}
        self.assertEqual(waves(g,a,b,r,s)[0][0]["step_ids"],["a"])
    def test_missing_claim_holds_dependents(self):
        g,a,b,r,s=fixture();del a[1]["a"]
        self.assertEqual(waves(g,a,b,r,s)[1],["a","c"])
    def test_uncertain_exclusion_preserved_and_propagated(self):
        g,a,b,r,s=fixture();b.update(held_steps=['a'],excluded_steps=['a'])
        rows,held,_=waves(g,a,b,r,s)
        self.assertEqual(held,['a','c']);self.assertEqual([x['step_ids'] for x in rows],[['b']])
    def test_excluded_prerequisite_holds_descendant(self):
        g,a,b,r,s=fixture();b['excluded_steps']=['a']
        rows,held,_=waves(g,a,b,r,s)
        self.assertEqual(held,['c']);self.assertEqual([x['step_ids'] for x in rows],[['b']])
    def test_unknown_branch_binding_denied(self):
        g,a,b,r,s=fixture();b['held_steps']=['unknown']
        with self.assertRaises(ValueError):waves(g,a,b,r,s)
    def test_missing_envelope_holds_all(self):
        g,a,b,r,s=fixture()
        self.assertEqual(waves(g,a,b,None,s)[1],["a","b","c"])
    def test_envelope_prevents_parallel_wave(self):
        g,a,b,r,s=fixture();a[1]["a"]={"reads":{"key"},"writes":set()}
        r[0].update({k:5 for k in DIMENSIONS})
        self.assertEqual(waves(g,a,b,r,s)[0][0]["step_ids"],["a"])
    def test_wildcard_and_duplicate_rejected(self):
        g,*_=fixture()
        for keys in (["*"],["a","a"]):
            with self.assertRaises(ValueError):
                parse({"plan_access":{"schema":SCHEMA,"max_parallel":2,"steps":[{"step_id":"a","reads":keys,"writes":[]}]}},g)

    def test_native_shared_table_conflict_overrides_disjoint_declared_keys(self):
        from unittest.mock import patch
        from services.fabric.msc_parallel_plan import native_review_waves
        from services.fabric.msc_goal_normalization import digest
        g,a,b,r,s=fixture()
        a[1]["a"]={"reads":set(),"writes":{"one"}}
        a[1]["b"]={"reads":{"two"},"writes":set()}
        c={"cycle_id":"c","observations":{},"evidence":{"plan_graph":g,"plan_branches":b}}
        read={"effect":"read_only","selected_identity_inventory_exact":True,"tables":[{"table":"world_entities"}]}
        write={"effect":"potential_mutation","expected_world_writes":[{"table":"world_entities"}],"expected_external_effects":[]}
        impact={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,
            "steps":[{"step_id":k,"native_footprint_available":True,"blockers":[],"native_footprint":write if k=="a" else read} for k in g["order"]]}
        impact["live_impact_sha256"]=digest(impact)
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r","scope_admitted":True}),patch("services.fabric.msc_parallel_plan.parse",return_value=a),patch("services.fabric.msc_parallel_plan.resource_contract",return_value=r):
            result=native_review_waves(c,{"receipt_sha256":"review"},impact)
        self.assertEqual(result["review_waves"][0]["step_ids"],["a"])
        self.assertTrue(result["serialized_conflicts"])
        self.assertFalse(result["physical_locks_acquired"])

    def test_native_checkpoint_hold_cannot_reenter_parallel_wave(self):
        from unittest.mock import patch
        from services.fabric.msc_parallel_plan import native_review_waves
        from services.fabric.msc_branch_failure_isolation import classify
        from services.fabric.msc_goal_normalization import digest
        g,a,b,r,s=fixture()
        c={"cycle_id":"c","observations":{},"evidence":{"plan_graph":g,"plan_branches":b}}
        read={"effect":"read_only","selected_identity_inventory_exact":True,"tables":[{"table":"world_entities"}]}
        impact={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,
            "steps":[{"step_id":k,"native_footprint_available":True,"blockers":[],"native_footprint":read} for k in g["order"]]}
        impact["live_impact_sha256"]=digest(impact)
        isolation={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","impact_sha256":impact["live_impact_sha256"],
            "execution_allowed":False,"grants_authority":False,"isolation":classify(g,{"a":"uncertain"})}
        isolation["native_isolation_sha256"]=digest(isolation)
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r","scope_admitted":True}),patch("services.fabric.msc_parallel_plan.parse",return_value=a),patch("services.fabric.msc_parallel_plan.resource_contract",return_value=r):
            result=native_review_waves(c,{"receipt_sha256":"review"},impact,isolation=isolation)
            self.assertEqual(result["held_steps"],["a","c"])
            self.assertEqual([x["step_ids"] for x in result["review_waves"]],[["b"]])
            with self.assertRaises(ValueError):native_review_waves(c,{"receipt_sha256":"review"},impact,isolation={**isolation,"cycle_id":"other"})

    def test_invalid_graph_order_rejected_before_wave_generation(self):
        g,a,b,r,s=fixture()
        for order in (["a","a","c"],["c","a","b"]):
            with self.assertRaises(ValueError):waves({**g,"order":order},a,b,r,s)

    def test_native_wave_capacity_serializes_peak_cpu(self):
        from unittest.mock import patch
        from services.fabric.msc_parallel_plan import native_review_waves
        from services.fabric.msc_goal_normalization import digest
        g,a,b,r,s=fixture()
        c={"cycle_id":"c","observations":{},"evidence":{"plan_graph":g,"plan_branches":b}}
        a[1]["a"]={"reads":{"key"},"writes":set()}
        read={"effect":"read_only","selected_identity_inventory_exact":True,"tables":[{"table":"world_entities"}]}
        impact={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,
            "steps":[{"step_id":k,"native_footprint_available":True,"blockers":[],"native_footprint":read} for k in g["order"]]}
        impact["live_impact_sha256"]=digest(impact)
        f={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False,
           "resource_check":{"blockers":[],"sampled_wave_capacity":{"cpu_milli":1500,"disk_bytes":100}}}
        f["live_feasibility_sha256"]=digest(f)
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r","scope_admitted":True}),patch("services.fabric.msc_parallel_plan.parse",return_value=a),patch("services.fabric.msc_parallel_plan.resource_contract",return_value=r):
            result=native_review_waves(c,{"receipt_sha256":"review"},impact,feasibility=f)
            self.assertTrue(result["sampled_wave_capacity_checked"])
            self.assertEqual([x["step_ids"] for x in result["review_waves"]],[["a"],["c"],["b"]])
            self.assertFalse(result["parallel_dispatch_allowed"])
