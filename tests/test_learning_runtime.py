import http.client
import json
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime
from services.learning.msc_learning_store import LearningFabricStore
from services.ingest.msc_ingest_projection_store import IngestProjectionStore
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_memory_fabric import MemoryFabricStore
from services.fabric.msc_world_model import WorldModelStore
from services.identity.msc_identity_store import HumanIdentityStore
from services.system.msc_system_registry import SystemRegistry
from services.financial.msc_financial_store import FinancialStore
from services.medical.msc_medical_store import MedicalStore
from services.calendar.msc_calendar_store import CalendarStore
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class LearningRuntimeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_store = server_runtime.LEARNING_STORE
        cls.original_projection_store = server_runtime.INGEST_PROJECTION_STORE
        cls.original_memory_store = server_runtime.cognitive.integrated.MEMORY_STORE
        cls.original_world_store = server_runtime.cognitive.integrated.WORLD_STORE
        cls.original_fabric_store = server_runtime.cognitive.integrated.FABRIC_STORE
        cls.original_identity_store = server_runtime.IDENTITY_STORE
        cls.original_system_registry = server_runtime.SYSTEM_REGISTRY
        cls.original_financial_store = server_runtime.FINANCIAL_STORE
        cls.original_medical_store = server_runtime.MEDICAL_STORE
        cls.original_calendar_store = server_runtime.CALENDAR_STORE
        cls.original_relational_store = server_runtime.RELATIONAL_STORE
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    def setUp(self):
        server_runtime.LEARNING_STORE = LearningFabricStore(
            Path(self.temp.name) / f"{self._testMethodName}.sqlite3"
        )
        server_runtime.INGEST_PROJECTION_STORE = IngestProjectionStore(
            Path(self.temp.name) / f"{self._testMethodName}-projections.sqlite3"
        )
        fabric = ExpandedCognitiveFabricStore(
            Path(self.temp.name) / f"{self._testMethodName}-fabric.sqlite3"
        )
        server_runtime.cognitive.integrated.FABRIC_STORE = fabric
        server_runtime.cognitive.integrated.MEMORY_STORE = MemoryFabricStore(
            Path(self.temp.name) / f"{self._testMethodName}-memory.sqlite3",
            fabric,
        )
        server_runtime.cognitive.integrated.WORLD_STORE = WorldModelStore(
            Path(self.temp.name) / f"{self._testMethodName}-world.sqlite3",
            fabric,
            server_runtime.cognitive.integrated.MEMORY_STORE,
        )
        server_runtime.IDENTITY_STORE = HumanIdentityStore(
            Path(self.temp.name) / f"{self._testMethodName}-identity.sqlite3"
        )
        server_runtime.SYSTEM_REGISTRY = SystemRegistry(
            Path(self.temp.name) / f"{self._testMethodName}-systems.sqlite3"
        )
        server_runtime.FINANCIAL_STORE = FinancialStore(
            Path(self.temp.name) / f"{self._testMethodName}-financial.sqlite3"
        )
        server_runtime.MEDICAL_STORE = MedicalStore(
            Path(self.temp.name) / f"{self._testMethodName}-medical.sqlite3"
        )
        server_runtime.CALENDAR_STORE = CalendarStore(
            Path(self.temp.name) / f"{self._testMethodName}-calendar.sqlite3"
        )
        server_runtime.RELATIONAL_STORE = RelationalCalibrationStore(
            Path(self.temp.name) / f"{self._testMethodName}-relational.sqlite3"
        )
        server_runtime._NATIVE_DOMAIN_CANDIDATE_STORES = {
            "financial": server_runtime.FINANCIAL_STORE,
            "medical": server_runtime.MEDICAL_STORE,
            "calendar": server_runtime.CALENDAR_STORE,
            "relational": server_runtime.RELATIONAL_STORE,
        }

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        server_runtime.LEARNING_STORE = cls.original_store
        server_runtime.INGEST_PROJECTION_STORE = cls.original_projection_store
        server_runtime.cognitive.integrated.MEMORY_STORE = cls.original_memory_store
        server_runtime.cognitive.integrated.WORLD_STORE = cls.original_world_store
        server_runtime.cognitive.integrated.FABRIC_STORE = cls.original_fabric_store
        server_runtime.IDENTITY_STORE = cls.original_identity_store
        server_runtime.SYSTEM_REGISTRY = cls.original_system_registry
        server_runtime.FINANCIAL_STORE = cls.original_financial_store
        server_runtime.MEDICAL_STORE = cls.original_medical_store
        server_runtime.CALENDAR_STORE = cls.original_calendar_store
        server_runtime.RELATIONAL_STORE = cls.original_relational_store
        server_runtime._NATIVE_DOMAIN_CANDIDATE_STORES = {
            "financial": server_runtime.FINANCIAL_STORE,
            "medical": server_runtime.MEDICAL_STORE,
            "calendar": server_runtime.CALENDAR_STORE,
            "relational": server_runtime.RELATIONAL_STORE,
        }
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

    def test_automatic_ingest_capture_acknowledges_only_complete_projection(self):
        job = {
            "id": "job-callback",
            "source_name": "callback.json",
            "artifacts": [],
        }
        with patch.object(
            server_runtime,
            "_json_get",
            return_value=(200, {"job": job}),
        ), patch.object(
            server_runtime,
            "_learning_register_job_isolated",
            return_value={
                "registered": 2,
                "errors": [],
                "workflow_sync_errors": [],
            },
        ), patch.object(
            server_runtime,
            "_notify_ingest_job",
        ):
            result = server_runtime.capture_ingest_jobs(
                ["job-callback"]
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["jobs_captured"], 1)
        self.assertEqual(
            result["artifact_projection_successes"],
            2,
        )

        with patch.object(
            server_runtime,
            "_json_get",
            return_value=(200, {"job": job}),
        ), patch.object(
            server_runtime,
            "_learning_register_job_isolated",
            return_value={
                "registered": 2,
                "errors": [],
                "workflow_sync_errors": [{
                    "artifact_id": "artifact-callback",
                    "error": "workflow sync unavailable",
                }],
            },
        ), patch.object(
            server_runtime,
            "_notify_ingest_job",
        ):
            incomplete = server_runtime.capture_ingest_jobs(
                ["job-callback"]
            )
        self.assertFalse(incomplete["ok"])
        self.assertEqual(incomplete["jobs_captured"], 0)
        self.assertEqual(len(incomplete["errors"]), 1)

    def test_unchanged_reanalysis_mutation_does_not_reproject(self):
        payload = {
            "artifact": {
                "id": "artifact-unchanged",
                "job_id": "job-unchanged",
                "metadata_changed": False,
            },
            "workflow": {
                "work_state": "completed",
                "stage": "verified",
            },
        }
        with patch.object(
            server_runtime,
            "_json_get",
            side_effect=AssertionError(
                "unchanged reanalysis must not fetch or reproject"
            ),
        ):
            self.assertEqual(
                server_runtime._capture_ingest_artifact_mutation(payload),
                0,
            )

    def test_dead_letter_ingest_mutations_and_job_capture_do_not_reproject(self):
        payload = {
            "workflow": {
                "work_state": "dead_letter",
                "stage": "recycle_limit_reached",
            },
            "artifact": {
                "id": "artifact-dead-letter",
                "job_id": "job-dead-letter",
            },
        }
        with patch.object(
            server_runtime,
            "_json_get",
            side_effect=AssertionError("dead-letter mutation must not fetch/reproject"),
        ):
            self.assertEqual(
                server_runtime._capture_ingest_artifact_mutation(payload),
                0,
            )

        job = {
            "id": "job-mixed-workflow",
            "source_name": "mixed.json",
            "artifacts": [
                {
                    "id": "artifact-stopped",
                    "relative_path": "stopped.json",
                    "workflow": {
                        "work_state": "dead_letter",
                        "stage": "recycle_limit_reached",
                    },
                },
                {
                    "id": "artifact-active",
                    "relative_path": "active.json",
                    "status": "STAGED",
                    "disposition": "AUTO_STAGE",
                },
            ],
        }
        with patch.object(
            server_runtime,
            "_learning_register_job",
            return_value=1,
        ) as register, patch.object(
            server_runtime,
            "_sync_ingest_workflow_projection",
            return_value={"ok": True},
        ), patch.object(
            server_runtime.INGEST_PROJECTION_STORE,
            "artifact_state",
            return_value={
                "core_projection_complete": True,
                "retired": False,
                "core_projection_status": {},
            },
        ):
            outcome = server_runtime._learning_register_job_isolated(job)
        self.assertEqual(outcome["registered"], 1)
        self.assertEqual(register.call_count, 1)
        projected = register.call_args.args[0]["artifacts"][0]
        self.assertEqual(projected["id"], "artifact-active")

    def test_auto_stage_native_completion_closes_ingest_workflow(self):
        artifact = {
            "id": "artifact-auto-stage",
            "status": "STAGED",
            "disposition": "AUTO_STAGE",
        }
        ledger = {
            "evidence": {"fingerprint": "evidence-fingerprint"},
            "core_projection_complete": True,
            "core_projection_status": {},
        }
        with patch.object(
            server_runtime,
            "_json_post",
            return_value=(200, {"ok": True}),
        ) as post:
            result = server_runtime._sync_ingest_workflow_projection(
                artifact,
                ledger,
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["stage"], "verified")
        self.assertEqual(result["work_state"], "completed")
        payload = post.call_args.args[1]
        self.assertEqual(payload["stage"], "verified")
        self.assertEqual(payload["work_state"], "completed")
        self.assertIsNone(payload["delta_hash"])

    def test_review_required_and_quarantined_artifacts_settle_to_owner_states(self):
        cases = [
            ("REVIEW_REQUIRED", "owner_review", "review"),
            ("QUARANTINE", "blocked", "blocked"),
        ]
        for disposition, expected_stage, expected_state in cases:
            with self.subTest(disposition=disposition):
                artifact = {
                    "id": "artifact-" + disposition.lower(),
                    "status": "STAGED",
                    "disposition": disposition,
                }
                with patch.object(
                    server_runtime,
                    "_json_post",
                    return_value=(200, {"ok": True}),
                ) as post:
                    result = server_runtime._sync_ingest_workflow_projection(
                        artifact,
                        {
                            "evidence": {"fingerprint": "evidence-fingerprint"},
                            "core_projection_complete": True,
                        },
                    )
                self.assertTrue(result["ok"])
                self.assertEqual(result["stage"], expected_stage)
                self.assertEqual(result["work_state"], expected_state)
                payload = post.call_args.args[1]
                self.assertEqual(payload["stage"], expected_stage)
                self.assertEqual(payload["work_state"], expected_state)

    def test_generic_ingest_text_drives_learning_memory_and_verified_workflow(self):
        artifact_id = "art-generic-end-to-end"
        text_value = (
            "Generic ingest knowledge should visibly move through MSC "
            "and become semantic Memory after owner approval."
        )
        job = {
            "id": "job-generic-end-to-end",
            "source_name": "generic-note.txt",
            "source_sha256": "1" * 64,
            "source_project": "Generic Import",
            "artifacts": [{
                "id": artifact_id,
                "job_id": "job-generic-end-to-end",
                "relative_path": "notes/generic-note.txt",
                "sha256": "2" * 64,
                "size_bytes": len(text_value),
                "media_type": "text/plain",
                "domain": "knowledge",
                "artifact_type": "knowledge_artifact",
                "person_ref": None,
                "confidence": 0.98,
                "status": "STAGED",
                "disposition": "AUTO_STAGE",
                "proposed_route": "knowledge/unassigned",
                "metadata": {
                    "multimodal": {
                        "modality": "text",
                        "media_type": "text/plain",
                        "extraction": {
                            "status": "text_extracted",
                            "model_required": False,
                            "planned_features": ["semantic_embeddings"],
                        },
                        "layers": {},
                    },
                    "content_analysis": {
                        "schema": "MSC-INGEST-CONTENT-ANALYSIS-1.0",
                        "status": "parsed",
                        "format": "text",
                        "parser": "text",
                        "structure": {},
                        "symbols": {},
                        "system_signals": [],
                        "document_candidate": {
                            "text": text_value,
                            "truncated": False,
                            "secret_like_lines_redacted": 0,
                        },
                    },
                },
            }],
        }

        with patch.object(
            server_runtime,
            "_json_post",
            return_value=(200, {"ok": True}),
        ) as workflow_post:
            outcome = server_runtime._learning_register_job_isolated(job)

        self.assertEqual(outcome["registered"], 1, outcome)
        self.assertEqual(outcome["errors"], [], outcome)
        self.assertEqual(outcome["workflow_sync_errors"], [], outcome)

        source = next(
            item
            for item in server_runtime.LEARNING_STORE.state(limit=20)["sources"]
            if item["source_ref"] == artifact_id
        )
        observations = server_runtime.LEARNING_STORE.list_observations(
            source_id=source["source_id"],
            limit=20,
        )
        document = next(
            item
            for item in observations
            if item["feature_type"] == "artifact.document_text"
        )
        self.assertEqual(document["review_state"], "pending")
        self.assertEqual(document["value"]["text"], text_value)

        provenance = (
            server_runtime.cognitive.integrated.MEMORY_STORE.by_source_refs(
                source_kind="ingest_artifact",
                source_refs=[artifact_id],
                kind="provenance",
                include_archived=False,
                limit=10,
            )
        )
        self.assertEqual(len(provenance), 1)
        self.assertIn(artifact_id, provenance[0]["content"])

        extracted = (
            server_runtime.cognitive.integrated.MEMORY_STORE.by_source_refs(
                source_kind="ingest_artifact_content",
                source_refs=[artifact_id],
                kind="semantic",
                include_archived=False,
                limit=10,
            )
        )
        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0]["content"], text_value)
        self.assertIn("source-content", extracted[0]["tags"])

        world = server_runtime.cognitive.integrated.WORLD_STORE.state(limit=20)
        world_artifact = next(
            item
            for item in world["entities"]
            if item["entity_id"] == "ingest-artifact:" + artifact_id
        )
        self.assertEqual(
            world_artifact["state"]["relative_path"],
            "notes/generic-note.txt",
        )
        self.assertIn(text_value, world_artifact["state"]["extracted_text"])

        projection = server_runtime.INGEST_PROJECTION_STORE.artifact_state(
            artifact_id
        )
        self.assertTrue(projection["core_projection_complete"], projection)
        callback = workflow_post.call_args.args[1]
        self.assertEqual(callback["stage"], "verified")
        self.assertEqual(callback["work_state"], "completed")

        status, reviewed = self.request(
            "POST",
            f"/api/learning/observations/{document['observation_id']}/review",
            {
                "action": "approved",
                "reviewer": "owner-admin",
                "note": "generic end-to-end meaning verified",
            },
        )
        self.assertEqual(status, 200, reviewed)
        self.assertTrue(reviewed["materialization"]["materialized"])

        semantic = (
            server_runtime.cognitive.integrated.MEMORY_STORE.by_source_refs(
                source_kind="learning_observation",
                source_refs=[document["observation_id"]],
                kind="semantic",
                include_archived=False,
                limit=10,
            )
        )
        self.assertEqual(len(semantic), 1)
        self.assertIn(text_value, semantic[0]["content"])


    def test_structured_people_candidates_become_identity_review_work(self):
        artifact_id = "art-structured-people"
        job = {
            "id": "job-structured-people",
            "source_name": "conversation.json",
            "source_project": "Historical Import",
            "artifacts": [{
                "id": artifact_id,
                "job_id": "job-structured-people",
                "relative_path": "conversations/thread.json",
                "sha256": "f" * 64,
                "media_type": "application/json",
                "domain": "knowledge",
                "artifact_type": "conversation",
                "confidence": 0.97,
                "status": "STAGED",
                "disposition": "AUTO_STAGE",
                "metadata": {
                    "content_analysis": {
                        "status": "parsed",
                        "format": "json",
                        "parser": "json",
                        "person_candidates": [
                            {
                                "raw_text": "Thor",
                                "relationship_role": "author",
                                "confidence": 0.86,
                                "source_path": "messages[0].author.name",
                            },
                            {
                                "raw_text": "Els",
                                "relationship_role": "author",
                                "confidence": 0.86,
                                "source_path": "messages[1].author.name",
                            },
                        ],
                        "document_candidate": {
                            "text": "Thor: Ship the fix.\n\nEls: Verify the result.",
                            "truncated": False,
                            "authoritative": False,
                        },
                    },
                },
            }],
        }

        self.assertEqual(server_runtime._learning_register_job(job), 1)
        mentions = [
            item
            for item in server_runtime.IDENTITY_STORE.list_mentions(limit=200)
            if item.get("source_kind") == "ingest_artifact"
            and item.get("source_ref") == artifact_id
        ]
        self.assertEqual(
            {item["raw_text"] for item in mentions},
            {"Thor", "Els"},
        )
        self.assertTrue(all(item["status"] == "unresolved" for item in mentions))
        self.assertTrue(all(
            item["provenance"]["origin"] == "structured_content_extraction"
            for item in mentions
        ))

    def test_learning_candidate_review_and_context_api(self):
        status, source = self.request("POST", "/api/learning/sources", {
            "source_kind": "ingest_artifact",
            "source_ref": "art-runtime",
            "modality": "video",
            "person_id": "person-runtime",
            "content_sha256": "b" * 64,
            "metadata": {"relative_path": "clip.mp4", "extraction_status": "metadata_only"},
        })
        self.assertEqual(status, 201)
        source_id = source["source"]["source_id"]

        status, observation = self.request("POST", "/api/learning/observations", {
            "source_id": source_id,
            "feature_type": "video.motion.continuity",
            "value": {"continuity": "candidate"},
            "confidence": 0.61,
            "derivation_type": "inferred",
            "extractor": "test-model",
        })
        self.assertEqual(status, 201)
        observation_id = observation["observation"]["observation_id"]

        status, context = self.request("GET", "/api/learning/context?person_id=person-runtime")
        self.assertEqual(status, 200)
        self.assertEqual(context["count"], 0)

        status, reviewed = self.request("POST", f"/api/learning/observations/{observation_id}/review", {
            "action": "approved",
            "reviewer": "owner-admin",
            "note": "accepted candidate",
        })
        self.assertEqual(status, 200)
        self.assertEqual(reviewed["observation"]["review_state"], "approved")
        self.assertTrue(reviewed["materialization"]["materialized"])
        self.assertEqual(
            reviewed["materialization"]["memory"]["kind"],
            "semantic",
        )
        recalled = server_runtime.cognitive.integrated.MEMORY_STORE.recall(
            query="continuity candidate",
            kinds=["semantic"],
            touch=False,
        )
        self.assertEqual(recalled["count"], 1)
        self.assertEqual(
            recalled["items"][0]["source_kind"],
            "learning_observation",
        )
        self.assertEqual(
            recalled["items"][0]["source_ref"],
            observation_id,
        )

        status, context = self.request("GET", "/api/learning/context?person_id=person-runtime")
        self.assertEqual(status, 200)
        self.assertEqual(context["count"], 1)
        self.assertEqual(context["items"][0]["source_ref"], "art-runtime")

        status, state = self.request("GET", "/api/learning/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["schema"], "MSC-LEARNING-FABRIC-1.0")
        self.assertEqual(state["summary"]["sources"], 1)
        self.assertEqual(state["summary"]["approved"], 1)

    def test_explicit_person_unassignment_does_not_fall_back_to_classifier_subject(self):
        server_runtime.IDENTITY_STORE.create_person(
            "Alice Example",
            "friend",
            person_id="person-alice",
        )
        server_runtime.IDENTITY_STORE.add_alias(
            "person-alice",
            "alice",
            source="test",
        )
        job = {
            "id": "job-explicit-unassigned",
            "source_name": "medical-import.json",
            "source_sha256": "a" * 64,
            "source_project": "Generic Import",
            "artifacts": [{
                "id": "art-explicit-unassigned",
                "job_id": "job-explicit-unassigned",
                "relative_path": "medical/import.json",
                "sha256": "b" * 64,
                "media_type": "application/json",
                "domain": "medical",
                "effective_domain": "medical",
                "artifact_type": "medical_candidate",
                "effective_artifact_type": "medical_candidate",
                "person_ref": "alice",
                "classification_person_ref": "alice",
                "effective_person_ref": None,
                "confidence": 0.91,
                "status": "STAGED",
                "disposition": "REVIEW_REQUIRED",
                "proposed_route": "medical/candidates/alice",
                "effective_route": "medical/candidates/unassigned",
                "metadata": {},
            }],
        }

        registered = server_runtime._learning_register_job(job)
        self.assertEqual(registered, 1)
        sources = server_runtime.LEARNING_STORE.state(limit=20)["sources"]
        source = next(
            item
            for item in sources
            if item["source_ref"] == "art-explicit-unassigned"
        )
        self.assertIsNone(source["person_id"])

        node_state = server_runtime.MEDICAL_STORE.state()
        candidate = next(
            item
            for item in node_state["ingest_candidates"]
            if item["artifact_id"] == "art-explicit-unassigned"
        )
        self.assertIsNone(candidate["person_id"])

    def test_native_domain_artifacts_create_review_candidates_not_domain_facts(self):
        stores = {
            "financial": server_runtime.FINANCIAL_STORE,
            "medical": server_runtime.MEDICAL_STORE,
            "calendar": server_runtime.CALENDAR_STORE,
            "relational": server_runtime.RELATIONAL_STORE,
        }
        server_runtime.IDENTITY_STORE.create_person(
            "Alice Example",
            "friend",
            person_id="person-alice",
        )
        server_runtime.IDENTITY_STORE.add_alias(
            "person-alice",
            "alice",
            source="test",
        )
        for domain, store in stores.items():
            with self.subTest(domain=domain):
                artifact_id = f"art-{domain}-candidate"
                job = {
                    "id": f"job-{domain}-candidate",
                    "source_name": f"{domain}-import.json",
                    "source_sha256": "a" * 64,
                    "source_project": "Generic Import",
                    "artifacts": [{
                        "id": artifact_id,
                        "job_id": f"job-{domain}-candidate",
                        "relative_path": f"people/alice/{domain}/import.json",
                        "sha256": "b" * 64,
                        "media_type": "application/json",
                        "domain": domain,
                        "artifact_type": f"{domain}_candidate",
                        "person_ref": "alice",
                        "confidence": 0.91,
                        "status": "STAGED",
                        "disposition": "REVIEW_REQUIRED",
                        "proposed_route": f"{domain}/candidates/alice",
                        "metadata": {
                            "content_analysis": {
                                "schema": "MSC-INGEST-CONTENT-ANALYSIS-1.0",
                                "status": "parsed",
                                "format": "json",
                                "parser": "json",
                                "structure": {
                                    "top_level_keys": ["example"],
                                    "key_paths": ["example"],
                                },
                            },
                        },
                    }],
                }
                registered = server_runtime._learning_register_job(job)
                self.assertEqual(registered, 1)

                state = server_runtime.INGEST_PROJECTION_STORE.artifact_state(
                    artifact_id
                )
                projections = {
                    item["destination"]: item
                    for item in state["projections"]
                }
                destination = domain + "_candidate"
                self.assertEqual(
                    projections[destination]["status"],
                    "candidate_ready_for_owner_review",
                )
                self.assertFalse(
                    projections[destination]["detail"][
                        "authoritative_domain_write_performed"
                    ]
                )

                node_state = store.state()
                self.assertEqual(
                    node_state["summary"]["pending_ingest_candidates"],
                    1,
                )
                candidate_key = (
                    "ingest_artifact_candidates"
                    if domain == "calendar"
                    else "ingest_candidates"
                )
                candidate = node_state[candidate_key][0]
                status, reviewed = self.request(
                    "POST",
                    f"/api/{domain}/ingest-candidates/{candidate['candidate_id']}/review",
                    {
                        "action": "approve",
                        "actor": "owner-admin",
                        "note": "native ingest candidate reviewed",
                    },
                )
                self.assertEqual(status, 200, reviewed)
                self.assertEqual(reviewed["candidate"]["status"], "approved")
                self.assertFalse(
                    reviewed["candidate"]["payload"][
                        "authoritative_domain_write_performed"
                    ]
                )
                reviewed_projection = (
                    server_runtime.INGEST_PROJECTION_STORE.artifact_state(
                        artifact_id
                    )
                )
                reviewed_destinations = {
                    item["destination"]: item["status"]
                    for item in reviewed_projection["projections"]
                }
                self.assertEqual(
                    reviewed_destinations[destination],
                    "candidate_approved",
                )
                self.assertEqual(
                    store.state()["summary"]["pending_ingest_candidates"],
                    0,
                )

        rerouted = {
            "id": "job-native-reroute",
            "source_name": "reroute.json",
            "source_sha256": "c" * 64,
            "source_project": "Generic Import",
            "artifacts": [{
                "id": "art-native-reroute",
                "job_id": "job-native-reroute",
                "relative_path": "people/alice/import.json",
                "sha256": "d" * 64,
                "media_type": "application/json",
                "domain": "financial",
                "artifact_type": "financial_candidate",
                "person_ref": "alice",
                "confidence": 0.9,
                "status": "STAGED",
                "disposition": "REVIEW_REQUIRED",
                "proposed_route": "financial/candidates/alice",
                "metadata": {},
            }],
        }
        server_runtime._learning_register_job(rerouted)
        rerouted["artifacts"][0]["domain"] = "medical"
        rerouted["artifacts"][0]["artifact_type"] = "medical_candidate"
        rerouted["artifacts"][0]["proposed_route"] = "medical/candidates/alice"
        server_runtime._learning_register_job(rerouted)

        financial_pending = {
            item["artifact_id"]
            for item in server_runtime.FINANCIAL_STORE.state()["ingest_candidates"]
        }
        medical_pending = {
            item["artifact_id"]
            for item in server_runtime.MEDICAL_STORE.state()["ingest_candidates"]
        }
        self.assertNotIn("art-native-reroute", financial_pending)
        self.assertIn("art-native-reroute", medical_pending)

        reroute_state = server_runtime.INGEST_PROJECTION_STORE.artifact_state(
            "art-native-reroute"
        )
        reroute_projections = {
            item["destination"]: item["status"]
            for item in reroute_state["projections"]
        }
        self.assertEqual(
            reroute_projections["financial_candidate"],
            "outdated",
        )
        self.assertEqual(
            reroute_projections["medical_candidate"],
            "candidate_ready_for_owner_review",
        )

        rerouted["artifacts"][0]["domain"] = "financial"
        rerouted["artifacts"][0]["artifact_type"] = "financial_candidate"
        rerouted["artifacts"][0]["proposed_route"] = "financial/candidates/alice"
        server_runtime._learning_register_job(rerouted)

        financial_pending = {
            item["artifact_id"]
            for item in server_runtime.FINANCIAL_STORE.state()["ingest_candidates"]
        }
        medical_pending = {
            item["artifact_id"]
            for item in server_runtime.MEDICAL_STORE.state()["ingest_candidates"]
        }
        self.assertIn("art-native-reroute", financial_pending)
        self.assertNotIn("art-native-reroute", medical_pending)

        reroute_back_state = (
            server_runtime.INGEST_PROJECTION_STORE.artifact_state(
                "art-native-reroute"
            )
        )
        reroute_back_projections = {
            item["destination"]: item["status"]
            for item in reroute_back_state["projections"]
        }
        self.assertEqual(
            reroute_back_projections["financial_candidate"],
            "candidate_ready_for_owner_review",
        )
        self.assertEqual(
            reroute_back_projections["medical_candidate"],
            "outdated",
        )
        financial_projection = next(
            item for item in reroute_back_state["projections"]
            if item["destination"] == "financial_candidate"
        )
        self.assertEqual(
            financial_projection["fingerprint"],
            reroute_back_state["evidence"]["fingerprint"],
        )

        owner_reviewed = {
            "id": "job-owner-reviewed-reroute",
            "source_name": "owner-reviewed.json",
            "source_sha256": "e" * 64,
            "source_project": "Generic Import",
            "artifacts": [{
                "id": "art-owner-reviewed-reroute",
                "job_id": "job-owner-reviewed-reroute",
                "relative_path": "people/alice/owner-reviewed.json",
                "sha256": "f" * 64,
                "media_type": "application/json",
                "domain": "financial",
                "artifact_type": "financial_candidate",
                "person_ref": "alice",
                "confidence": 0.95,
                "status": "STAGED",
                "disposition": "REVIEW_REQUIRED",
                "proposed_route": "financial/candidates/alice",
                "metadata": {},
            }],
        }
        server_runtime._learning_register_job(owner_reviewed)
        candidate = next(
            item
            for item in server_runtime.FINANCIAL_STORE.state()["ingest_candidates"]
            if item["artifact_id"] == "art-owner-reviewed-reroute"
        )
        status, reviewed = self.request(
            "POST",
            f"/api/financial/ingest-candidates/{candidate['candidate_id']}/review",
            {
                "action": "approve",
                "actor": "owner-admin",
                "note": "preserve this owner decision",
            },
        )
        self.assertEqual(status, 200, reviewed)
        self.assertEqual(reviewed["candidate"]["status"], "approved")
        self.assertEqual(reviewed["candidate"]["reviewed_by"], "owner-admin")

        owner_reviewed["artifacts"][0]["domain"] = "medical"
        owner_reviewed["artifacts"][0]["artifact_type"] = "medical_candidate"
        owner_reviewed["artifacts"][0]["proposed_route"] = "medical/candidates/alice"
        server_runtime._learning_register_job(owner_reviewed)

        with server_runtime.FINANCIAL_STORE.connect() as con:
            retired = con.execute(
                """
                SELECT status,reviewed_by,review_note,source_state
                FROM ingest_artifact_candidates
                WHERE artifact_id=?
                """,
                ("art-owner-reviewed-reroute",),
            ).fetchone()
        self.assertEqual(retired["status"], "approved")
        self.assertEqual(retired["reviewed_by"], "owner-admin")
        self.assertEqual(retired["review_note"], "preserve this owner decision")
        self.assertEqual(retired["source_state"], "rerouted")

        owner_reviewed["artifacts"][0]["domain"] = "financial"
        owner_reviewed["artifacts"][0]["artifact_type"] = "financial_candidate"
        owner_reviewed["artifacts"][0]["proposed_route"] = "financial/candidates/alice"
        server_runtime._learning_register_job(owner_reviewed)

        with server_runtime.FINANCIAL_STORE.connect() as con:
            reactivated = con.execute(
                """
                SELECT status,reviewed_by,review_note,source_state
                FROM ingest_artifact_candidates
                WHERE artifact_id=?
                """,
                ("art-owner-reviewed-reroute",),
            ).fetchone()
        self.assertEqual(reactivated["status"], "approved")
        self.assertEqual(reactivated["reviewed_by"], "owner-admin")
        self.assertEqual(
            reactivated["review_note"],
            "preserve this owner decision",
        )
        self.assertEqual(reactivated["source_state"], "active")
        owner_state = server_runtime.INGEST_PROJECTION_STORE.artifact_state(
            "art-owner-reviewed-reroute"
        )
        owner_projections = {
            item["destination"]: item
            for item in owner_state["projections"]
        }
        self.assertEqual(
            owner_projections["financial_candidate"]["status"],
            "candidate_approved",
        )
        self.assertEqual(
            owner_projections["financial_candidate"]["fingerprint"],
            owner_state["evidence"]["fingerprint"],
        )
        self.assertEqual(
            owner_projections["medical_candidate"]["status"],
            "outdated",
        )

        self.assertEqual(
            server_runtime.FINANCIAL_STORE.state()["summary"]["transactions"],
            0,
        )
        self.assertEqual(
            server_runtime.MEDICAL_STORE.state()["summary"]["events"],
            0,
        )
        self.assertEqual(
            server_runtime.CALENDAR_STORE.state()["summary"]["events"],
            0,
        )
        self.assertEqual(
            server_runtime.RELATIONAL_STORE.state()["summary"]["events"],
            0,
        )

    def test_medical_event_post_uses_request_provider(self):
        server_runtime.IDENTITY_STORE.create_person(
            "Medical Person",
            "self",
            person_id="person-medical",
        )
        status, payload = self.request(
            "POST",
            "/api/medical/events",
            {
                "person_id": "person-medical",
                "event_type": "visit",
                "title": "Routine visit",
                "data": {"summary": "test"},
                "source_kind": "provider_record",
                "source_ref": "provider:test:1",
                "provider": "Example Clinic",
                "confidence": 1.0,
                "created_by": "owner-admin",
            },
        )
        self.assertEqual(status, 201, payload)
        self.assertEqual(payload["event"]["provider"], "Example Clinic")
        self.assertEqual(payload["event"]["person_id"], "person-medical")

    def test_ingest_projection_endpoint_reports_native_destinations(self):
        job = {
            "id": "ing-native-runtime",
            "source_name": "engine-config.json",
            "source_sha256": "e" * 64,
            "source_project": "Learning Thor",
            "artifacts": [{
                "id": "art-native-runtime",
                "job_id": "ing-native-runtime",
                "relative_path": "engines/dialogue-engine/config.json",
                "sha256": "f" * 64,
                "media_type": "application/json",
                "domain": "knowledge",
                "artifact_type": "engine_configuration",
                "person_ref": None,
                "people": [{
                    "person_ref": "person-thor",
                    "relationship_role": "author",
                    "confidence": 1.0,
                    "source": "owner_review",
                }],
                "confidence": 0.99,
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "proposed_route": "knowledge/learning-thor/engine-config",
                "metadata": {
                    "multimodal": {
                        "modality": "text",
                        "media_type": "application/json",
                        "extraction": {
                            "status": "text_sample_profiled",
                            "model_required": False,
                            "planned_features": ["semantic_embeddings"],
                        },
                    },
                    "content_analysis": {
                        "schema": "MSC-INGEST-CONTENT-ANALYSIS-1.0",
                        "status": "parsed",
                        "format": "json",
                        "parser": "json",
                        "structure": {
                            "top_level_keys": ["engine", "runtime"],
                            "key_paths": ["engine", "engine.name", "runtime"],
                            "safe_scalar_values": {
                                "engine.name": "Dialogue Engine"
                            },
                        },
                        "symbols": {},
                        "system_signals": ["engine", "runtime"],
                        "system_definition_candidate": True,
                    },
                },
            }],
        }
        server_runtime.IDENTITY_STORE.create_person(
            "Thor Example",
            "self",
            person_id="person-thor",
        )
        registered = server_runtime._learning_register_job(job)
        self.assertEqual(registered, 1)

        status, ledger = self.request(
            "GET",
            "/api/native-ingest/projections?artifact_id=art-native-runtime",
        )
        self.assertEqual(status, 200)
        destinations = {
            item["destination"]: item["status"]
            for item in ledger["projections"]
        }
        self.assertEqual(destinations["evidence"], "stored")
        self.assertEqual(destinations["learning"], "source_registered")
        self.assertEqual(destinations["project_context"], "linked")
        self.assertEqual(destinations["identity_context"], "needs_identity_review")
        self.assertEqual(destinations["memory_provenance"], "stored")
        self.assertEqual(
            destinations["system_registry"],
            "candidate_ready_for_owner_review",
        )
        self.assertTrue(ledger["core_projection_complete"])

        learning = server_runtime.LEARNING_STORE.state()
        self.assertEqual(learning["summary"]["pending"], 2)
        self.assertEqual(learning["summary"]["training_candidates"], 2)
        self.assertEqual(learning["summary"]["training_waiting"], 2)
        feature_types = {
            item["feature_type"]
            for item in learning["observations"]
        }
        self.assertEqual(
            feature_types,
            {"artifact.content_structure", "system.definition_candidate"},
        )

        target = next(
            item for item in learning["observations"]
            if item["feature_type"] == "system.definition_candidate"
        )
        status, reviewed = self.request(
            "POST",
            f"/api/learning/observations/{target['observation_id']}/review",
            {
                "action": "approved",
                "reviewer": "owner-admin",
                "note": "system candidate verified",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(reviewed["observation"]["review_state"], "approved")
        self.assertIsNotNone(reviewed["system_registry"])
        self.assertEqual(reviewed["system_registry"]["status"], "confirmed")

        status, systems = self.request("GET", "/api/systems/state?limit=20")
        self.assertEqual(status, 200)
        self.assertEqual(systems["summary"]["confirmed"], 1)
        self.assertEqual(systems["systems"][0]["source_artifact_id"], "art-native-runtime")
        self.assertFalse(systems["systems"][0]["definition"]["raw_source_embedded"])
        self.assertFalse(systems["systems"][0]["definition"]["secrets_embedded"])

        status, training = self.request(
            "POST",
            f"/api/learning/observations/{target['observation_id']}/training-review",
            {
                "action": "approved",
                "reviewer": "owner-admin",
                "note": "curate as future training example",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(training["training_candidate"]["status"], "approved")
        self.assertFalse(training["training_execution_performed"])

        recalled = server_runtime.cognitive.integrated.MEMORY_STORE.recall(
            query="engine config Learning Thor",
            kinds=["provenance"],
            touch=False,
        )
        self.assertGreaterEqual(recalled["count"], 1)
        self.assertEqual(
            recalled["items"][0]["source_ref"],
            "art-native-runtime",
        )

    def test_system_runtime_running_requires_verified_ingest_adapter(self):
        candidate = server_runtime.SYSTEM_REGISTRY.register_candidate(
            source_project="Learning Thor",
            source_artifact_id="art-runtime-verify",
            source_sha256="9" * 64,
            relative_path="engines/runtime/config.json",
            learning_observation_id="learn-runtime-verify",
            content_analysis={
                "status": "parsed",
                "format": "json",
                "parser": "json",
                "system_signals": ["engine", "decoder"],
                "structure": {
                    "safe_scalar_values": {
                        "engine.name": "Verified Decoder",
                        "engine.endpoint": "http://decoder.internal/ingest",
                    },
                },
                "symbols": {},
            },
        )
        server_runtime.SYSTEM_REGISTRY.apply_learning_review(
            "learn-runtime-verify",
            "approved",
            actor="owner-admin",
        )
        server_runtime.SYSTEM_REGISTRY.set_activation(
            candidate["system_id"],
            active=True,
            targets=["ingest"],
            actor="owner-admin",
        )
        adapter_id = server_runtime._system_adapter_id(candidate["system_id"])

        with patch.object(
            server_runtime,
            "_json_get",
            return_value=(200, {"ok": True, "adapters": []}),
        ):
            missing = server_runtime._system_registry_runtime_state(limit=20)
        self.assertEqual(
            missing["systems"][0]["runtime_status"],
            "ingest_registration_failed",
        )

        with patch.object(
            server_runtime,
            "_json_get",
            return_value=(
                200,
                {
                    "ok": True,
                    "adapters": [{
                        "adapter_id": adapter_id,
                        "enabled": True,
                        "configured": True,
                        "endpoint": "http://decoder.internal/ingest",
                        "route_prefixes": [f"system/{adapter_id}"],
                    }],
                },
            ),
        ):
            running = server_runtime._system_registry_runtime_state(limit=20)
        self.assertEqual(running["systems"][0]["runtime_status"], "running")
        self.assertEqual(running["summary"]["running"], 1)

    def test_ingest_raw_names_resolve_to_canonical_identity_ids_without_silent_creation(self):
        server_runtime.IDENTITY_STORE.create_person(
            "Thor Example",
            "self",
            person_id="person-thor",
        )
        server_runtime.IDENTITY_STORE.add_alias(
            "person-thor",
            "Thor",
            source="owner_declared",
        )
        server_runtime.IDENTITY_STORE.create_person(
            "Elizabeth Example",
            "household_member",
            person_id="person-els",
        )
        server_runtime.IDENTITY_STORE.add_alias(
            "person-els",
            "Els",
            source="owner_declared",
        )

        job = {
            "id": "ing-identity-mentions",
            "source_name": "historical-conversation.png",
            "source_sha256": "3" * 64,
            "source_project": "Learning Thor",
            "artifacts": [{
                "id": "art-identity-mentions",
                "job_id": "ing-identity-mentions",
                "relative_path": "Source Screenshots/historical-conversation.png",
                "sha256": "4" * 64,
                "media_type": "image/png",
                "domain": "knowledge",
                "artifact_type": "raw_evidence",
                "person_ref": None,
                "confidence": 0.99,
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "proposed_route": "knowledge/learning-thor/current/raw-screenshots",
                "metadata": {
                    "package": {
                        "trusted_package_manifest": True,
                        "related_person_refs": [
                            "Thor",
                            "Els",
                            "Unknown Historical Person",
                        ],
                    },
                    "multimodal": {
                        "modality": "image",
                        "media_type": "image/png",
                        "extraction": {
                            "status": "metadata_only",
                            "model_required": True,
                            "planned_features": ["visual_characteristics"],
                        },
                    },
                },
            }],
        }

        self.assertEqual(server_runtime._learning_register_job(job), 1)

        state = server_runtime.LEARNING_STORE.state()
        source = next(
            item for item in state["sources"]
            if item["source_ref"] == "art-identity-mentions"
        )
        self.assertEqual(
            set(source["related_person_ids"]),
            set(),
        )
        self.assertNotIn("Thor", source["related_person_ids"])
        self.assertNotIn("Els", source["related_person_ids"])
        self.assertEqual(
            set(source["metadata"]["raw_person_mentions"]),
            {"Thor", "Els", "Unknown Historical Person"},
        )
        self.assertEqual(
            set(source["metadata"]["related_person_ids"]),
            set(),
        )

        identity = server_runtime.IDENTITY_STORE.state()
        self.assertEqual(identity["summary"]["people"], 2)
        self.assertEqual(identity["summary"]["mentions"], 3)
        self.assertEqual(identity["summary"]["unresolved_mentions"], 3)
        self.assertEqual({m["raw_text"] for m in identity["mentions"] if m["status"] == "unresolved"},
                         {"Thor", "Els", "Unknown Historical Person"})

        ledger = server_runtime.INGEST_PROJECTION_STORE.artifact_state(
            "art-identity-mentions"
        )
        identity_projection = next(
            item for item in ledger["projections"]
            if item["destination"] == "identity_context"
        )
        self.assertEqual(
            identity_projection["status"],
            "needs_identity_review",
        )
        self.assertEqual(
            set(identity_projection["detail"]["resolved_person_ids"]),
            set(),
        )
        self.assertEqual(
            len(identity_projection["detail"]["unresolved_mentions"]),
            3,
        )

        fabric = server_runtime.cognitive.integrated.FABRIC_STORE.snapshot(
            event_limit=20,
            memory_limit=1,
        )
        lineage = [
            item
            for item in fabric["events"]
            if item["event_type"] == "SIGNAL"
            and item["payload"].get("kind") in {
                "native-ingest-job",
                "identity-attribution",
                "learning-source-registration",
                "evidence-indexed",
            }
        ]
        kinds = {item["payload"].get("kind") for item in lineage}
        self.assertEqual(
            kinds,
            {
                "native-ingest-job",
                "identity-attribution",
                "learning-source-registration",
                "evidence-indexed",
            },
        )
        ingest_event = next(
            item for item in lineage
            if item["payload"].get("kind") == "native-ingest-job"
        )
        self.assertEqual(
            ingest_event["payload"]["job_id"],
            "ing-identity-mentions",
        )
        self.assertEqual(
            ingest_event["payload"]["artifact_count"],
            1,
        )
        self.assertEqual(
            ingest_event["payload"]["unresolved_identity_mentions"],
            3,
        )

    def test_post_approval_people_edit_refreshes_learning_memory_and_identity_projection(self):
        server_runtime.IDENTITY_STORE.create_person(
            "Thor",
            "household_member",
            person_id="thor",
        )
        server_runtime.IDENTITY_STORE.create_person(
            "Els",
            "household_member",
            person_id="els",
        )
        base_job = {
            "id": "ing-people-refresh",
            "source_name": "conversation.png",
            "source_sha256": "1" * 64,
            "source_project": "Learning Thor",
            "artifacts": [{
                "id": "art-people-refresh",
                "job_id": "ing-people-refresh",
                "relative_path": "Source Screenshots/conversation.png",
                "sha256": "2" * 64,
                "media_type": "image/png",
                "domain": "knowledge",
                "artifact_type": "raw_evidence",
                "person_ref": None,
                "people": [{
                    "person_ref": "thor",
                    "relationship_role": "participant",
                    "confidence": 1.0,
                    "source": "owner_review",
                }],
                "related_person_refs": ["thor"],
                "confidence": 0.99,
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "proposed_route": "knowledge/learning-thor/current/raw-screenshots",
                "metadata": {
                    "multimodal": {
                        "modality": "image",
                        "media_type": "image/png",
                        "extraction": {
                            "status": "metadata_only",
                            "model_required": True,
                            "planned_features": ["visual_characteristics"],
                        },
                    }
                },
            }],
        }
        self.assertEqual(server_runtime._learning_register_job(base_job), 1)

        revised_artifact = dict(base_job["artifacts"][0])
        revised_artifact["people"] = [
            {
                "person_ref": "thor",
                "relationship_role": "participant",
                "confidence": 1.0,
                "source": "owner_review",
            },
            {
                "person_ref": "els",
                "relationship_role": "participant",
                "confidence": 1.0,
                "source": "owner_review",
            },
        ]
        revised_artifact["related_person_refs"] = ["thor", "els"]
        payload = {"ok": True, "artifact": revised_artifact}

        original_get = server_runtime._json_get
        server_runtime._json_get = lambda *_args, **_kwargs: (
            200,
            {
                "ok": True,
                "job": {
                    "id": "ing-people-refresh",
                    "source_name": "conversation.png",
                    "source_sha256": "1" * 64,
                    "source_project": "Learning Thor",
                    "artifacts": [],
                },
            },
        )
        try:
            self.assertEqual(
                server_runtime._capture_ingest_artifact_mutation(payload),
                1,
            )
        finally:
            server_runtime._json_get = original_get

        learning = server_runtime.LEARNING_STORE.state()
        source = next(
            item for item in learning["sources"]
            if item["source_ref"] == "art-people-refresh"
        )
        self.assertEqual(
            set(source["related_person_ids"]),
            set(),
        )

        ledger = server_runtime.INGEST_PROJECTION_STORE.artifact_state(
            "art-people-refresh"
        )
        identity = next(
            item for item in ledger["projections"]
            if item["destination"] == "identity_context"
        )
        self.assertEqual(
            set(identity["detail"]["person_refs"]),
            {"thor", "els"},
        )

        self.assertEqual(identity["detail"]["resolved_person_ids"], [])
        self.assertEqual(identity["status"], "needs_identity_review")
        recalled = server_runtime.cognitive.integrated.MEMORY_STORE.recall(
            query="art-people-refresh els thor",
            kinds=["provenance"],
            touch=False,
        )
        self.assertEqual(recalled["count"], 1)
        self.assertIn("els", recalled["items"][0]["content"])
        self.assertIn("thor", recalled["items"][0]["content"])

    def test_ingest_artifact_inventory_pages_until_exact_total(self):
        original_get = server_runtime._json_get
        seen = []

        def fake_get(url, timeout=4.0):
            seen.append(url)
            if "offset=0" in url:
                return 200, {
                    "ok": True,
                    "total": 3,
                    "artifact_ids": ["art-a", "art-b"],
                    "next_offset": 2,
                    "complete": False,
                }
            if "offset=2" in url:
                return 200, {
                    "ok": True,
                    "total": 3,
                    "artifact_ids": ["art-c"],
                    "next_offset": None,
                    "complete": True,
                }
            return 404, {"ok": False}

        server_runtime._json_get = fake_get
        try:
            result = server_runtime._ingest_artifact_inventory(
                "http://ingest.invalid",
                page_size=2,
            )
        finally:
            server_runtime._json_get = original_get

        self.assertTrue(result["available"])
        self.assertTrue(result["complete"])
        self.assertEqual(result["total"], 3)
        self.assertEqual(
            result["artifact_ids"],
            ["art-a", "art-b", "art-c"],
        )
        self.assertEqual(len(seen), 2)

    def test_review_required_artifact_is_owner_review_not_projection_blocker(self):
        def fake_get(url, timeout=4.0):
            if url.endswith("/api/ingest/summary"):
                return 200, {
                    "ok": True,
                    "queue": {
                        "jobs_failed": 0,
                        "artifacts_review_required": 1,
                        "artifacts_quarantine": 0,
                        "work_active": 0,
                        "work_review": 1,
                        "work_blocked": 0,
                        "work_dead_letter": 0,
                        "work_completed": 0,
                        "work_retired": 0,
                        "work_active_queue": 1,
                    },
                }
            if "/api/ingest/people?" in url:
                return 200, {
                    "ok": True,
                    "summary": {
                        "artifacts_total": 1,
                        "artifacts_returned": 1,
                        "inventory_truncated": False,
                        "review_required": 1,
                    },
                    "artifact_ids": ["art-owner-review"],
                }
            if "/api/ingest/ready?" in url:
                return 200, {"ok": True, "envelopes": []}
            if "/api/ingest/inventory?" in url:
                return 200, {
                    "ok": True,
                    "total": 1,
                    "artifact_ids": ["art-owner-review"],
                    "artifacts": [{
                        "id": "art-owner-review",
                        "job_id": "job-owner-review",
                        "status": "STAGED",
                        "disposition": "REVIEW_REQUIRED",
                    }],
                    "projectable_artifact_ids": [],
                    "review_artifact_ids": ["art-owner-review"],
                    "retired_artifact_ids": [],
                    "next_offset": None,
                    "complete": True,
                }
            return 404, {"ok": False}

        original = server_runtime._json_get
        server_runtime._json_get = fake_get
        try:
            report = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original

        self.assertTrue(report["ok"], report)
        self.assertEqual(report["status"], "OWNER_REVIEW")
        self.assertEqual(report["counts"]["projectable_artifacts"], 0)
        self.assertEqual(report["counts"]["owner_review_artifacts"], 1)
        self.assertEqual(report["counts"]["native_missing"], 0)
        self.assertNotIn(
            "artifacts_missing_native_projection",
            report["blockers"],
        )

    def test_ingest_acceptance_distinguishes_native_completion_from_external_adapter(self):
        job = {
            "id": "ing-acceptance",
            "source_name": "evidence.png",
            "source_sha256": "3" * 64,
            "source_project": "Learning Thor",
            "artifacts": [{
                "id": "art-acceptance",
                "job_id": "ing-acceptance",
                "relative_path": "evidence.png",
                "sha256": "4" * 64,
                "media_type": "image/png",
                "domain": "knowledge",
                "artifact_type": "raw_evidence",
                "person_ref": None,
                "confidence": 0.99,
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "proposed_route": "knowledge/learning-thor/current",
                "metadata": {
                    "multimodal": {
                        "modality": "image",
                        "media_type": "image/png",
                        "extraction": {
                            "status": "metadata_only",
                            "model_required": True,
                            "planned_features": ["visual_characteristics"],
                        },
                    }
                },
            }],
        }
        self.assertEqual(server_runtime._learning_register_job(job), 1)

        def fake_get(url, timeout=4.0):
            if url.endswith("/api/ingest/summary"):
                return 200, {
                    "ok": True,
                    "queue": {
                        "jobs_failed": 0,
                        "artifacts_review_required": 0,
                        "artifacts_quarantine": 0,
                        "work_active": 0,
                        "work_review": 0,
                        "work_blocked": 0,
                        "work_dead_letter": 0,
                        "work_completed": 1,
                        "work_retired": 0,
                        "work_active_queue": 0,
                    },
                }
            if "/api/ingest/people?" in url:
                return 200, {
                    "ok": True,
                    "summary": {
                        "artifacts_total": 1,
                        "artifacts_returned": 1,
                        "inventory_truncated": False,
                        "review_required": 0,
                    },
                    "artifact_ids": ["art-acceptance"],
                }
            if "/api/ingest/ready?" in url:
                return 200, {
                    "ok": True,
                    "envelopes": [{
                        "artifact_id": "art-acceptance",
                        "adapter": {
                            "adapter_id": "knowledge-fabric",
                            "configured": False,
                        },
                    }],
                }
            return 404, {"ok": False}

        original = server_runtime._json_get
        server_runtime._json_get = fake_get
        try:
            report = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original

        self.assertTrue(report["ok"])
        self.assertEqual(report["status"], "COMPLETE")
        self.assertEqual(report["counts"]["ingest_artifacts"], 1)
        self.assertEqual(report["counts"]["native_core_complete"], 1)
        self.assertEqual(report["counts"]["native_missing"], 0)
        self.assertEqual(report["counts"]["external_handoffs_unconfigured"], 1)
        self.assertFalse(
            report["external_adapter_policy"]["required_for_native_completion"]
        )

        historical_candidate = (
            server_runtime.FINANCIAL_STORE.register_ingest_candidate(
                artifact_id="art-historical-financial-candidate",
                job_id="job-historical-financial",
                source_name="historical-financial.json",
                source_project="Historical Import",
                relative_path="historical-financial.json",
                artifact_sha256="9" * 64,
                person_id=None,
                confidence=0.8,
                payload={"historical": True},
            )
        )
        server_runtime._json_get = fake_get
        try:
            historical_only = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original
        self.assertEqual(historical_only["status"], "COMPLETE")
        self.assertEqual(
            historical_only["counts"]["native_domain_candidates_pending"],
            0,
        )
        native_review = next(
            item for item in historical_only["checks"]
            if item["name"] == "native_domain_review"
        )
        self.assertTrue(
            native_review["detail"]["artifact_inventory_scoped"]
        )

        current_candidate = (
            server_runtime.FINANCIAL_STORE.register_ingest_candidate(
                artifact_id="art-acceptance",
                job_id="ing-acceptance",
                source_name="evidence.png",
                source_project="Learning Thor",
                relative_path="evidence.png",
                artifact_sha256="4" * 64,
                person_id=None,
                confidence=0.99,
                payload={"current": True},
            )
        )
        server_runtime._json_get = fake_get
        try:
            current_review = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original
        self.assertTrue(current_review["ok"], current_review)
        self.assertEqual(current_review["status"], "OWNER_REVIEW")
        self.assertEqual(
            current_review["counts"]["native_domain_candidates_pending"],
            1,
        )
        self.assertEqual(
            current_review["counts"][
                "native_domain_candidates_pending_by_domain"
            ]["financial"],
            1,
        )
        self.assertIn(
            "native_domain_candidates_pending_owner_review",
            current_review["attention"],
        )

        server_runtime.FINANCIAL_STORE.review_ingest_candidate(
            current_candidate["candidate_id"],
            "rejected",
            reviewer="owner-admin",
            note="acceptance regression cleanup",
        )
        # The historical pending candidate intentionally remains. It must stay
        # outside this exact current-ingest acceptance inventory.
        self.assertEqual(
            historical_candidate["status"],
            "pending",
        )

        self.assertEqual(report["counts"]["workflow_active_queue"], 0)
        workflow_check = next(
            item for item in report["checks"]
            if item["name"] == "workflow_queue"
        )
        self.assertEqual(workflow_check["status"], "pass")
        self.assertTrue(workflow_check["detail"]["drained"])

        def with_workflow(**workflow_counts):
            def fake(url, timeout=4.0):
                status, payload = fake_get(url, timeout)
                if url.endswith("/api/ingest/summary") and status == 200:
                    payload = dict(payload)
                    queue = dict(payload.get("queue") or {})
                    queue.update(workflow_counts)
                    queue["work_active_queue"] = (
                        int(queue.get("work_active") or 0)
                        + int(queue.get("work_review") or 0)
                        + int(queue.get("work_blocked") or 0)
                        + int(queue.get("work_dead_letter") or 0)
                    )
                    payload["queue"] = queue
                return status, payload
            return fake

        server_runtime._json_get = with_workflow(
            work_active=1,
            work_completed=0,
        )
        try:
            processing = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original
        self.assertTrue(processing["ok"], processing)
        self.assertEqual(processing["status"], "PROCESSING")
        self.assertIn(
            "ingest_workflow_processing",
            processing["attention"],
        )
        processing_check = next(
            item for item in processing["checks"]
            if item["name"] == "workflow_queue"
        )
        self.assertEqual(processing_check["status"], "attention")
        self.assertFalse(processing_check["detail"]["drained"])

        server_runtime._json_get = with_workflow(
            work_review=1,
            work_completed=0,
        )
        try:
            owner_review = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original
        self.assertTrue(owner_review["ok"], owner_review)
        self.assertEqual(owner_review["status"], "OWNER_REVIEW")
        self.assertIn(
            "ingest_workflow_review",
            owner_review["attention"],
        )

        server_runtime._json_get = with_workflow(
            work_dead_letter=1,
            work_completed=0,
        )
        try:
            workflow_blocked = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original
        self.assertFalse(workflow_blocked["ok"])
        self.assertEqual(workflow_blocked["status"], "BLOCKED")
        self.assertIn(
            "dead_letter_ingest_workflow",
            workflow_blocked["blockers"],
        )
        blocked_check = next(
            item for item in workflow_blocked["checks"]
            if item["name"] == "workflow_queue"
        )
        self.assertEqual(blocked_check["status"], "fail")

        def fake_without_workflow(url, timeout=4.0):
            status, payload = fake_get(url, timeout)
            if url.endswith("/api/ingest/summary") and status == 200:
                payload = dict(payload)
                queue = {
                    key: value
                    for key, value in (payload.get("queue") or {}).items()
                    if not str(key).startswith("work_")
                }
                payload["queue"] = queue
            return status, payload

        server_runtime._json_get = fake_without_workflow
        try:
            unavailable = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original
        self.assertFalse(unavailable["ok"])
        self.assertEqual(unavailable["status"], "BLOCKED")
        self.assertIn(
            "ingest_workflow_state_unavailable",
            unavailable["blockers"],
        )
        unavailable_check = next(
            item for item in unavailable["checks"]
            if item["name"] == "workflow_queue"
        )
        self.assertEqual(unavailable_check["status"], "fail")
        self.assertFalse(
            unavailable_check["detail"]["reporting_available"]
        )

        def fake_unverified_inventory(url, timeout=4.0):
            status, payload = fake_get(url, timeout)
            if "/api/ingest/people?" in url:
                payload = {
                    "ok": True,
                    "summary": {
                        "artifacts_total": 1,
                        "artifacts_returned": 0,
                        "inventory_truncated": False,
                        "review_required": 0,
                    },
                }
            return status, payload

        server_runtime._json_get = fake_unverified_inventory
        try:
            unverified = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original
        self.assertFalse(unverified["ok"])
        self.assertEqual(unverified["status"], "BLOCKED")
        self.assertEqual(unverified["counts"]["inventory_unverified"], 1)
        self.assertIn(
            "ingest_artifact_inventory_unverified",
            unverified["blockers"],
        )
        unverified_projection = next(
            item for item in unverified["checks"]
            if item["name"] == "native_projection"
        )
        self.assertEqual(unverified_projection["status"], "fail")
        self.assertFalse(
            unverified_projection["detail"]["id_reconciliation"]
        )

        # A stale native artifact must not be allowed to mask a missing
        # projection from the current ingest inventory.
        stale_job = dict(job)
        stale_job["id"] = "ing-acceptance-stale"
        stale_job["source_name"] = "stale-evidence.png"
        stale_artifact = dict(job["artifacts"][0])
        stale_artifact["id"] = "art-stale-native"
        stale_artifact["job_id"] = "ing-acceptance-stale"
        stale_artifact["relative_path"] = "stale-evidence.png"
        stale_artifact["sha256"] = "5" * 64
        stale_job["artifacts"] = [stale_artifact]
        self.assertEqual(server_runtime._learning_register_job(stale_job), 1)

        # If Ingest says a second artifact exists but Master has no native
        # projection for it, acceptance must fail rather than silently claiming
        # success.
        def fake_missing(url, timeout=4.0):
            status, payload = fake_get(url, timeout)
            if "/api/ingest/people?" in url:
                payload = {
                    "ok": True,
                    "summary": {
                        "artifacts_total": 2,
                        "artifacts_returned": 2,
                        "inventory_truncated": False,
                        "review_required": 0,
                    },
                    "artifact_ids": [
                        "art-acceptance",
                        "art-current-missing",
                    ],
                }
            return status, payload

        server_runtime._json_get = fake_missing
        try:
            blocked = server_runtime.ingest_acceptance_state()
        finally:
            server_runtime._json_get = original
        self.assertFalse(blocked["ok"])
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["counts"]["native_missing"], 1)
        self.assertIn(
            "artifacts_missing_native_projection",
            blocked["blockers"],
        )

    def test_completed_async_scan_task_notifies_review_outcomes(self):
        review_job = {
            "id": "ing-review-scan",
            "source_name": "review-item.jpg",
            "disposition": "REVIEW_REQUIRED",
            "summary": {"review_required_count": 1},
            "artifacts": [],
        }
        payload = {
            "task": {
                "task_id": "scan-review-test",
                "status": "completed",
                "result": {
                    "processed": [{
                        "job_id": "ing-review-scan",
                        "source": "review-item.jpg",
                    }],
                    "errors": [],
                    "skipped": [],
                },
            }
        }
        notice = server_runtime._ingest_job_notification(review_job)
        self.assertEqual(notice["event_type"], "ingest.review_required")
        self.assertEqual(notice["dedupe_key"], "ingest.job.ing-review-scan")
        self.assertIn("1 artifact", notice["body"])

        original_get = server_runtime._json_get
        original_notify = server_runtime._notify_ingest_job
        seen = []
        server_runtime._json_get = lambda *_args, **_kwargs: (
            200,
            {"ok": True, "job": review_job},
        )
        server_runtime._notify_ingest_job = (
            lambda job, **kwargs: seen.append((job, kwargs)) or True
        )
        try:
            notified = server_runtime._notify_completed_scan_task(payload)
        finally:
            server_runtime._json_get = original_get
            server_runtime._notify_ingest_job = original_notify

        self.assertEqual(notified, 1)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][0]["id"], "ing-review-scan")
        self.assertEqual(seen[0][1]["fallback_name"], "review-item.jpg")
        self.assertEqual(
            server_runtime._notify_completed_scan_task(
                {"task": {"status": "running"}}
            ),
            0,
        )

    def test_rejected_ingest_artifact_is_retired_not_native_complete(self):
        job = {
            "id": "ing-rejected-native",
            "source_name": "rejected.md",
            "source_sha256": "1" * 64,
            "source_project": "Learning Thor",
            "artifacts": [{
                "id": "art-rejected-native",
                "job_id": "ing-rejected-native",
                "relative_path": "rejected.md",
                "sha256": "2" * 64,
                "media_type": "text/markdown",
                "domain": "knowledge",
                "artifact_type": "document",
                "person_ref": None,
                "confidence": 0.99,
                "status": "REJECTED",
                "disposition": "REJECTED",
                "proposed_route": "knowledge/learning-thor/rejected",
                "metadata": {
                    "multimodal": {
                        "modality": "text",
                        "media_type": "text/markdown",
                        "extraction": {
                            "status": "text_sample_profiled",
                            "model_required": False,
                            "planned_features": [],
                        },
                    },
                },
            }],
        }

        self.assertEqual(server_runtime._learning_register_job(job), 1)

        ledger = server_runtime.INGEST_PROJECTION_STORE.artifact_state(
            "art-rejected-native"
        )
        learning_projection = next(
            item for item in ledger["projections"]
            if item["destination"] == "learning"
        )
        self.assertEqual(learning_projection["status"], "rejected")
        self.assertTrue(ledger["retired"])
        self.assertTrue(ledger["terminal"])
        self.assertFalse(ledger["core_projection_complete"])

        source = next(
            item for item in server_runtime.LEARNING_STORE.state()["sources"]
            if item["source_ref"] == "art-rejected-native"
        )
        self.assertEqual(source["status"], "rejected")

    def test_learning_sync_ingest_pages_every_job_when_unbounded(self):
        original_get = server_runtime._json_get
        original_project = server_runtime._learning_register_job_isolated
        projected = []

        def fake_get(url, timeout=4.0):
            if "/api/ingest/jobs?" in url:
                if "offset=0" in url:
                    return 200, {
                        "ok": True,
                        "total": 2,
                        "jobs": [{"id": "ing-page-a"}],
                        "next_offset": 1,
                        "complete": False,
                    }
                if "offset=1" in url:
                    return 200, {
                        "ok": True,
                        "total": 2,
                        "jobs": [{"id": "ing-page-b"}],
                        "next_offset": None,
                        "complete": True,
                    }
            if "/api/ingest/jobs/ing-page-a" in url:
                return 200, {"ok": True, "job": {"id": "ing-page-a", "artifacts": []}}
            if "/api/ingest/jobs/ing-page-b" in url:
                return 200, {"ok": True, "job": {"id": "ing-page-b", "artifacts": []}}
            return 404, {"ok": False}

        def fake_project(job):
            projected.append(job["id"])
            return {"attempted": 0, "registered": 0, "errors": []}

        server_runtime._json_get = fake_get
        server_runtime._learning_register_job_isolated = fake_project
        try:
            result = server_runtime.learning_sync_ingest(limit=0)
        finally:
            server_runtime._json_get = original_get
            server_runtime._learning_register_job_isolated = original_project

        self.assertTrue(result["ok"])
        self.assertTrue(result["inventory_complete"])
        self.assertEqual(result["jobs_seen"], 2)
        self.assertEqual(result["jobs_available"], 2)
        self.assertEqual(result["jobs_inspected"], 2)
        self.assertEqual(projected, ["ing-page-a", "ing-page-b"])

    def test_learning_sync_ingest_reports_partial_projection_failure(self):
        original_get = server_runtime._json_get
        original_project = server_runtime._learning_register_job_isolated

        def fake_get(url, timeout=4.0):
            if "/api/ingest/jobs?" in url:
                return 200, {
                    "ok": True,
                    "jobs": [{"id": "ing-partial"}],
                }
            if "/api/ingest/jobs/ing-partial" in url:
                return 200, {
                    "ok": True,
                    "job": {
                        "id": "ing-partial",
                        "artifacts": [
                            {"id": "art-good"},
                            {"id": "art-bad"},
                        ],
                    },
                }
            return 404, {"ok": False}

        server_runtime._json_get = fake_get
        server_runtime._learning_register_job_isolated = lambda _job: {
            "attempted": 2,
            "registered": 1,
            "errors": [{
                "artifact_id": "art-bad",
                "error": "synthetic projection failure",
            }],
        }
        try:
            result = server_runtime.learning_sync_ingest(limit=10)
        finally:
            server_runtime._json_get = original_get
            server_runtime._learning_register_job_isolated = original_project

        self.assertFalse(result["ok"])
        self.assertEqual(result["artifact_projection_attempts"], 2)
        self.assertEqual(result["artifact_projection_successes"], 1)
        self.assertEqual(result["artifact_projection_failures"], 1)
        self.assertEqual(result["errors"][0]["artifact_id"], "art-bad")

    def test_native_reconcile_propagates_projection_failure_status(self):
        original_sync = server_runtime.learning_sync_ingest
        original_materialize = server_runtime.materialize_approved_learning

        server_runtime.learning_sync_ingest = lambda _limit=1000: {
            "ok": False,
            "jobs_seen": 1,
            "jobs_inspected": 1,
            "artifact_projection_attempts": 2,
            "artifact_projection_successes": 1,
            "artifact_projection_failures": 1,
            "sources_registered": 1,
            "errors": [{
                "artifact_id": "art-bad",
                "error": "synthetic projection failure",
            }],
        }
        server_runtime.materialize_approved_learning = lambda limit=10000: {
            "ok": True,
            "materialized": 0,
            "deduplicated": 0,
            "errors": [],
        }
        try:
            result = server_runtime.native_ingest_reconcile(limit=10)
        finally:
            server_runtime.learning_sync_ingest = original_sync
            server_runtime.materialize_approved_learning = original_materialize

        self.assertFalse(result["ok"])
        self.assertEqual(result["artifact_projection_attempts"], 2)
        self.assertEqual(result["artifact_projection_successes"], 1)
        self.assertEqual(result["artifact_projection_failures"], 1)
        self.assertEqual(len(result["errors"]), 1)

    def test_batch_reanalysis_reprojection_fetches_each_job_once(self):
        original_get = server_runtime._json_get
        original_project = server_runtime._learning_register_job_isolated
        fetched = []
        projected = []

        def fake_get(url, timeout=4.0):
            fetched.append(url)
            return 200, {
                "ok": True,
                "job": {
                    "id": "ing-reanalysis-batch",
                    "artifacts": [
                        {"id": "art-a", "job_id": "ing-reanalysis-batch"},
                        {"id": "art-b", "job_id": "ing-reanalysis-batch"},
                        {"id": "art-untouched", "job_id": "ing-reanalysis-batch"},
                    ],
                },
            }

        def fake_project(job):
            projected.append([
                artifact["id"]
                for artifact in job.get("artifacts") or []
            ])
            return {
                "attempted": len(job.get("artifacts") or []),
                "registered": len(job.get("artifacts") or []),
                "errors": [],
            }

        server_runtime._json_get = fake_get
        server_runtime._learning_register_job_isolated = fake_project
        try:
            result = server_runtime._reproject_ingest_updates([
                {
                    "artifact_id": "art-a",
                    "job_id": "ing-reanalysis-batch",
                },
                {
                    "artifact_id": "art-b",
                    "job_id": "ing-reanalysis-batch",
                },
            ])
        finally:
            server_runtime._json_get = original_get
            server_runtime._learning_register_job_isolated = original_project

        self.assertTrue(result["ok"])
        self.assertEqual(result["attempted"], 2)
        self.assertEqual(result["projected"], 2)
        self.assertEqual(result["jobs_fetched"], 1)
        self.assertEqual(len(fetched), 1)
        self.assertEqual(projected, [["art-a", "art-b"]])

    def test_isolated_ingest_projection_skips_dead_letter_but_projects_siblings(self):
        job = {
            "id": "ing-dead-letter-isolation",
            "artifacts": [
                {
                    "id": "art-stopped",
                    "relative_path": "stopped.md",
                    "workflow": {
                        "stage": "recycle_limit_reached",
                        "work_state": "dead_letter",
                    },
                },
                {
                    "id": "art-healthy",
                    "relative_path": "healthy.md",
                    "workflow": {
                        "stage": "native_projection",
                        "work_state": "active",
                    },
                },
            ],
        }
        original = server_runtime._learning_register_job
        original_state = (
            server_runtime.INGEST_PROJECTION_STORE.artifact_state
        )
        original_sync = server_runtime._sync_ingest_workflow_projection
        attempted = []

        def fake_register(single_job):
            attempted.append(
                single_job["artifacts"][0]["id"]
            )
            return 1

        server_runtime._learning_register_job = fake_register
        server_runtime.INGEST_PROJECTION_STORE.artifact_state = (
            lambda _artifact_id: {
                "core_projection_complete": True,
                "retired": False,
                "core_projection_status": {},
            }
        )
        server_runtime._sync_ingest_workflow_projection = (
            lambda _artifact, _ledger: {"ok": True}
        )
        try:
            result = server_runtime._learning_register_job_isolated(
                job
            )
        finally:
            server_runtime._learning_register_job = original
            server_runtime.INGEST_PROJECTION_STORE.artifact_state = (
                original_state
            )
            server_runtime._sync_ingest_workflow_projection = (
                original_sync
            )

        self.assertEqual(attempted, ["art-healthy"])
        self.assertEqual(result["registered"], 1)
        self.assertEqual(result["errors"], [])

    def test_isolated_ingest_projection_continues_after_middle_artifact_failure(self):
        job = {
            "id": "ing-isolated-failure",
            "artifacts": [
                {"id": "art-first", "relative_path": "first.md"},
                {"id": "art-bad", "relative_path": "bad.md"},
                {"id": "art-last", "relative_path": "last.md"},
            ],
        }
        original = server_runtime._learning_register_job
        original_state = server_runtime.INGEST_PROJECTION_STORE.artifact_state
        attempted = []

        def fake_register(single_job):
            artifact = single_job["artifacts"][0]
            attempted.append(artifact["id"])
            if artifact["id"] == "art-bad":
                raise ValueError("synthetic projection failure")
            return 1

        def fake_state(artifact_id):
            return {
                "core_projection_complete": True,
                "retired": False,
                "core_projection_status": {},
            }

        server_runtime._learning_register_job = fake_register
        server_runtime.INGEST_PROJECTION_STORE.artifact_state = fake_state
        try:
            result = server_runtime._learning_register_job_isolated(job)
        finally:
            server_runtime._learning_register_job = original
            server_runtime.INGEST_PROJECTION_STORE.artifact_state = original_state

        self.assertEqual(
            attempted,
            ["art-first", "art-bad", "art-last"],
        )
        self.assertEqual(result["attempted"], 3)
        self.assertEqual(result["registered"], 2)
        self.assertEqual(len(result["errors"]), 1)
        self.assertEqual(result["errors"][0]["artifact_id"], "art-bad")

    def test_isolated_ingest_projection_reports_inner_caught_native_failure(self):
        job = {
            "id": "ing-inner-failure",
            "artifacts": [{
                "id": "art-inner-failure",
                "relative_path": "inner.md",
            }],
        }
        original = server_runtime._learning_register_job
        original_state = server_runtime.INGEST_PROJECTION_STORE.artifact_state

        server_runtime._learning_register_job = lambda _job: 0
        server_runtime.INGEST_PROJECTION_STORE.artifact_state = lambda _artifact_id: {
            "core_projection_complete": False,
            "retired": False,
            "core_projection_status": {
                "evidence": {"expected": "stored", "actual": "stored", "ok": True},
                "learning": {
                    "expected": "source_registered",
                    "actual": "source_registered",
                    "ok": True,
                },
                "memory_provenance": {
                    "expected": "stored",
                    "actual": "failed",
                    "ok": False,
                },
            },
        }
        try:
            result = server_runtime._learning_register_job_isolated(job)
        finally:
            server_runtime._learning_register_job = original
            server_runtime.INGEST_PROJECTION_STORE.artifact_state = original_state

        self.assertEqual(result["registered"], 0)
        self.assertEqual(len(result["errors"]), 1)
        failure = result["errors"][0]
        self.assertEqual(failure["artifact_id"], "art-inner-failure")
        self.assertEqual(failure["error"], "native_core_projection_incomplete")
        self.assertEqual(
            failure["destinations"]["memory_provenance"]["actual"],
            "failed",
        )

    def test_approved_structure_candidate_stays_out_of_long_term_memory(self):
        source = server_runtime.LEARNING_STORE.register_source(
            source_kind="ingest_artifact",
            source_ref="art-structure-only",
            modality="text",
            content_sha256="8" * 64,
            metadata={"relative_path": "structure.json", "domain": "knowledge"},
        )
        observation = server_runtime.LEARNING_STORE.add_observation(
            source_id=source["source_id"],
            feature_type="artifact.content_structure",
            value={
                "relative_path": "structure.json",
                "parser": "json",
                "structure": {"top_level_keys": ["engine", "runtime"]},
            },
            confidence=0.99,
            derivation_type="extracted",
            extractor="msc-ingest-content-analysis-v1",
        )
        status, reviewed = self.request(
            "POST",
            f"/api/learning/observations/{observation['observation_id']}/review",
            {"action": "approved", "reviewer": "owner-admin"},
        )
        self.assertEqual(status, 200)
        self.assertFalse(reviewed["materialization"]["materialized"])
        self.assertEqual(
            reviewed["materialization"]["reason"],
            "reviewed_structural_candidate_not_memory",
        )
        memories = server_runtime.cognitive.integrated.MEMORY_STORE.by_source_refs(
            source_kind="learning_observation",
            source_refs=[observation["observation_id"]],
            include_archived=True,
            limit=10,
        )
        self.assertEqual(memories, [])

    def test_rejected_approved_learning_archives_materialized_memory(self):
        source = server_runtime.LEARNING_STORE.register_source(
            source_kind="ingest_artifact",
            source_ref="art-learning-retract",
            modality="text",
            content_sha256="9" * 64,
            metadata={"relative_path": "retract.md", "domain": "knowledge"},
        )
        observation = server_runtime.LEARNING_STORE.add_observation(
            source_id=source["source_id"],
            feature_type="artifact.document_text",
            value={"relative_path": "retract.md", "text": "temporary accepted knowledge"},
            confidence=0.9,
            derivation_type="extracted",
            extractor="test",
        )
        observation_id = observation["observation_id"]

        status, approved = self.request(
            "POST",
            f"/api/learning/observations/{observation_id}/review",
            {"action": "approved", "reviewer": "owner-admin"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(approved["materialization"]["materialized"])
        active = server_runtime.cognitive.integrated.MEMORY_STORE.by_source_refs(
            source_kind="learning_observation",
            source_refs=[observation_id],
            include_archived=False,
            limit=10,
        )
        self.assertEqual(len(active), 1)

        status, rejected = self.request(
            "POST",
            f"/api/learning/observations/{observation_id}/review",
            {"action": "rejected", "reviewer": "owner-admin"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(rejected["materialization"]["archived"], 1)
        active = server_runtime.cognitive.integrated.MEMORY_STORE.by_source_refs(
            source_kind="learning_observation",
            source_refs=[observation_id],
            include_archived=False,
            limit=10,
        )
        archived = server_runtime.cognitive.integrated.MEMORY_STORE.by_source_refs(
            source_kind="learning_observation",
            source_refs=[observation_id],
            include_archived=True,
            limit=10,
        )
        self.assertEqual(active, [])
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0]["status"], "archived")

    def test_approved_ingest_learning_backfill_is_idempotent(self):
        source = server_runtime.LEARNING_STORE.register_source(
            source_kind="ingest_artifact",
            source_ref="art-approved-backfill",
            modality="text",
            content_sha256="a" * 64,
            metadata={
                "relative_path": "raw_project/approved.md",
                "domain": "knowledge",
            },
        )
        observation = server_runtime.LEARNING_STORE.add_observation(
            source_id=source["source_id"],
            feature_type="artifact.document_text",
            value={
                "relative_path": "raw_project/approved.md",
                "text": "Approved knowledge should become semantic Memory.",
            },
            confidence=0.98,
            derivation_type="extracted",
            extractor="test",
            review_state="approved",
        )

        first = server_runtime.materialize_approved_learning(limit=100)
        second = server_runtime.materialize_approved_learning(limit=100)
        self.assertEqual(first["materialized"], 1)
        self.assertEqual(second["materialized"], 1)
        self.assertEqual(second["deduplicated"], 1)

        rows = server_runtime.cognitive.integrated.MEMORY_STORE.by_source_refs(
            source_kind="learning_observation",
            source_refs=[observation["observation_id"]],
            kind="semantic",
            limit=10,
        )
        self.assertEqual(len(rows), 1)
        self.assertIn(
            "Approved knowledge should become semantic Memory.",
            rows[0]["content"],
        )

    def test_completed_async_scan_task_projects_processed_jobs(self):
        job = {
            "id": "ing-async-scan",
            "artifacts": [{
                "id": "art-async-scan",
                "relative_path": "notes.txt",
                "sha256": "e" * 64,
                "media_type": "text/plain",
                "domain": "knowledge",
                "artifact_type": "knowledge_artifact",
                "person_ref": "person-example",
                "confidence": 0.98,
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "status": "APPROVED",
                "proposed_route": "knowledge/person-example",
                "metadata": {
                    "multimodal": {
                        "modality": "text",
                        "media_type": "text/plain",
                        "extraction": {
                            "status": "text_sample_profiled",
                            "model_required": False,
                            "planned_features": ["semantic_embeddings"],
                        },
                        "layers": {},
                    }
                },
            }],
        }
        payload = {
            "task": {
                "task_id": "scan-test",
                "status": "completed",
                "result": {
                    "processed": [{"job_id": "ing-async-scan"}],
                    "errors": [],
                    "skipped": [],
                },
            }
        }
        self.assertTrue(
            server_runtime._is_scan_task_route(
                "/api/ingest/scan-tasks/scan-test"
            )
        )
        original = server_runtime._json_get
        server_runtime._json_get = lambda *_args, **_kwargs: (
            200,
            {"ok": True, "job": job},
        )
        try:
            registered = server_runtime._capture_completed_scan_task(payload)
        finally:
            server_runtime._json_get = original

        self.assertEqual(registered, 1)
        state = server_runtime.LEARNING_STORE.state()
        captured = next(
            item for item in state["sources"]
            if item["source_ref"] == "art-async-scan"
        )
        self.assertEqual(captured["metadata"]["job_id"], "ing-async-scan")
        self.assertEqual(captured["status"], "registered")

        self.assertEqual(
            server_runtime._capture_completed_scan_task(
                {"task": {"status": "running"}}
            ),
            0,
        )

    def test_folder_batch_finalize_capture_registers_learning_provenance(self):
        server_runtime.IDENTITY_STORE.create_person(
            "Thor Example",
            "household_member",
            person_id="person-thor",
        )
        server_runtime.IDENTITY_STORE.add_alias(
            "person-thor",
            "Thor",
            source="owner_declared",
        )
        server_runtime.IDENTITY_STORE.create_person(
            "Els Example",
            "household_member",
            person_id="person-els",
        )
        server_runtime.IDENTITY_STORE.add_alias(
            "person-els",
            "Els",
            source="owner_declared",
        )
        prior = server_runtime.LEARNING_STORE.register_source(
            source_kind="ingest_artifact",
            source_ref="art-old-screenshot",
            modality="image",
            person_id=None,
            content_sha256="d" * 64,
            metadata={
                "relative_path": "15621.jpg",
                "ingest_status": "STAGED",
                "disposition": "REVIEW_REQUIRED",
            },
        )
        prior_observation = server_runtime.LEARNING_STORE.add_observation(
            source_id=prior["source_id"],
            feature_type="image.visual_characteristics",
            value={"legacy": True},
            confidence=0.5,
            derivation_type="inferred",
            extractor="legacy-test",
            review_state="approved",
        )
        self.assertEqual(prior_observation["review_state"], "approved")
        materialized_prior = server_runtime.materialize_approved_learning_observation(
            prior_observation
        )
        self.assertTrue(materialized_prior["materialized"])
        prior_memory_id = materialized_prior["memory"]["memory_id"]

        job = {
            "id": "ing-folder-package",
            "artifacts": [{
                "id": "art-folder-screenshot",
                "relative_path": "MSC_Learning_Thor_Ingest/raw_project/Source Screenshots/15621.jpg",
                "sha256": "d" * 64,
                "media_type": "image/jpeg",
                "domain": "knowledge",
                "artifact_type": "raw_evidence",
                "person_ref": None,
                "confidence": 0.99,
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "proposed_route": "knowledge/learning-thor/current/raw-screenshots",
                "metadata": {
                    "related_person_refs": ["Thor", "Els"],
                    "superseded_prior_artifact_ids": ["art-old-screenshot"],
                    "package": {
                        "trusted_package_manifest": True,
                        "package_version": "MSC-LT-INGEST-1.0",
                        "project_scoped": True,
                        "artifact_class": "RAW_SCREENSHOT",
                    },
                    "multimodal": {
                        "modality": "image",
                        "media_type": "image/jpeg",
                        "extraction": {
                            "status": "metadata_only",
                            "model_required": True,
                            "planned_features": ["visual_characteristics"],
                        },
                        "layers": {
                            "original_asset": "staged/source-archive",
                            "embeddings_or_features": "pending_model",
                        },
                    },
                },
            }],
        }
        route = "/api/ingest/folder-batches/fld_0123456789abcdef0123456789abcdef/finalize"
        self.assertTrue(server_runtime._is_folder_batch_finalize_route(route))
        registered = server_runtime._capture_ingest_sources(route, {"job": job})
        self.assertEqual(registered, 1)

        state = server_runtime.LEARNING_STORE.state()
        captured = next(
            item for item in state["sources"]
            if item["source_ref"] == "art-folder-screenshot"
        )
        self.assertEqual(captured["modality"], "image")
        self.assertEqual(
            set(captured["related_person_ids"]),
            set(),
        )
        self.assertEqual(
            captured["metadata"]["identity_link_status"],
            "needs_identity_review",
        )
        self.assertEqual(
            set(captured["metadata"]["raw_related_person_refs"]),
            {"Thor", "Els"},
        )
        self.assertTrue(captured["metadata"]["package"]["trusted_package_manifest"])

        old_source = next(
            item for item in state["sources"]
            if item["source_ref"] == "art-old-screenshot"
        )
        self.assertEqual(old_source["status"], "superseded")
        self.assertEqual(
            old_source["metadata"]["superseded_by_artifact_id"],
            "art-folder-screenshot",
        )
        self.assertEqual(
            server_runtime.LEARNING_STORE.context()["count"],
            0,
            "approved observations from superseded ingest sources must leave retrieval context",
        )
        prior_memory = server_runtime.cognitive.integrated.MEMORY_STORE.get(
            prior_memory_id
        )
        self.assertEqual(prior_memory["status"], "archived")

    def test_ingest_job_capture_registers_provenance_without_fake_semantics(self):
        job = {
            "id": "ing-example",
            "artifacts": [{
                "id": "art-example",
                "relative_path": "person__example__voice.m4a",
                "sha256": "c" * 64,
                "media_type": "audio/mp4",
                "domain": "multimodal",
                "artifact_type": "audio_media",
                "person_ref": "example",
                "confidence": 0.95,
                "disposition": "REVIEW_REQUIRED",
                "proposed_route": "multimodal/example",
                "metadata": {
                    "multimodal": {
                        "modality": "audio",
                        "media_type": "audio/mp4",
                        "extraction": {
                            "status": "metadata_only",
                            "model_required": True,
                            "planned_features": ["speech_transcription", "voice_cadence_and_prosody"],
                        },
                        "layers": {
                            "original_asset": "staged/source-archive",
                            "embeddings_or_features": "pending_model",
                        },
                    }
                },
            }],
        }
        registered = server_runtime._learning_register_job(job)
        self.assertEqual(registered, 1)
        state = server_runtime.LEARNING_STORE.state()
        self.assertEqual(state["summary"]["sources"], 1)
        self.assertEqual(state["summary"]["observations"], 0)
        captured = next(x for x in state["sources"] if x["source_ref"] == "art-example")
        self.assertEqual(captured["modality"], "audio")
        self.assertEqual(captured["metadata"]["model_required"], True)
        self.assertEqual(
            captured["metadata"]["identity_link_status"],
            "needs_identity_review",
        )
        self.assertEqual(
            captured["metadata"]["raw_person_mentions"],
            ["example"],
        )
        mention = next(
            item
            for item in server_runtime.IDENTITY_STORE.list_mentions(limit=20)
            if item["source_ref"] == "art-example"
        )
        self.assertEqual(mention["raw_text"], "example")
        self.assertEqual(mention["relationship_role"], "subject")
        self.assertEqual(mention["status"], "unresolved")
        self.assertEqual(
            mention["provenance"]["origin"],
            "classifier_person_ref",
        )


    def test_conversation_recovery_supplement_keeps_label_through_projection(self):
        recovery = {
            "schema": "MSC-LT-CONVERSATION-RECOVERY-1.0",
            "status": "conversation_derived_supplement",
            "source_role": "supplement",
            "canonical_source_label": (
                "Growth_Repair_Conversation_Supplement_2026-09-27"
            ),
            "recovery_scope": "growth_repair",
            "content_origin": "conversation_derived_recovery",
            "source_kind": "conversation_recovery_supplement",
            "conversation_derived": True,
            "original_standalone_artifact_present": False,
            "original_standalone_artifact_identity_established": False,
            "supplement_bytes_are_not_original_artifact_bytes": True,
            "source_identity_applies_to": "supplement_bytes_only",
            "may_masquerade_as_original_artifact": False,
            "may_claim_original_artifact_hash": False,
            "may_claim_original_artifact_timestamp": False,
            "may_create_direct_evidence_by_provenance_alone": False,
            "semantic_promotion_requires_owner_review": True,
            "derived_engines_may_relabel_as_original": False,
        }
        artifact_id = "art-conversation-recovery"
        job = {
            "id": "job-conversation-recovery",
            "source_name": "MSC_Learning_Thor_Repaired_Ingest.zip",
            "source_project": "Learning Thor",
            "artifacts": [{
                "id": artifact_id,
                "job_id": "job-conversation-recovery",
                "relative_path": (
                    "MSC_Learning_Thor_Ingest/"
                    "05_Growth_Fix_Repair_Conversation_Supplement.md"
                ),
                "sha256": "6" * 64,
                "media_type": "text/markdown",
                "domain": "archive",
                "artifact_type": "conversation_derived_supplement",
                "confidence": 0.99,
                "status": "APPROVED",
                "disposition": "AUTO_STAGE",
                "proposed_route": (
                    "project/learning-thor/conversation-recovery"
                ),
                "metadata": {
                    "package": {
                        "trusted_package_manifest": True,
                        "package_version": "MSC-LT-INGEST-1.0",
                        "artifact_class": (
                            "CONVERSATION_DERIVED_SUPPLEMENT"
                        ),
                        "source_tier": (
                            "CONVERSATION_DERIVED_SUPPLEMENT"
                        ),
                        "source_kind": (
                            "conversation_recovery_supplement"
                        ),
                        "content_origin": (
                            "conversation_derived_recovery"
                        ),
                        "raw_source": False,
                        "evidence_credit": "none",
                        "conversation_recovery": recovery,
                        "project_scoped": True,
                    },
                    "source_tier_assignment": {
                        "schema": "MSC-EVIDENCE-SOURCE-TIER-1.0",
                        "authority": "evidence_engine",
                        "status": "assigned",
                        "normalized_tier": "tier3",
                        "strongest_supported_tier": "tier3",
                        "basis": "derived_or_model_source",
                    },
                    "content_analysis": {
                        "schema": "MSC-INGEST-CONTENT-ANALYSIS-1.0",
                        "status": "profiled",
                        "format": "markdown",
                        "parser": "text-profile",
                        "structure": {},
                        "symbols": {},
                        "system_signals": ["engine", "decoder"],
                        "system_definition_candidate": True,
                        "document_candidate": {
                            "text": (
                                "Recovered conversation says the engine and "
                                "decoder were repaired; this supplement is not "
                                "the missing standalone artifact."
                            ),
                            "truncated": False,
                            "secret_like_lines_redacted": 0,
                            "authoritative": False,
                        },
                    },
                },
            }],
        }

        registered = server_runtime._learning_register_job(job)
        self.assertEqual(registered, 1)

        learning = server_runtime.LEARNING_STORE.state(limit=50)
        source = next(
            item for item in learning["sources"]
            if item["source_ref"] == artifact_id
        )
        self.assertEqual(
            source["metadata"]["conversation_recovery"]["schema"],
            "MSC-LT-CONVERSATION-RECOVERY-1.0",
        )
        # GAP-014: retaining a reviewable document must not discard any
        # part of its recovery or semantic-promotion boundary.
        self.assertEqual(source["metadata"]["conversation_recovery"], recovery)
        self.assertFalse(
            source["metadata"]["original_standalone_artifact_claimed"]
        )

        observations = [
            item for item in learning["observations"]
            if item["source_id"] == source["source_id"]
        ]
        self.assertEqual(
            {item["feature_type"] for item in observations},
            {"artifact.content_structure", "artifact.document_text"},
        )
        self.assertNotIn(
            "system.definition_candidate",
            {item["feature_type"] for item in observations},
        )
        self.assertEqual(
            learning["summary"]["training_candidates"],
            0,
        )
        for observation in observations:
            value = observation["value"]
            self.assertEqual(
                value["conversation_recovery"]["canonical_source_label"],
                "Growth_Repair_Conversation_Supplement_2026-09-27",
            )
            self.assertFalse(
                value["original_standalone_artifact_claimed"]
            )
            self.assertEqual(value["conversation_recovery"], recovery)
        literal = next(item["value"] for item in observations
                       if item["feature_type"] == "artifact.document_text")
        self.assertEqual(literal["text"],
                         job["artifacts"][0]["metadata"]["content_analysis"]["document_candidate"]["text"])
        self.assertFalse(literal["authoritative"])
        self.assertTrue(literal["owner_review_required"])
        structure = next(
            item for item in observations
            if item["feature_type"] == "artifact.content_structure"
        )
        self.assertFalse(
            structure["value"]["training_candidate_eligible"]
        )
        self.assertFalse(
            structure["value"]["system_definition_candidate"]
        )
        self.assertTrue(
            structure["value"][
                "system_definition_suppressed_by_recovery_provenance"
            ]
        )

        world = server_runtime.cognitive.integrated.WORLD_STORE.state()
        world_artifact = next(
            item for item in world["entities"]
            if item["entity_id"] == "ingest-artifact:" + artifact_id
        )
        self.assertEqual(
            world_artifact["state"]["conversation_recovery"][
                "source_identity_applies_to"
            ],
            "supplement_bytes_only",
        )
        self.assertFalse(
            world_artifact["state"][
                "original_standalone_artifact_claimed"
            ]
        )
        self.assertEqual(world_artifact["state"]["conversation_recovery"], recovery)


if __name__ == "__main__":
    unittest.main()
