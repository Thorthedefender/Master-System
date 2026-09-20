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

    def test_correction_requires_value(self):
        self.store.create_person("Example Person", "self", person_id="person-example")
        item = self.store.add_assertion(
            "person-example", "preference.test", "old", "inferred", "msc", confidence=0.5
        )
        with self.assertRaises(ValueError):
            self.store.review_assertion(item["assertion_id"], "corrected", "person-example")


if __name__ == "__main__":
    unittest.main()
