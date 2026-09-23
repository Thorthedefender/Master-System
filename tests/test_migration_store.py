import tempfile
import unittest
from pathlib import Path

from services.identity.msc_identity_store import HumanIdentityStore
from services.migrations.msc_migration_store import MigrationStore


class MigrationStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.identity = HumanIdentityStore(root / "identity.sqlite3")
        self.migrations = MigrationStore(root / "migrations.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def bundle(self):
        return {
            "schema": "MSC-IDENTITY-SEED-1.0",
            "source": "unit-test",
            "people": [
                {
                    "person_id": "person-alpha",
                    "display_name": "Alpha",
                    "relationship_role": "self",
                    "assertions": [
                        {
                            "subject_key": "preference.response_style",
                            "value": "detailed",
                            "evidence_class": "first_person_self_attested",
                            "source_actor": "person-alpha",
                            "confidence": 1.0,
                        }
                    ],
                },
                {
                    "display_name": "Beta",
                    "relationship_role": "household_member",
                    "assertions": [],
                },
            ],
        }

    def test_plan_requires_hash_locked_approval_before_apply(self):
        plan = self.migrations.create_identity_plan(self.bundle(), "owner-admin")
        self.assertEqual(plan["status"], "draft")
        self.assertEqual(plan["summary"]["people"], 2)
        self.assertEqual(plan["summary"]["assertions"], 1)

        with self.assertRaises(ValueError):
            self.migrations.approve(plan["plan_id"], "owner-admin", "0" * 64)

        approved = self.migrations.approve(
            plan["plan_id"], "owner-admin", plan["bundle_sha256"]
        )
        self.assertEqual(approved["status"], "approved")

        applied = self.migrations.apply_identity_plan(
            plan["plan_id"], self.identity, "owner-admin"
        )
        self.assertEqual(applied["status"], "applied")
        self.assertEqual(len([x for x in applied["targets"] if x["target_kind"] == "identity_person"]), 2)
        self.assertEqual(len([x for x in applied["targets"] if x["target_kind"] == "identity_assertion"]), 1)
        self.assertEqual(self.identity.get_person("person-alpha")["person"]["status"], "active")

    def test_compensating_rollback_archives_people_and_retires_assertions(self):
        plan = self.migrations.create_identity_plan(self.bundle(), "owner-admin")
        self.migrations.approve(plan["plan_id"], "owner-admin", plan["bundle_sha256"])
        applied = self.migrations.apply_identity_plan(plan["plan_id"], self.identity, "owner-admin")

        assertion_id = next(
            x["target_ref"] for x in applied["targets"]
            if x["target_kind"] == "identity_assertion"
        )
        generated_person = next(
            x["target_ref"] for x in applied["targets"]
            if x["target_kind"] == "identity_person" and x["target_ref"] != "person-alpha"
        )

        rolled = self.migrations.rollback_identity_plan(
            plan["plan_id"], self.identity, "owner-admin"
        )
        self.assertEqual(rolled["status"], "rolled_back")
        self.assertEqual(self.identity.get_assertion(assertion_id)["review_state"], "outdated")
        self.assertEqual(self.identity.get_person("person-alpha")["person"]["status"], "archived")
        self.assertEqual(self.identity.get_person(generated_person)["person"]["status"], "archived")
        self.assertTrue(self.identity.get_person("person-alpha")["status_events"])

    def test_collision_stops_before_any_new_people_are_created(self):
        self.identity.create_person("Existing", "self", person_id="person-alpha")
        plan = self.migrations.create_identity_plan(self.bundle(), "owner-admin")
        self.migrations.approve(plan["plan_id"], "owner-admin", plan["bundle_sha256"])

        with self.assertRaises(ValueError):
            self.migrations.apply_identity_plan(plan["plan_id"], self.identity, "owner-admin")

        people = self.identity.list_people()
        self.assertEqual([p["person_id"] for p in people], ["person-alpha"])
        self.assertEqual(self.migrations.get_plan(plan["plan_id"])["status"], "approved")


if __name__ == "__main__":
    unittest.main()
