import tempfile
import unittest
from pathlib import Path
from services.identity.msc_identity_store import HumanIdentityStore
from services.fabric.msc_identity_grounding import split_identity_claims,identity_key
from services.fabric.msc_logic_rules import LogicRuleStore

class IdentityGroundingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.store=HumanIdentityStore(self.root/"identity.sqlite3")
        for pid,name in (("p-one","Example One"),("p-two","Example Two")):
            self.store.create_person(name,"household_member",person_id=pid)

    def mention(self,ref):
        return self.store.register_mention("Alex",source_kind="ingest_artifact",source_ref=ref)

    def test_unique_alias_and_raw_id_are_only_candidates(self):
        self.store.add_alias("p-one","Alex")
        for raw in ("Alex","Example One","p-one"):
            result=self.store.resolve_reference(raw)
            self.assertEqual(result["status"],"candidate")
            self.assertIsNone(result["person_id"])
            self.assertFalse(result["confirmed_binding"])

    def test_shared_alias_group_does_not_choose_identity(self):
        self.store.add_alias("p-one","Alex")
        self.store.add_alias("p-two","Alex")
        result=self.store.resolve_reference("Alex")
        self.assertEqual(result["status"],"ambiguous")
        self.assertEqual(len(result["matches"]),2)
        item=self.mention("source-one")
        with self.assertRaisesRegex(ValueError,"ambiguous_or_conflicting"):
            self.store.resolve_exact_mention_group(item["mention_id"],"p-one",actor="fixture")
        self.assertEqual(self.mention("source-one")["status"],"unresolved")

    def test_legacy_group_does_not_cross_source(self):
        self.store.add_alias("p-one","Alex")
        one=self.mention("source-one")
        self.mention("source-two")
        result=self.store.resolve_exact_mention_group(one["mention_id"],"p-one",actor="fixture")
        self.assertEqual(result["resolved_count"],1)
        self.assertFalse(result["confirmed_scoped_binding"])
        self.assertEqual(self.mention("source-two")["status"],"unresolved")

    def test_structured_identity_claims_not_logic_inputs(self):
        clean,receipt=split_identity_claims({"person_id":"p-one","identityConfirmed":True,
            "data":{"alias":"Alex","risk":"high"},"temperature":12})
        self.assertEqual(clean,{"data":{"risk":"high"},"temperature":12})
        self.assertEqual(receipt["held_claim_count"],3)
        self.assertEqual(receipt["confirmed_bindings"],[])
        self.assertFalse(receipt["grants_authority"])

    def test_rules_cannot_derive_identity_in_native_filter(self):
        logic=LogicRuleStore(self.root/"logic.sqlite3")
        logic.create_rule(name="fixture",when=[{"fact":"fixture","op":"eq","value":True}],
                          then={"confirmed_identity":"p-one","fixture_result":"candidate"})
        result=logic.evaluate({"fixture":True},blocked_key=identity_key)
        self.assertNotIn("confirmed_identity",result["facts"])
        self.assertEqual(result["facts"]["fixture_result"],"candidate")
