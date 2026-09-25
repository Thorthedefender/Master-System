import tempfile
import unittest
from pathlib import Path

from services.identity.msc_identity_store import HumanIdentityStore


class HumanIdentityStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = HumanIdentityStore(Path(self.temp.name) / "identity.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_person_and_assertion_lifecycle_preserves_provenance(self):
        person = self.store.create_person("Example Person", "self", person_id="person-example")
        self.assertEqual(person["person"]["person_id"], "person-example")

        inferred = self.store.add_assertion(
            "person-example",
            "preference.work_style",
            "quiet mornings",
            "inferred",
            "msc-learning-fabric",
            source_ref="memory:abc",
            confidence=0.62,
        )
        self.assertEqual(inferred["review_state"], "pending")
        self.assertEqual(inferred["evidence_class"], "inferred")

        reviewed = self.store.review_assertion(
            inferred["assertion_id"],
            "corrected",
            "person-example",
            note="First-person correction",
            corrected_value="late evenings",
        )
        self.assertEqual(reviewed["assertion"]["review_state"], "corrected")
        correction = reviewed["correction"]
        self.assertEqual(correction["evidence_class"], "self_corrected")
        self.assertEqual(correction["review_state"], "confirmed")
        self.assertEqual(correction["supersedes_id"], inferred["assertion_id"])

        full = self.store.get_person("person-example")
        self.assertEqual(len(full["assertions"]), 2)
        old = next(x for x in full["assertions"] if x["assertion_id"] == inferred["assertion_id"])
        new = next(x for x in full["assertions"] if x["assertion_id"] == correction["assertion_id"])
        self.assertEqual(old["value"], "quiet mornings")
        self.assertEqual(new["value"], "late evenings")

        profile = self.store.resolved_profile("person-example")
        self.assertEqual(profile["profile"]["preference.work_style"]["value"], "late evenings")
        self.assertEqual(profile["profile"]["preference.work_style"]["evidence_class"], "self_corrected")
        reviewed_old = self.store.get_assertion(inferred["assertion_id"])
        self.assertEqual(len(reviewed_old["reviews"]), 1)
        self.assertEqual(reviewed_old["reviews"][0]["action"], "corrected")
        self.assertEqual(reviewed_old["reviews"][0]["corrected_value"], "late evenings")

    def test_first_person_self_attested_defaults_confirmed(self):
        self.store.create_person("Example Person", "self", person_id="person-example")
        item = self.store.add_assertion(
            "person-example",
            "internal.intent",
            {"goal": "learn"},
            "first_person_self_attested",
            "person-example",
        )
        self.assertEqual(item["review_state"], "confirmed")
        self.assertEqual(item["value"], {"goal": "learn"})

    def test_conflicting_assertion_remains_explicit(self):
        self.store.create_person("Example Person", "household_member", person_id="person-example")
        self.store.add_assertion(
            "person-example", "fact.location", "A", "documented_sourced", "document:1",
            confidence=0.95, review_state="confirmed"
        )
        self.store.add_assertion(
            "person-example", "fact.location", "B", "conflicting_unresolved", "document:2",
            confidence=0.8
        )
        state = self.store.state()
        self.assertEqual(state["summary"]["conflicting_unresolved"], 1)
        self.assertTrue(state["policy"]["provenance_preserved"])
        self.assertFalse(state["policy"]["silent_overwrite"])

    def test_relationship_permissions_are_explicit_and_provenanced(self):
        self.store.create_person("Person A", "self", person_id="person-a")
        self.store.create_person("Person B", "household_member", person_id="person-b")
        relation = self.store.link_people(
            "person-a", "person-b", "caregiver",
            permissions=["view", "add", "validate"],
            provenance="owner-declared",
        )
        self.assertEqual(relation["role"], "caregiver")
        self.assertEqual(relation["permissions"], ["add", "validate", "view"])
        full = self.store.get_person("person-b")
        self.assertEqual(len(full["relationships"]), 1)
        self.assertEqual(full["relationships"][0]["provenance"], "owner-declared")
        self.assertEqual(self.store.state()["summary"]["relationships"], 1)

    def test_authority_modes_and_relationship_access_are_explicit(self):
        owner = self.store.create_person(
            "Owner", "self", person_id="person-owner", authority_mode="self_controlled"
        )
        child = self.store.create_person(
            "Dependent", "household_member", person_id="person-child", authority_mode="guardian_managed"
        )
        adult = self.store.create_person(
            "Adult", "household_member", person_id="person-adult", authority_mode="self_controlled"
        )
        self.assertEqual(owner["person"]["authority_mode"], "self_controlled")
        self.assertEqual(child["person"]["authority_mode"], "guardian_managed")
        self.assertEqual(adult["person"]["authority_mode"], "self_controlled")

        relation = self.store.link_people(
            "person-owner",
            "person-child",
            "parent",
            permissions=["view", "add", "validate", "correct", "administer"],
            provenance="guardian-declared",
        )
        self.assertEqual(relation["target_person_id"], "person-child")
        access = self.store.access_for("person-owner", "person-child")
        self.assertFalse(access["self_access"])
        self.assertEqual(access["target_authority_mode"], "guardian_managed")
        self.assertTrue({"view", "add", "validate", "correct", "administer"}.issubset(set(access["permissions"])))
        self.assertTrue(self.store.can("person-owner", "person-child", "correct"))
        self.assertFalse(self.store.can("person-owner", "person-adult", "correct"))

        self_access = self.store.access_for("person-adult", "person-adult")
        self.assertTrue(self_access["self_access"])
        self.assertEqual(set(self_access["permissions"]), set(self.store.state()["permissions"]))

    def test_guardian_correction_never_masquerades_as_self_correction(self):
        self.store.create_person(
            "Dependent", "household_member", person_id="person-child", authority_mode="guardian_managed"
        )
        original = self.store.add_assertion(
            "person-child", "preference.example", "old", "inferred", "learning-fabric", confidence=0.5
        )
        reviewed = self.store.review_assertion(
            original["assertion_id"],
            "corrected",
            "person-parent",
            corrected_value="guardian correction",
            correction_evidence_class="third_party_reported",
        )
        self.assertEqual(reviewed["correction"]["evidence_class"], "third_party_reported")
        self.assertEqual(reviewed["correction"]["source_actor"], "person-parent")
        self.assertNotEqual(reviewed["correction"]["evidence_class"], "self_corrected")

    def test_correction_requires_value_without_mutating_original(self):
        self.store.create_person("Example Person", "self", person_id="person-example")
        item = self.store.add_assertion(
            "person-example", "preference.test", "old", "inferred", "msc", confidence=0.5
        )
        with self.assertRaises(ValueError):
            self.store.review_assertion(item["assertion_id"], "corrected", "person-example")
        self.assertEqual(self.store.get_assertion(item["assertion_id"])["review_state"], "pending")


if __name__ == "__main__":
    unittest.main()
