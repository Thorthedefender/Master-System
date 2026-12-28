import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime
from services.identity.msc_identity_store import HumanIdentityStore
from services.migrations.msc_migration_store import MigrationStore
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.projects.msc_project_registry import ProjectRegistry


class MigrationRuntimeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_identity = server_runtime.IDENTITY_STORE
        cls.original_migrations = server_runtime.MIGRATION_STORE
        cls.original_relational = server_runtime.RELATIONAL_STORE
        cls.original_projects = server_runtime.PROJECT_REGISTRY
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        server_runtime.IDENTITY_STORE = HumanIdentityStore(root / "identity.sqlite3")
        server_runtime.MIGRATION_STORE = MigrationStore(root / "migrations.sqlite3")
        server_runtime.RELATIONAL_STORE = RelationalCalibrationStore(
            root / "relational.sqlite3"
        )
        server_runtime.PROJECT_REGISTRY = ProjectRegistry(
            root / "projects.sqlite3"
        )
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        server_runtime.IDENTITY_STORE = cls.original_identity
        server_runtime.MIGRATION_STORE = cls.original_migrations
        server_runtime.RELATIONAL_STORE = cls.original_relational
        server_runtime.PROJECT_REGISTRY = cls.original_projects
        cls.temp.cleanup()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        raw = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if raw is not None else {}
        conn.request(method, path, body=raw, headers=headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8") or "{}")
        conn.close()
        return response.status, payload

    def test_source_inventory_is_read_only_and_owner_api_visible(self):
        source_root = Path(self.temp.name) / "legacy-sources"
        source_root.mkdir(exist_ok=True)
        (source_root / "identity.json").write_text(json.dumps({
            "schema": "MSC-IDENTITY-SEED-1.0",
            "source": "runtime-api-test",
            "people": [{
                "person_id": "person-source-test",
                "display_name": "Source Test",
                "relationship_role": "self",
                "assertions": [],
            }],
        }), encoding="utf-8")
        previous = os.environ.get("MSC_MIGRATION_SOURCE_ROOTS")
        os.environ["MSC_MIGRATION_SOURCE_ROOTS"] = str(source_root)
        try:
            status, state = self.request("GET", "/api/migrations/sources?max_files=20")
        finally:
            if previous is None:
                os.environ.pop("MSC_MIGRATION_SOURCE_ROOTS", None)
            else:
                os.environ["MSC_MIGRATION_SOURCE_ROOTS"] = previous

        self.assertEqual(status, 200)
        self.assertEqual(state["schema"], "MSC-MIGRATION-SOURCE-DISCOVERY-1.0")
        self.assertEqual(state["summary"]["candidates"], 1)
        self.assertEqual(state["candidates"][0]["plan_capability"], "normalized_identity_bundle")
        self.assertTrue(state["policy"]["read_only"])
        self.assertFalse(state["policy"]["automatic_import"])

        previous = os.environ.get("MSC_MIGRATION_SOURCE_ROOTS")
        os.environ["MSC_MIGRATION_SOURCE_ROOTS"] = str(source_root)
        try:
            status, preview = self.request("POST", "/api/migrations/translate", {
                "source_id": state["candidates"][0]["source_id"],
                "mapping": {"mode": "normalized_identity_bundle"},
            })
        finally:
            if previous is None:
                os.environ.pop("MSC_MIGRATION_SOURCE_ROOTS", None)
            else:
                os.environ["MSC_MIGRATION_SOURCE_ROOTS"] = previous
        self.assertEqual(status, 200)
        self.assertEqual(preview["schema"], "MSC-MIGRATION-TRANSLATION-PREVIEW-1.0")
        self.assertTrue(preview["policy"]["preview_only"])
        self.assertFalse(preview["policy"]["authoritative_writes"])
        with self.assertRaises(KeyError):
            server_runtime.IDENTITY_STORE.get_person("person-source-test")

    def test_learning_thor_project_bootstrap_uses_explicit_people(self):
        bundle = {
            "schema": "MSC-LEARNING-THOR-MIGRATION-1.0",
            "source": {
                "source_id": "lt-runtime-source",
                "relative_path": "LearningThor.zip",
                "sha256": "b" * 64,
                "hash_status": "complete",
                "size_bytes": 100,
            },
            "package": {
                "kind": "learning-thor-full-ingest",
                "version": "MSC-LT-INGEST-1.0",
                "manifest_member": "01_FILE_MANIFEST.jsonl",
                "summary_member": "04_PACKAGE_SUMMARY.json",
                "raw_project_file_count": 1,
                "raw_screenshot_count": 0,
                "historical_raw_screenshot_pixels_present": False,
            },
            "artifacts": [{
                "relative_path": "Thor-Ellie Timeline.md",
                "sha256": "c" * 64,
                "size_bytes": 100,
                "artifact_class": "CURRENT_TIMELINE",
                "source_tier": "TIMELINE_DERIVED_FROM_TIER1",
                "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                "domain": "timeline",
                "artifact_type": "timeline_or_event_data",
                "destination": "timeline/learning-thor/current",
                "person_ref": None,
                "related_person_refs": ["Thor", "Els"],
                "evidence_credit": "eligible_once",
                "canonical_reference_paths": [],
            }],
            "phases": [{
                "phase": "source_verify",
                "label": "Verify corpus",
                "requires": [],
                "gate": "verified",
            }],
            "policy": {},
        }
        plan = server_runtime.MIGRATION_STORE.create_learning_thor_plan(
            bundle,
            "owner-admin",
        )
        plan = server_runtime.MIGRATION_STORE.approve(
            plan["plan_id"],
            "owner-admin",
            plan["bundle_sha256"],
        )
        plan = server_runtime.MIGRATION_STORE.mark_learning_thor_started(
            plan["plan_id"],
            "owner-admin",
            {
                "job": {
                    "id": "job-lt-runtime-bootstrap",
                    "source_name": "LearningThor.zip",
                    "source_project": "Learning Thor",
                    "status": "STAGED",
                }
            },
        )

        server_runtime.IDENTITY_STORE.create_person(
            "Thor",
            "self",
            person_id="person-lt-thor",
        )
        server_runtime.IDENTITY_STORE.create_person(
            "Ellie",
            "household_member",
            person_id="person-lt-ellie",
        )

        status, preview = self.request(
            "POST",
            f"/api/migrations/plans/{plan['plan_id']}/bootstrap-preview",
            {"actor": "owner-admin"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(preview["policy"]["source_labels_are_not_identity_ids"])
        counterpart = {
            item["source_label"]: item
            for item in preview["source_label_resolutions"]["counterpart"]
        }
        self.assertEqual(counterpart["Ellie"]["status"], "candidate")
        self.assertIsNone(counterpart["Ellie"]["person_id"])
        self.assertFalse(counterpart["Ellie"]["confirmed_binding"])
        self.assertEqual(counterpart["Els"]["status"], "unresolved")
        self.assertEqual(counterpart["Elli"]["status"], "unresolved")

        status, bound = self.request(
            "POST",
            f"/api/migrations/plans/{plan['plan_id']}/bootstrap",
            {
                "actor": "owner-admin",
                "actor_person_id": "person-lt-thor",
                "counterpart_person_id": "person-lt-ellie",
            },
        )
        self.assertEqual(status, 200)
        self.assertFalse(
            bound["bootstrap"]["policy"]["historical_state_imported"]
        )
        self.assertFalse(bound["bootstrap"]["policy"]["wall_values_imported"])
        relation_id = bound["bootstrap"]["relation"]["relation_id"]
        self.assertTrue(relation_id.startswith("rel-"))
        target = next(
            item
            for item in bound["plan"]["targets"]
            if item["target_kind"] == "relational_project"
        )
        self.assertEqual(target["target_ref"], relation_id)

        project = bound["project"]
        self.assertEqual(project["project_id"], "learning-thor")
        self.assertEqual(project["primary_relation_id"], relation_id)
        people = {
            item["role"]: item
            for item in project["people"]
        }
        self.assertEqual(people["actor"]["person_id"], "person-lt-thor")
        self.assertEqual(
            people["counterpart"]["person_id"],
            "person-lt-ellie",
        )
        self.assertEqual(
            people["counterpart"]["source_labels"],
            ["Elli", "Ellie", "Els"],
        )
        self.assertFalse(
            people["counterpart"]["metadata"]["global_aliases_created"]
        )
        global_els = server_runtime.IDENTITY_STORE.resolve_reference("Els")
        self.assertNotEqual(global_els["status"], "resolved")
        self.assertIsNone(global_els.get("person_id"))
        self.assertGreater(project["summary"]["components"], 0)

        status, project_api = self.request(
            "GET",
            "/api/projects/learning-thor",
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            project_api["project"]["primary_relation_id"],
            relation_id,
        )
        status, projects = self.request("GET", "/api/projects/state")
        self.assertEqual(status, 200)
        self.assertEqual(projects["summary"]["projects"], 1)

    def test_learning_thor_project_state_review_materializes_frozen_history(self):
        project_id = "learning-thor-state-api"
        server_runtime.PROJECT_REGISTRY.register_project(
            project_id=project_id,
            title="Learning Thor State API",
            project_kind="chatgpt_project_migration",
            source_project_label="Learning Thor",
            source_migration_plan_id="migration-state-api",
            actor="owner-admin",
        )
        candidate = server_runtime.PROJECT_REGISTRY.register_ingest_candidate(
            artifact_id="art-project-state-api",
            job_id="job-project-state-api",
            source_name="LearningThor.zip",
            source_project="Learning Thor",
            relative_path=(
                "Growth Engine Runtime/State/GE_Current_Heads.json"
            ),
            artifact_sha256="d" * 64,
            person_id=None,
            confidence=0.99,
            payload={
                "schema": (
                    "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"
                ),
                "project_id": project_id,
                "source_schema": "LT-GE-CURRENT-HEADS-1.1",
                "state_kind": "legacy_current_heads",
                "event_date_from_path": None,
                "data": {
                    "schema": "LT-GE-CURRENT-HEADS-1.1",
                    "as_of_local_date": "2026-09-24",
                    "formal_eod_head": {
                        "date": "2026-09-24",
                        "state": {
                            "Aff": "98 ±2",
                            "R": [54, 22, 19, 13, 3],
                        },
                    },
                },
            },
        )
        self.assertEqual(candidate["status"], "pending")

        status, reviewed = self.request(
            "POST",
            (
                "/api/projects/ingest-candidates/"
                + candidate["candidate_id"]
                + "/review"
            ),
            {
                "actor": "owner-admin",
                "action": "approve",
                "note": "verified frozen current heads",
            },
        )
        self.assertEqual(status, 200)
        approved = reviewed["candidate"]
        self.assertEqual(approved["status"], "approved")
        materialization = approved["materialization"]
        self.assertEqual(
            materialization["status"],
            "materialized_frozen_historical_reference",
        )
        self.assertFalse(
            materialization["writes"]["relational_wall"]
        )
        self.assertFalse(
            materialization["writes"]["calibration_state"]
        )
        self.assertFalse(
            materialization["writes"]["live_runtime_heads"]
        )

        project = server_runtime.PROJECT_REGISTRY.get_project(project_id)
        self.assertEqual(project["summary"]["historical_states"], 1)
        state = project["historical_states"][0]
        self.assertEqual(state["state_kind"], "legacy_current_heads")
        self.assertEqual(
            state["payload"]["formal_eod_head"]["state"]["R"],
            [54, 22, 19, 13, 3],
        )

    def test_hash_approval_apply_and_rollback_over_http(self):
        bundle = {
            "schema": "MSC-IDENTITY-SEED-1.0",
            "source": "runtime-test",
            "people": [{
                "person_id": "person-runtime-migration",
                "display_name": "Runtime Migration",
                "relationship_role": "self",
                "assertions": [{
                    "subject_key": "preference.test",
                    "value": "kept-with-provenance",
                    "evidence_class": "first_person_self_attested",
                    "source_actor": "person-runtime-migration",
                    "confidence": 1.0,
                }],
            }],
        }

        status, created = self.request("POST", "/api/migrations/plans", {
            "bundle": bundle, "actor": "owner-admin"
        })
        self.assertEqual(status, 201)
        plan = created["plan"]
        self.assertEqual(plan["status"], "draft")

        status, approved = self.request(
            "POST", f"/api/migrations/plans/{plan['plan_id']}/approve",
            {"actor": "owner-admin", "expected_sha256": plan["bundle_sha256"]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(approved["plan"]["status"], "approved")

        status, applied = self.request(
            "POST", f"/api/migrations/plans/{plan['plan_id']}/apply",
            {"actor": "owner-admin"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(applied["plan"]["status"], "applied")
        self.assertEqual(
            server_runtime.IDENTITY_STORE.get_person("person-runtime-migration")["person"]["status"],
            "active",
        )

        status, state = self.request("GET", "/api/migrations/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["summary"]["applied"], 1)
        self.assertFalse(state["policy"]["automatic_apply"])

        status, rolled = self.request(
            "POST", f"/api/migrations/plans/{plan['plan_id']}/rollback",
            {"actor": "owner-admin"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(rolled["plan"]["status"], "rolled_back")
        self.assertEqual(
            server_runtime.IDENTITY_STORE.get_person("person-runtime-migration")["person"]["status"],
            "archived",
        )


if __name__ == "__main__":
    unittest.main()
