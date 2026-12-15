import tempfile
import unittest
from pathlib import Path

from services.projects.msc_project_registry import ProjectRegistry


class ProjectRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ProjectRegistry(
            Path(self.temp.name) / "projects.sqlite3"
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_project_people_components_and_runtime_are_durable(self):
        project = self.store.register_project(
            project_id="learning-thor",
            title="Learning Thor",
            project_kind="chatgpt_project_migration",
            source_project_label="Learning Thor",
            source_migration_plan_id="migration-test",
            primary_relation_id="rel-test",
            metadata={
                "blueprint_schema": "MSC-LEARNING-THOR-PROJECT-BLUEPRINT-1.0"
            },
            actor="owner-admin",
        )
        self.assertEqual(project["project_id"], "learning-thor")
        self.assertEqual(project["stable_key"], "learning-thor")

        self.store.bind_person(
            "learning-thor",
            role="actor",
            person_id="person-thor",
            source_labels=["Thor"],
            metadata={
                "canonical": True,
                "global_aliases_created": False,
            },
            actor="owner-admin",
        )
        self.store.bind_person(
            "learning-thor",
            role="counterpart",
            person_id="person-ellie",
            source_labels=["Els", "Ellie", "Elli"],
            metadata={
                "canonical": True,
                "global_aliases_created": False,
            },
            actor="owner-admin",
        )
        linked = self.store.link_artifact(
            "learning-thor",
            artifact_id="artifact-timeline",
            job_id="job-learning-thor",
            relative_path="Thor-Ellie Timeline 2026-09-15.md",
            artifact_sha256="c" * 64,
            artifact_class="CURRENT_TIMELINE",
            era="CURRENT_HOUSE_C_POST_BREAKUP",
            source_tier="TIMELINE_DERIVED_FROM_TIER1",
            domain="timeline",
            artifact_type="timeline_or_event_data",
            proposed_route="timeline/learning-thor/current",
            source_state="active",
            metadata={
                "event_date_from_path": "2026-09-15",
                "raw_bytes_copied": False,
            },
            actor="ingest",
        )
        self.assertFalse(linked["deduplicated"])
        again = self.store.link_artifact(
            "learning-thor",
            artifact_id="artifact-timeline",
            job_id="job-learning-thor",
            relative_path="Thor-Ellie Timeline 2026-09-15.md",
            artifact_sha256="c" * 64,
            artifact_class="CURRENT_TIMELINE",
            era="CURRENT_HOUSE_C_POST_BREAKUP",
            source_tier="TIMELINE_DERIVED_FROM_TIER1",
            domain="timeline",
            artifact_type="timeline_or_event_data",
            proposed_route="timeline/learning-thor/current",
            source_state="active",
            metadata={
                "event_date_from_path": "2026-09-15",
                "raw_bytes_copied": False,
            },
            actor="ingest",
        )
        self.assertTrue(again["deduplicated"])
        facet = self.store.set_artifact_facet(
            "learning-thor",
            "artifact-timeline",
            facet="relational_replay_source",
            metadata={
                "owner_review_required": True,
                "live_state_auto_mutation": False,
            },
            actor="ingest",
        )
        self.assertFalse(facet["deduplicated"])
        facet_again = self.store.set_artifact_facet(
            "learning-thor",
            "artifact-timeline",
            facet="relational_replay_source",
            metadata={
                "owner_review_required": True,
                "live_state_auto_mutation": False,
            },
            actor="ingest",
        )
        self.assertTrue(facet_again["deduplicated"])

        self.store.bind_component(
            "learning-thor",
            component_id="runtime_control_plane",
            title="Growth Engine V2.2 control plane",
            binding_kind="native",
            implementation=[
                "services/relational/msc_relational_runtime.py"
            ],
            source_status="present",
            owner_review_required=False,
            actor="owner-admin",
        )
        self.store.record_runtime_run(
            "learning-thor",
            run_id="rel-run-test",
            runtime_kind="relational_v2_2",
            relation_id="rel-test",
            status="PASS",
            local_date="2026-09-28",
            metadata={
                "migration_plan_id": "migration-test",
                "writeback_receipt_id": "receipt-test",
            },
            actor="owner-admin",
        )

        stored = self.store.get_project("learning-thor")
        self.assertEqual(stored["summary"]["people"], 2)
        self.assertEqual(stored["summary"]["artifacts"], 1)
        self.assertEqual(stored["summary"]["active_artifacts"], 1)
        self.assertEqual(
            stored["artifacts"][0]["artifact_id"],
            "artifact-timeline",
        )
        self.assertFalse(
            stored["artifacts"][0]["metadata"]["raw_bytes_copied"]
        )
        self.assertEqual(stored["summary"]["artifact_facets"], 1)
        self.assertEqual(
            stored["summary"]["artifacts_by_facet"],
            {"relational_replay_source": 1},
        )
        self.assertFalse(
            stored["artifact_facets"][0]["metadata"][
                "live_state_auto_mutation"
            ]
        )
        self.assertEqual(stored["summary"]["components"], 1)
        self.assertEqual(stored["summary"]["runtime_runs"], 1)
        people = {
            item["role"]: item
            for item in stored["people"]
        }
        self.assertEqual(
            people["counterpart"]["source_labels"],
            ["Elli", "Ellie", "Els"],
        )
        self.assertFalse(
            people["counterpart"]["metadata"]["global_aliases_created"]
        )
        self.assertEqual(
            stored["runtime_runs"][0]["run_id"],
            "rel-run-test",
        )
        event_types = {
            item["event_type"]
            for item in stored["events"]
        }
        self.assertIn("PROJECT_REGISTERED", event_types)
        self.assertIn("PROJECT_PERSON_BOUND", event_types)
        self.assertIn("PROJECT_ARTIFACT_LINKED", event_types)
        self.assertIn("PROJECT_ARTIFACT_FACET_ADDED", event_types)
        self.assertIn("PROJECT_COMPONENT_BOUND", event_types)
        self.assertIn("PROJECT_RUNTIME_RUN_RECORDED", event_types)

    def test_register_project_refresh_is_idempotent(self):
        self.store.register_project(
            project_id="learning-thor",
            title="Learning Thor",
            project_kind="chatgpt_project_migration",
            source_migration_plan_id="migration-one",
            metadata={"revision": 1},
            actor="owner-admin",
        )
        refreshed = self.store.register_project(
            project_id="learning-thor",
            title="Learning Thor",
            project_kind="chatgpt_project_migration",
            source_migration_plan_id="migration-two",
            primary_relation_id="rel-two",
            metadata={"revision": 2},
            actor="owner-admin",
        )
        self.assertEqual(refreshed["project_id"], "learning-thor")
        self.assertEqual(
            refreshed["source_migration_plan_id"],
            "migration-two",
        )
        self.assertEqual(refreshed["primary_relation_id"], "rel-two")
        self.assertEqual(refreshed["metadata"]["revision"], 2)
        state = self.store.state()
        self.assertEqual(state["summary"]["projects"], 1)
        self.assertEqual(state["summary"]["active"], 1)


if __name__ == "__main__":
    unittest.main()
