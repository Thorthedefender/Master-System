import hashlib
import json
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from services.migrations.msc_learning_thor_execution import (
    LearningThorMigrationExecutionError,
    execute_learning_thor_migration,
)
from services.migrations.msc_learning_thor_translation import (
    BUNDLE_SCHEMA,
    LearningThorSourceTranslator,
)
from services.migrations.msc_learning_thor_project import build_learning_thor_project
from services.migrations.msc_learning_thor_bootstrap import (
    bootstrap_learning_thor_project,
    preview_learning_thor_bootstrap,
)
from services.migrations.msc_migration_store import MigrationStore
from services.identity.msc_identity_store import HumanIdentityStore
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.migrations.msc_source_discovery import MigrationSourceDiscovery


def build_learning_thor_package(path: Path) -> None:
    screenshot = b"fake-jpeg-bytes"
    timeline = (
        b"# Timeline\n"
        b"Source archive: /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n"
    )
    rows = [
        {
            "relative_path": "Source Screenshots/2026-09-15 Live/15621.jpg",
            "filename": "15621.jpg",
            "extension": ".jpg",
            "size_bytes": len(screenshot),
            "sha256": hashlib.sha256(screenshot).hexdigest(),
            "event_date_from_path": "2026-09-15",
            "era": "CURRENT_HOUSE_C_POST_BREAKUP",
            "artifact_class": "RAW_SCREENSHOT",
            "source_tier": "TIER1_RAW_SCREENSHOT",
            "ellie_side_evidence": True,
            "thor_growth_evidence": False,
            "raw_source": True,
            "notes": "Tier-1 current screenshot.",
            "duplicate_group_size": 1,
            "duplicate_paths": "",
        },
        {
            "relative_path": "Thor-Ellie Timeline 2026-09-15.md",
            "filename": "Thor-Ellie Timeline 2026-09-15.md",
            "extension": ".md",
            "size_bytes": len(timeline),
            "sha256": hashlib.sha256(timeline).hexdigest(),
            "event_date_from_path": "2026-09-15",
            "era": "CURRENT_HOUSE_C_POST_BREAKUP",
            "artifact_class": "CURRENT_TIMELINE",
            "source_tier": "TIMELINE_DERIVED_FROM_TIER1",
            "ellie_side_evidence": True,
            "thor_growth_evidence": False,
            "raw_source": False,
            "notes": "Canonical current timeline.",
            "duplicate_group_size": 1,
            "duplicate_paths": "",
        },
    ]
    root = "MSC_Learning_Thor_Ingest/"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            root + "00_MSC_INGEST_README.md",
            "# MSC Learning Thor Full Ingest Package",
        )
        archive.writestr(
            root + "04_PACKAGE_SUMMARY.json",
            json.dumps(
                {
                    "package_version": "MSC-LT-INGEST-1.0",
                    "raw_project_file_count": len(rows),
                    "raw_screenshot_count": 1,
                    "historical_raw_screenshot_pixels_present": False,
                }
            ),
        )
        archive.writestr(
            root + "01_FILE_MANIFEST.jsonl",
            "\n".join(json.dumps(row) for row in rows) + "\n",
        )
        archive.writestr(
            root + "raw_project/Source Screenshots/2026-09-15 Live/15621.jpg",
            screenshot,
        )
        archive.writestr(
            root + "raw_project/Thor-Ellie Timeline 2026-09-15.md",
            timeline,
        )


class _IngestUploadHandler(BaseHTTPRequestHandler):
    received = b""
    received_path = ""

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        type(self).received_path = self.path
        length = int(self.headers.get("Content-Length", "0"))
        type(self).received = self.rfile.read(length)
        body = json.dumps(
            {
                "ok": True,
                "job": {
                    "id": "job-learning-thor-test",
                    "source_name": "MSC_Learning_Thor_Full_Ingest.zip",
                    "source_project": "Learning Thor",
                    "status": "STAGED",
                },
            }
        ).encode("utf-8")
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class LearningThorMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "MSC_Learning_Thor_Full_Ingest.zip"
        build_learning_thor_package(self.source)
        self.discovery = MigrationSourceDiscovery(
            [self.root],
            hash_limit_bytes=16 * 1024 * 1024,
            parse_limit_bytes=16 * 1024 * 1024,
        )
        self.store = MigrationStore(self.root / "migration-plans.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def _source_id(self) -> str:
        state = self.discovery.discover(max_files=50)
        item = next(
            candidate
            for candidate in state["candidates"]
            if candidate["relative_path"] == self.source.name
        )
        self.assertEqual(item["plan_capability"], "learning_thor_package")
        self.assertTrue(item["inspection"]["learning_thor_package"])
        return item["source_id"]

    def _preview(self):
        return LearningThorSourceTranslator(self.discovery).translate(
            self._source_id()
        )

    def _approved_plan(self):
        preview = self._preview()
        plan = self.store.create_learning_thor_plan(
            preview["bundle"],
            "owner-admin",
        )
        return self.store.approve(
            plan["plan_id"],
            "owner-admin",
            plan["bundle_sha256"],
        )

    def test_discovery_and_preview_build_hash_locked_artifact_inventory(self):
        preview = self._preview()
        self.assertEqual(preview["bundle"]["schema"], BUNDLE_SCHEMA)
        self.assertEqual(preview["summary"]["artifacts"], 2)
        self.assertEqual(
            preview["summary"]["by_artifact_class"]["RAW_SCREENSHOT"],
            1,
        )
        self.assertEqual(
            preview["bundle"]["package"]["raw_project_file_count"],
            2,
        )
        self.assertEqual(preview["summary"]["dated_artifacts"], 2)
        self.assertEqual(preview["summary"]["event_date_min"], "2026-09-15")
        self.assertEqual(preview["summary"]["event_date_max"], "2026-09-15")
        self.assertEqual(
            preview["bundle"]["artifacts"][0]["event_date_from_path"],
            "2026-09-15",
        )
        self.assertEqual(
            preview["bundle"]["artifacts"][0]["sha256"].__len__(),
            64,
        )
        phases = {
            phase["phase"]
            for phase in preview["bundle"]["phases"]
        }
        self.assertIn("trusted_ingest", phases)
        self.assertIn("native_projection", phases)
        self.assertIn("identity_resolution", phases)
        self.assertIn("system_candidate_review", phases)
        self.assertIn("project_runtime_bindings", phases)
        self.assertIn("learning_review", phases)
        self.assertIn("native_runtime_bootstrap", phases)
        self.assertIn("acceptance_reconcile", phases)

    def test_project_blueprint_maps_legacy_runtime_to_msc_native_services(self):
        artifacts = [
            {
                "relative_path": "Growth Engine Runtime/Config/GE_Execution_Plan.json",
                "artifact_class": "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
                "related_person_refs": ["Thor"],
            },
            {
                "relative_path": "Source Screenshots/2026-09-15/1.jpg",
                "artifact_class": "RAW_SCREENSHOT",
                "related_person_refs": ["Thor", "Els"],
            },
            {
                "relative_path": "Live Wall Tracker.md",
                "artifact_class": "CURRENT_WALL_OR_RECALCULATION",
                "related_person_refs": ["Thor", "Els"],
            },
            {
                "relative_path": "Telegram Decoder.md",
                "artifact_class": "DECODER",
                "related_person_refs": ["Thor", "Els"],
            },
            {
                "relative_path": "Boundary List.md",
                "artifact_class": "PROTOCOL_OR_ARCHITECTURE",
                "related_person_refs": ["Thor", "Els"],
            },
            {
                "relative_path": "Thor-Ellie Timeline.md",
                "artifact_class": "CURRENT_TIMELINE",
                "related_person_refs": ["Thor", "Els"],
            },
            {
                "relative_path": "Growth Engine Runtime/Calibration/GE_Calibration_State.json",
                "artifact_class": "CALIBRATION",
                "related_person_refs": ["Thor", "Els"],
            },
            {
                "relative_path": "Growth Engine Runtime/EOD/GE_EOD_Close.json",
                "artifact_class": "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
                "related_person_refs": ["Thor", "Els"],
            },
        ]
        project = build_learning_thor_project(artifacts)
        self.assertEqual(
            project["migration_strategy"],
            "bind_existing_msc_native_engines_do_not_clone_legacy_runtime",
        )
        self.assertTrue(project["summary"]["project_bootstrap_ready"])
        self.assertEqual(project["gaps"], [])
        by_id = {
            item["component_id"]: item
            for item in project["components"]
        }
        self.assertIn(
            "services/relational/msc_relational_runtime.py",
            by_id["runtime_control_plane"]["implementation"],
        )
        self.assertIn(
            "services/relational/msc_interaction_decoder.py",
            by_id["action_sensor_decoder"]["implementation"],
        )
        self.assertTrue(
            project["identity_policy"][
                "source_person_labels_are_not_canonical_identity_ids"
            ]
        )
        self.assertTrue(
            project["identity_policy"]["counterpart_aliases_are_not_assumed"]
        )

    def test_project_bootstrap_requires_explicit_canonical_people(self):
        plan = self._approved_plan()
        running = self.store.mark_learning_thor_started(
            plan["plan_id"],
            "owner-admin",
            {
                "job": {
                    "id": "job-bootstrap",
                    "source_name": self.source.name,
                    "source_project": "Learning Thor",
                    "status": "STAGED",
                }
            },
        )
        identity = HumanIdentityStore(self.root / "identity.sqlite3")
        thor = identity.create_person(
            "Thor",
            "self",
            person_id="person-thor",
        )["person"]
        ellie = identity.create_person(
            "Ellie",
            "household_member",
            person_id="person-ellie",
        )["person"]
        relational = RelationalCalibrationStore(
            self.root / "relational.sqlite3"
        )

        preview = preview_learning_thor_bootstrap(running, identity)
        labels = {
            item["source_label"]: item["status"]
            for group in preview["source_label_resolutions"].values()
            for item in group
        }
        self.assertEqual(labels["Thor"], "candidate")
        self.assertEqual(labels["Ellie"], "candidate")
        self.assertEqual(labels["Els"], "unresolved")
        self.assertEqual(labels["Elli"], "unresolved")
        for item in [item for group in preview["source_label_resolutions"].values() for item in group]:
            self.assertIsNone(item["person_id"])
            self.assertFalse(item["confirmed_binding"])
        self.assertFalse(
            preview["policy"]["counterpart_aliases_auto_merged"]
        )

        with self.assertRaises(ValueError):
            bootstrap_learning_thor_project(
                running,
                identity,
                relational,
                actor_person_id=thor["person_id"],
                counterpart_person_id=thor["person_id"],
                owner_actor="owner-admin",
            )

        bootstrap = bootstrap_learning_thor_project(
            running,
            identity,
            relational,
            actor_person_id=thor["person_id"],
            counterpart_person_id=ellie["person_id"],
            owner_actor="owner-admin",
        )
        self.assertFalse(bootstrap["policy"]["historical_state_imported"])
        self.assertFalse(bootstrap["policy"]["wall_values_imported"])
        self.assertFalse(bootstrap["policy"]["runtime_executed"])
        bound = self.store.record_learning_thor_project_binding(
            running["plan_id"],
            "owner-admin",
            bootstrap,
        )
        relation_target = next(
            item
            for item in bound["targets"]
            if item["target_kind"] == "relational_project"
        )
        self.assertEqual(
            relation_target["target_ref"],
            bootstrap["relation"]["relation_id"],
        )
        self.assertEqual(
            len(
                [
                    item
                    for item in bound["targets"]
                    if item["target_kind"] == "project_component_binding"
                ]
            ),
            len(bootstrap["components"]),
        )
        self.assertTrue(
            any(
                item["event_type"] == "LEARNING_THOR_PROJECT_BOUND"
                for item in bound["audit"]
            )
        )

    def test_approved_plan_streams_original_zip_to_native_ingest(self):
        plan = self._approved_plan()
        server = ThreadingHTTPServer(("127.0.0.1", 0), _IngestUploadHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            host, port = server.server_address
            execution = execute_learning_thor_migration(
                plan,
                self.discovery,
                f"http://{host}:{port}",
                timeout=10,
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

        self.assertEqual(_IngestUploadHandler.received, self.source.read_bytes())
        self.assertIn("/api/ingest/upload?", _IngestUploadHandler.received_path)
        self.assertIn("source_project=Learning+Thor", _IngestUploadHandler.received_path)
        self.assertEqual(execution["job"]["id"], "job-learning-thor-test")
        self.assertTrue(execution["execution"]["source_read_only"])
        self.assertTrue(execution["execution"]["ingest_owns_runtime_state"])

        running = self.store.mark_learning_thor_started(
            plan["plan_id"],
            "owner-admin",
            execution,
        )
        self.assertEqual(running["status"], "running")
        target = next(
            item
            for item in running["targets"]
            if item["target_kind"] == "ingest_job"
        )
        self.assertEqual(target["target_ref"], "job-learning-thor-test")
        state = self.store.state()
        self.assertEqual(state["summary"]["running"], 1)
        self.assertIn("learning_thor", state["supported"]["migration_types"])

    def test_reconciliation_only_marks_plan_applied_when_complete(self):
        plan = self._approved_plan()
        execution = {
            "job": {
                "id": "job-learning-thor-reconcile",
                "source_name": self.source.name,
                "source_project": "Learning Thor",
                "status": "STAGED",
            },
            "deduplicated": False,
        }
        running = self.store.mark_learning_thor_started(
            plan["plan_id"],
            "owner-admin",
            execution,
        )
        report = {
            "job_id": "job-learning-thor-reconcile",
            "status": "OWNER_REVIEW",
            "blockers": [],
            "attention": ["learning_review"],
            "summary": {"learning_pending": 3},
        }
        still_running = self.store.record_learning_thor_reconciliation(
            running["plan_id"],
            "owner-admin",
            report,
            complete=False,
        )
        self.assertEqual(still_running["status"], "running")

        report["status"] = "COMPLETE"
        report["attention"] = []
        report["summary"] = {"learning_pending": 0}
        applied = self.store.record_learning_thor_reconciliation(
            running["plan_id"],
            "owner-admin",
            report,
            complete=True,
        )
        self.assertEqual(applied["status"], "applied")
        self.assertTrue(
            any(
                item["event_type"] == "LEARNING_THOR_RECONCILED_COMPLETE"
                for item in applied["audit"]
            )
        )

    def test_preview_rejects_oversized_control_manifest(self):
        bounded = MigrationSourceDiscovery(
            [self.root],
            hash_limit_bytes=16 * 1024 * 1024,
            parse_limit_bytes=512,
        )
        state = bounded.discover(max_files=50)
        item = next(
            candidate
            for candidate in state["candidates"]
            if candidate["relative_path"] == self.source.name
        )
        self.assertEqual(item["plan_capability"], "learning_thor_package")
        with self.assertRaisesRegex(
            ValueError,
            "control file exceeds migration parse limit",
        ):
            LearningThorSourceTranslator(bounded).translate(item["source_id"])

    def test_source_change_after_approval_fails_closed(self):
        plan = self._approved_plan()
        with zipfile.ZipFile(self.source, "a") as archive:
            archive.writestr("post-approval-change.txt", "changed")

        with self.assertRaises(LearningThorMigrationExecutionError):
            execute_learning_thor_migration(
                plan,
                self.discovery,
                "http://127.0.0.1:1",
                timeout=1,
            )

    def test_learning_thor_plan_cannot_use_identity_rollback(self):
        plan = self._approved_plan()
        failed = self.store.mark_learning_thor_failed(
            plan["plan_id"],
            "owner-admin",
            "synthetic failure",
        )
        self.assertEqual(failed["status"], "failed")
        with self.assertRaises(ValueError):
            self.store.rollback_identity_plan(
                plan["plan_id"],
                identity_store=None,
                actor="owner-admin",
            )


if __name__ == "__main__":
    unittest.main()
