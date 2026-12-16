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

    def test_alias_and_ingest_mentions_resolve_without_silent_person_creation(self):
        self.store.create_person(
            "Elizabeth Example",
            "household_member",
            person_id="person-els",
        )
        self.store.add_alias(
            "person-els",
            "Els",
            source="owner_declared",
        )
        self.store.create_person(
            "Thor Example",
            "self",
            person_id="person-thor",
        )

        alias_resolution = self.store.resolve_reference("Els")
        self.assertEqual(alias_resolution["status"], "candidate")
        self.assertIsNone(alias_resolution["person_id"])
        self.assertEqual(alias_resolution["matches"][0]["person_id"], "person-els")
        id_resolution = self.store.resolve_reference("person-thor")
        self.assertIsNone(id_resolution["person_id"])
        self.assertEqual(id_resolution["matches"][0]["person_id"], "person-thor")

        resolved = self.store.register_mention(
            "Els",
            source_kind="ingest_artifact",
            source_ref="art-conversation",
            relationship_role="participant",
            confidence=0.99,
            provenance={"relative_path": "conversation.png"},
        )
        self.assertEqual(resolved["status"], "unresolved")
        self.assertIsNone(resolved["resolved_person_id"])

        unresolved = self.store.register_mention(
            "Mike from roofing",
            source_kind="ingest_artifact",
            source_ref="art-conversation",
            relationship_role="mentioned",
            confidence=0.75,
            provenance={"relative_path": "conversation.png"},
        )
        self.assertEqual(unresolved["status"], "unresolved")
        self.assertIsNone(unresolved["resolved_person_id"])
        self.assertEqual(
            self.store.state()["summary"]["people"],
            2,
            "unresolved mentions must never silently create people",
        )
        self.assertEqual(
            self.store.state()["summary"]["unresolved_mentions"],
            2,
        )

        self.store.create_person(
            "Michael Roofer",
            "household_member",
            person_id="person-mike",
        )
        corrected = self.store.resolve_mention(
            unresolved["mention_id"],
            "person-mike",
            actor="owner-admin",
            note="owner confirmed historical reference",
        )
        self.assertEqual(corrected["status"], "resolved")
        self.assertEqual(corrected["resolved_person_id"], "person-mike")
        self.assertEqual(self.store.state()["summary"]["unresolved_mentions"], 1)

        person = self.store.get_person("person-els")
        self.assertEqual(person["aliases"][0]["alias"], "Els")

    def test_mention_inventory_pages_without_hiding_older_identity_work(self):
        created = []
        for index in range(5):
            item = self.store.register_mention(
                f"Unknown Person {index}",
                source_kind="ingest_artifact",
                source_ref=f"artifact-{index}",
                relationship_role="mentioned",
                confidence=0.5,
            )
            created.append(item["mention_id"])

        page1 = self.store.mention_inventory(
            status="unresolved",
            source_kind="ingest_artifact",
            limit=2,
            offset=0,
        )
        page2 = self.store.mention_inventory(
            status="unresolved",
            source_kind="ingest_artifact",
            limit=2,
            offset=page1["next_offset"],
        )
        page3 = self.store.mention_inventory(
            status="unresolved",
            source_kind="ingest_artifact",
            limit=2,
            offset=page2["next_offset"],
        )
        self.assertEqual(page1["total"], 5)
        self.assertFalse(page1["complete"])
        self.assertEqual(page1["next_offset"], 2)
        self.assertEqual(page2["next_offset"], 4)
        self.assertTrue(page3["complete"])
        self.assertIsNone(page3["next_offset"])
        ids = [
            item["mention_id"]
            for page in (page1, page2, page3)
            for item in page["mentions"]
        ]
        self.assertEqual(set(ids), set(created))
        self.assertEqual(len(ids), len(set(ids)))

        state = self.store.state()
        self.assertEqual(
            state["mentions_window"]["total"],
            5,
        )
        self.assertTrue(state["mentions_window"]["complete"])

    def test_ingest_artifact_refs_for_normalized_mention_is_direct_and_complete(self):
        first = self.store.register_mention(
            "Historical Alias",
            source_kind="ingest_artifact",
            source_ref="artifact-a",
            relationship_role="participant",
            confidence=0.8,
        )
        self.store.register_mention(
            "Historical Alias",
            source_kind="ingest_artifact",
            source_ref="artifact-b",
            relationship_role="mentioned",
            confidence=0.7,
        )
        self.store.register_mention(
            "Historical Alias",
            source_kind="manual",
            source_ref="manual-note",
            relationship_role="mentioned",
            confidence=1.0,
        )
        refs = self.store.ingest_artifact_refs_for_normalized_mention(
            first["normalized_text"]
        )
        self.assertEqual(refs, ["artifact-a", "artifact-b"])

    def test_create_person_from_mention_is_atomic_and_reconciles_exact_references(self):
        first = self.store.register_mention(
            "Jamie Historical",
            source_kind="ingest_artifact",
            source_ref="art-jamie-1",
            relationship_role="participant",
            confidence=0.8,
            provenance={"relative_path": "chat-1.png"},
        )
        second = self.store.register_mention(
            "Jamie Historical",
            source_kind="ingest_artifact",
            source_ref="art-jamie-2",
            relationship_role="mentioned",
            confidence=0.7,
            provenance={"relative_path": "chat-2.png"},
        )
        self.assertEqual(first["status"], "unresolved")
        self.assertEqual(second["status"], "unresolved")

        created = self.store.create_person_from_mention(
            first["mention_id"],
            actor="owner-admin",
            person_id="person-jamie",
            display_name="Jamie Historical",
            relationship_role="household_member",
            note="owner created canonical identity from historical ingest",
        )
        self.assertEqual(
            created["person"]["person"]["person_id"],
            "person-jamie",
        )
        self.assertEqual(created["mention"]["status"], "resolved")
        self.assertEqual(
            created["mention"]["resolved_person_id"],
            "person-jamie",
        )
        self.assertEqual(
            created["mention"]["resolution_basis"],
            "owner_created_person",
        )

        mentions = {
            item["mention_id"]: item
            for item in self.store.list_mentions(limit=20)
        }
        self.assertIsNone(mentions[second["mention_id"]]["resolved_person_id"])
        self.assertEqual(
            mentions[second["mention_id"]]["resolution_basis"],
            "explicit_authorized_association_required",
        )

        with self.store.connect() as con:
            event = con.execute(
                """
                SELECT event_type,payload_json
                FROM person_mention_events
                WHERE mention_id=? AND event_type='CREATE_PERSON_AND_RESOLVE'
                """,
                (first["mention_id"],),
            ).fetchone()
        self.assertIsNotNone(event)
        self.assertIn("person-jamie", event["payload_json"])

        with self.assertRaises(ValueError):
            self.store.create_person_from_mention(
                first["mention_id"],
                actor="owner-admin",
                person_id="person-jamie-duplicate",
            )
        self.assertEqual(self.store.state()["summary"]["people"], 1)

    def test_unresolved_ingest_mention_can_auto_resolve_after_alias_is_added(self):
        mention = self.store.register_mention(
            "Els",
            source_kind="ingest_artifact",
            source_ref="art-late-alias",
            relationship_role="participant",
            confidence=0.9,
        )
        self.assertEqual(mention["status"], "unresolved")

        self.store.create_person(
            "Elizabeth Example",
            "household_member",
            person_id="person-els-late",
        )
        self.store.add_alias(
            "person-els-late",
            "Els",
            source="owner_declared",
        )

        replayed = self.store.register_mention(
            "Els",
            source_kind="ingest_artifact",
            source_ref="art-late-alias",
            relationship_role="participant",
            confidence=0.9,
        )
        self.assertEqual(replayed["mention_id"], mention["mention_id"])
        self.assertEqual(replayed["status"], "unresolved")
        self.assertIsNone(replayed["resolved_person_id"])

        with self.store.connect() as c:
            events = [
                dict(row)
                for row in c.execute(
                    """
                    SELECT * FROM person_mention_events
                    WHERE mention_id=?
                    ORDER BY created_at,event_id
                    """,
                    (mention["mention_id"],),
                ).fetchall()
            ]
        self.assertFalse(
            any(
                item["event_type"] == "AUTO_RESOLVE_REFERENCE_UPDATE"
                for item in events
            )
        )

    def test_alias_creation_immediately_reconciles_matching_unresolved_ingest_mentions(self):
        mention = self.store.register_mention(
            "Els",
            source_kind="ingest_artifact",
            source_ref="art-immediate-alias",
            relationship_role="participant",
            confidence=0.9,
        )
        self.assertEqual(mention["status"], "unresolved")

        self.store.create_person(
            "Elizabeth Example",
            "household_member",
            person_id="person-els-immediate",
        )
        self.store.add_alias(
            "person-els-immediate",
            "Els",
            source="owner_declared",
        )

        updated = next(
            item
            for item in self.store.list_mentions(limit=20)
            if item["mention_id"] == mention["mention_id"]
        )
        self.assertEqual(updated["status"], "unresolved")
        self.assertIsNone(updated["resolved_person_id"])
        self.assertEqual(
            updated["resolution_basis"],
            "explicit_authorized_association_required",
        )

        with self.store.connect() as c:
            events = [
                dict(row)
                for row in c.execute(
                    """
                    SELECT * FROM person_mention_events
                    WHERE mention_id=?
                    ORDER BY created_at,event_id
                    """,
                    (mention["mention_id"],),
                ).fetchall()
            ]
        self.assertFalse(
            any(
                item["event_type"] == "AUTO_RESOLVE_REFERENCE_UPDATE"
                for item in events
            )
        )

    def test_ambiguous_exact_alias_stays_unresolved(self):
        self.store.create_person(
            "Person One",
            "household_member",
            person_id="person-one",
        )
        self.store.create_person(
            "Person Two",
            "household_member",
            person_id="person-two",
        )
        self.store.add_alias("person-one", "Alex", source="owner_declared")
        self.store.add_alias("person-two", "Alex", source="owner_declared")

        resolution = self.store.resolve_reference("Alex")
        self.assertEqual(resolution["status"], "ambiguous")
        self.assertEqual(len(resolution["matches"]), 2)

        mention = self.store.register_mention(
            "Alex",
            source_kind="ingest_artifact",
            source_ref="art-ambiguous",
            relationship_role="participant",
            confidence=0.8,
        )
        self.assertEqual(mention["status"], "unresolved")
        self.assertEqual(
            mention["resolution_basis"],
            "explicit_authorized_association_required",
        )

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
