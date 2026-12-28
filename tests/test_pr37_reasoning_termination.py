import unittest
from services.fabric.msc_rule_revision_replay import pin,_compute,LEGACY_ENGINE,digest

def rule(name,a,b,value=True):
    return {"rule_id":name,"name":name,"priority":1,"enabled":True,"when":[{"fact":a,"op":"eq","value":True}],"then":{b:value}}

class TerminationTests(unittest.TestCase):
    def test_empty_rules_fixed_point(self):
        r=_compute(pin({"a":True},[],8,{"a"},None,True))
        self.assertEqual(r["reasoning_termination"]["reason"],"fixed_point")
        self.assertEqual(len(r["reasoning_termination"]["rounds"]),1)
    def test_nonprogress_stops(self):
        r=_compute(pin({"a":True},[rule("a","a","a")],8,{"a"},None,True))
        self.assertEqual(r["reasoning_termination"]["reason"],"fixed_point")
        self.assertTrue(r["reasoning_termination"]["rounds"][0]["repeated_state"])
    def test_round_cap_holds_all_derived_facts(self):
        r=_compute(pin({"a":True},[rule("b","a","b"),rule("c","b","c")],1,{"a"},None,True))
        self.assertEqual(r["facts"],{"a":True})
        self.assertEqual(r["reasoning_termination"]["reason"],"round_limit")
        self.assertTrue(r["reasoning_termination"]["review_hold"])
    def test_conflict_preserved(self):
        r=_compute(pin({"a":True},[rule("b","a","b"),rule("c","a","b",False)],8,{"a"},None,True))
        self.assertEqual(r["reasoning_termination"]["reason"],"conflict")
        self.assertEqual(r["facts"],{"a":True})
    def test_completed_chain(self):
        r=_compute(pin({"a":True},[rule("b","a","b"),rule("c","b","c")],8,{"a"},None,True))
        self.assertEqual(r["facts"],{"a":True,"b":True,"c":True})
        self.assertEqual([x["new_key_count"] for x in r["reasoning_termination"]["rounds"]],[1,1,0])
    def test_old_engine_replays_without_new_semantics(self):
        s=pin({"a":True},[rule("b","a","b")],1,{"a"},None,True)
        s["engine"]=LEGACY_ENGINE
        s["snapshot_sha256"]=digest({k:v for k,v in s.items() if k!="snapshot_sha256"})
        r=_compute(s)
        self.assertEqual(r["facts"],{"a":True,"b":True})
        self.assertNotIn("reasoning_termination",r)
