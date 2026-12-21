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
