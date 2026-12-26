import tempfile
import unittest
from pathlib import Path
from services.fabric.msc_contradiction_graph import build_graph,MAX_CLAIMS
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_evidence_envelope import evidence_envelope
from services.fabric.msc_conflict_fabric import ConflictResolutionStore

class ContradictionGraphTests(unittest.TestCase):
    def test_typed_conflicts_keep_both_origins_and_unknown_separate(self):
        evidence=evidence_envelope({"ready":False,"count":1,"unknown":None},
            {"ready":True,"count":True,"unknown":"reported"},{"trace":[]})
        graph=build_graph(evidence,{})
        rows={r["claim_key"]:r for r in graph["disagreements"]}
        self.assertEqual(set(rows),{"ready","count","unknown"})
        self.assertEqual({c["value_type"] for c in rows["count"]["candidates"]},{"int","bool"})
        self.assertEqual(rows["unknown"]["kind"],"unknown_vs_reported")
        self.assertTrue(all(r["winner"] is None for r in rows.values()))
        self.assertEqual({c["origin"]["kind"] for c in rows["ready"]["candidates"]},{"observation","runtime"})

    def test_separate_world_entities_do_not_conflict_by_display_name(self):
        entities=[{"entity_id":i,"name":"same","state":{"ready":value}} for i,value in (("a",True),("b",False))]
        self.assertEqual(build_graph(evidence_envelope({}, {}, {"trace":[]}),{"relevant_entities":entities})["count"],0)

    def test_conflicting_rules_never_overwrite_or_feed_downstream(self):
        with tempfile.TemporaryDirectory() as tmp:
            logic=LogicRuleStore(Path(tmp)/"logic.sqlite3")
            for name,then in (("one",{"ready":True}),("two",{"ready":False})):
                logic.create_rule(name=name,when=[{"fact":"trigger","op":"eq","value":True}],then=then)
            logic.create_rule(name="downstream",when=[{"fact":"ready","op":"eq","value":True}],then={"downstream":True})
            result=logic.evaluate({"trigger":True},preserve_conflicts=True)
            self.assertNotIn("ready",result["facts"])
            self.assertNotIn("downstream",result["facts"])
            self.assertTrue(result["contradiction_guard"]["all_rule_derivations_held"])
            graph=build_graph(evidence_envelope({"trigger":True},{},result),{})
            row=next(r for r in graph["disagreements"] if r["claim_key"]=="ready")
            self.assertEqual(len({x["origin"]["rule_id"] for x in row["candidates"]}),2)
            self.assertTrue(all(x["status"]=="contested" for x in row["candidates"]))

    def test_later_conflict_withholds_prior_derivations(self):
        with tempfile.TemporaryDirectory() as tmp:
            logic=LogicRuleStore(Path(tmp)/"logic.sqlite3")
            logic.create_rule(name="one",when=[{"fact":"trigger","op":"eq","value":True}],then={"ready":True})
            logic.create_rule(name="two",when=[{"fact":"ready","op":"eq","value":True}],then={"ready":False,"dependent":True})
            result=logic.evaluate({"trigger":True},preserve_conflicts=True)
            self.assertEqual(result["facts"],{"trigger":True})
            self.assertEqual(result["contradiction_guard"]["contested_keys"],["ready"])

    def test_graph_budget_holds_not_partial_success(self):
        evidence={"observations":[{"key":"x","value":i} for i in range(MAX_CLAIMS+1)],"declarations":[],"hypotheses":[]}
        with self.assertRaisesRegex(ValueError,"contradiction_scan_budget"):
            build_graph(evidence,{})

    def test_native_conflict_store_keeps_graph_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            graph=build_graph(evidence_envelope({"ready":False},{"ready":True},{"trace":[]}),{})
            store=ConflictResolutionStore(Path(tmp)/"conflicts.sqlite3")
            result=store.analyze({"cycle_id":"fixture","contradiction_graph":graph})
            self.assertEqual(result["count"],1)
            self.assertEqual(result["conflicts"][0]["status"],"open")
            self.assertEqual({x["origin"]["kind"] for x in result["conflicts"][0]["candidates"]},{"observation","runtime"})

    def test_native_rule_equality_distinguishes_bool_and_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            logic=LogicRuleStore(Path(tmp)/"logic.sqlite3")
            logic.create_rule(name="typed",when=[{"fact":"trigger","op":"eq","value":True}],then={"typed_match":True})
            logic.create_rule(name="protected",when=[{"fact":"trigger","op":"eq","value":1}],then={"protected_missing":True})
            result=logic.evaluate({"trigger":1},preserve_conflicts=True,protected_keys={"protected_missing"})
            self.assertNotIn("typed_match",result["facts"])
            self.assertNotIn("protected_missing",result["facts"])
            self.assertTrue(any("protected_missing" in r["held"] for r in result["trace"]))
