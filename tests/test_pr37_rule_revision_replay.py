import copy
import tempfile
import unittest
from pathlib import Path
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_rule_revision_replay import pin,compute,verify

def snapshot():
    rule={"rule_id":"r","name":"rule","priority":1,"enabled":True,
          "when":[{"fact":"a","op":"eq","value":True}],"then":{"x":True}}
    return pin({"a":True},[rule],8,{"a"},None,True)

class RuleRevisionReplayTests(unittest.TestCase):
    def test_exact_replay(self):
        s=snapshot()
        logical={**compute(s),"rule_replay_snapshot":s}
        self.assertTrue(verify(logical,{"a":True})["reproduced"])
        self.assertEqual(logical["facts"],{"a":True,"x":True})

    def test_changed_seed_or_rule_rejected(self):
        for key in ("seed","rules"):
            s=snapshot()
            logical={**compute(s),"rule_replay_snapshot":s}
            if key=="seed":
                s[key]["a"]=False
            else:
                s[key][0]["then"]["x"]=False
            with self.assertRaises(ValueError):
                verify(logical)

    def test_changed_outcome_rejected(self):
        s=snapshot()
        logical={**compute(s),"rule_replay_snapshot":s}
        logical["facts"]["x"]=False
        with self.assertRaisesRegex(ValueError,"outcome_mismatch"):
            verify(logical)

    def test_engine_mismatch_rejected(self):
        s=snapshot()
        s["engine"]="future"
        with self.assertRaises(ValueError):
            compute(s)

    def test_blocked_policy_pinned_without_callback_on_replay(self):
        s=snapshot()
        p=pin(s["seed"],s["rules"],8,{"a"},lambda k:k=="x",True)
        self.assertNotIn("x",compute(p)["facts"])
        self.assertEqual(p["blocked_keys"],["x"])

    def test_stored_revision_replays_after_rule_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=LogicRuleStore(Path(tmp)/"logic.sqlite3")
            created=store.create_rule(name="old",when=[{"fact":"a","op":"eq","value":True}],then={"x":True})
            old=store.evaluate({"a":True},preserve_conflicts=True)
            store.set_enabled(created["rule"]["rule_id"],False)
            self.assertNotIn("x",store.evaluate({"a":True},preserve_conflicts=True)["facts"])
            replay=store.replay_evaluation(old["evaluation_id"])
            self.assertTrue(replay["reproduced"])
            self.assertFalse(replay["current_rule_store_read"])
