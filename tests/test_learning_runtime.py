import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import server_runtime
from services.learning.msc_learning_store import LearningFabricStore


class LearningRuntimeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_store = server_runtime.LEARNING_STORE
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    def setUp(self):
        server_runtime.LEARNING_STORE = LearningFabricStore(
            Path(self.temp.name) / f"{self._testMethodName}.sqlite3"
        )

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        server_runtime.LEARNING_STORE = cls.original_store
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

        status, context = self.request("GET", "/api/learning/context?person_id=person-runtime")
        self.assertEqual(status, 200)
        self.assertEqual(context["count"], 1)
        self.assertEqual(context["items"][0]["source_ref"], "art-runtime")

        status, state = self.request("GET", "/api/learning/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["schema"], "MSC-LEARNING-FABRIC-1.0")
        self.assertEqual(state["summary"]["sources"], 1)
        self.assertEqual(state["summary"]["approved"], 1)

    def test_data_readiness_separates_active_and_superseded_learning_sources(self):
        server_runtime.LEARNING_STORE.register_source(
            source_kind="ingest_artifact",
            source_ref="art-retired",
            modality="image",
            content_sha256="e" * 64,
            status="superseded",
        )
        server_runtime.LEARNING_STORE.register_source(
            source_kind="ingest_artifact",
            source_ref="art-active",
            modality="text",
            content_sha256="f" * 64,
            status="registered",
        )
        with patch.object(server_runtime, "_json_get", return_value=(503, {})):
            readiness = server_runtime.data_readiness()
        learning = readiness["learning"]
        self.assertEqual(learning["sources_total"], 2)
        self.assertEqual(learning["sources_active"], 1)
        self.assertEqual(learning["sources_superseded"], 1)
        self.assertTrue(learning["retrieval_requires_active_source"])

    def test_learning_bootstrap_sync_retries_until_ingest_is_available(self):
        stop = threading.Event()
        with patch.object(
            server_runtime,
            "learning_sync_ingest",
            side_effect=[
                {"ok": False, "error": "ingest_inventory_unavailable"},
                {
                    "ok": True,
                    "jobs_seen": 2,
                    "jobs_inspected": 2,
                    "sources_registered": 4,
                    "errors": [],
                },
            ],
        ) as sync:
            result = server_runtime._learning_bootstrap_sync(
                stop,
                attempts=3,
                delay_seconds=0.01,
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["attempt"], 2)
        self.assertEqual(result["sources_registered"], 4)
        self.assertEqual(sync.call_count, 2)

    def test_completed_async_scan_task_becomes_learning_capture_payload(self):
        route = "/api/ingest/scan-tasks/scan_0123456789abcdef"
        self.assertTrue(server_runtime._learning_capture_route(route))
        pending = server_runtime._learning_capture_payload(
            route,
            {"task": {"status": "running", "result": None}},
        )
        self.assertIsNone(pending)

        result = {
            "ok": True,
            "processed": [
                {"source": "learning-thor.zip", "job_id": "ing-example"},
            ],
            "errors": [],
        }
        completed = server_runtime._learning_capture_payload(
            route,
            {"task": {"status": "completed", "result": result}},
        )
        self.assertEqual(completed, ("/api/ingest/scan", result))

    def test_direct_ingest_job_response_routes_include_folder_finalize(self):
        self.assertTrue(server_runtime._ingest_job_response_route("/api/ingest/upload"))
        self.assertTrue(
            server_runtime._ingest_job_response_route(
                "/api/ingest/folder-batches/fld_0123456789abcdef0123456789abcdef/finalize"
            )
        )
        self.assertFalse(server_runtime._ingest_job_response_route("/api/ingest/scan"))
        self.assertFalse(
            server_runtime._ingest_job_response_route(
                "/api/ingest/folder-batches/fld_0123456789abcdef0123456789abcdef/start"
            )
        )

    def test_folder_batch_finalize_is_captured_into_learning(self):
        self.assertTrue(server_runtime._learning_capture_route("/api/ingest/upload"))
        self.assertTrue(server_runtime._learning_capture_route("/api/ingest/scan"))
        self.assertTrue(
            server_runtime._learning_capture_route(
                "/api/ingest/folder-batches/fld_0123456789abcdef0123456789abcdef/finalize"
            )
        )
        self.assertFalse(
            server_runtime._learning_capture_route(
                "/api/ingest/folder-batches/fld_0123456789abcdef0123456789abcdef/start"
            )
        )
        self.assertFalse(
            server_runtime._learning_capture_route(
                "/api/ingest/folder-batches/fld_0123456789abcdef0123456789abcdef/abort"
            )
        )

    def test_trusted_ingest_retires_same_sha_learning_source(self):
        stale_job = {
            "id": "ing-stale",
            "artifacts": [{
                "id": "art-stale",
                "relative_path": "15621.jpg",
                "sha256": "d" * 64,
                "media_type": "image/jpeg",
                "domain": "multimodal",
                "artifact_type": "image_media",
                "person_ref": None,
                "confidence": 0.95,
                "status": "STAGED",
                "disposition": "REVIEW_REQUIRED",
                "proposed_route": "multimodal/unassigned",
                "metadata": {
                    "multimodal": {
                        "modality": "image",
                        "media_type": "image/jpeg",
                        "extraction": {"status": "metadata_only", "model_required": True},
                        "layers": {},
                    }
                },
            }],
        }
        server_runtime._learning_register_job(stale_job)
        stale_source = next(
            source for source in server_runtime.LEARNING_STORE.state()["sources"]
            if source["source_ref"] == "art-stale"
        )
        observation = server_runtime.LEARNING_STORE.add_observation(
            source_id=stale_source["source_id"],
            feature_type="image.example",
            value={"candidate": True},
            confidence=0.8,
            derivation_type="extracted",
            extractor="test-image-model",
        )
        server_runtime.LEARNING_STORE.review_observation(
            observation["observation_id"], "approved", "owner-admin"
        )
        self.assertEqual(server_runtime.LEARNING_STORE.context()["count"], 1)

        trusted_job = {
            "id": "ing-trusted",
            "artifacts": [{
                "id": "art-trusted",
                "relative_path": "MSC_Learning_Thor_Ingest/raw_project/Source Screenshots/2026-09-15 Live/15621.jpg",
                "sha256": "d" * 64,
                "media_type": "image/jpeg",
                "domain": "knowledge",
                "artifact_type": "raw_evidence",
                "person_ref": None,
                "confidence": 0.99,
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "proposed_route": "knowledge/learning-thor/current/raw-screenshots",
                "metadata": {
                    "multimodal": {
                        "modality": "image",
                        "media_type": "image/jpeg",
                        "extraction": {"status": "metadata_only", "model_required": True},
                        "layers": {},
                    },
                    "related_person_refs": ["Thor", "Els"],
                    "package": {
                        "trusted_package_manifest": True,
                        "package_version": "MSC-LT-INGEST-1.0",
                        "artifact_class": "RAW_SCREENSHOT",
                        "related_person_refs": ["Thor", "Els"],
                    },
                },
            }],
        }
        server_runtime._learning_register_job(trusted_job)
        state = server_runtime.LEARNING_STORE.state()
        by_ref = {source["source_ref"]: source for source in state["sources"]}
        self.assertEqual(by_ref["art-stale"]["status"], "superseded")
        self.assertEqual(by_ref["art-trusted"]["status"], "registered")
        self.assertEqual(state["summary"]["sources_registered"], 1)
        self.assertEqual(state["summary"]["sources_superseded"], 1)
        self.assertEqual(server_runtime.LEARNING_STORE.context()["count"], 0)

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
        self.assertEqual(captured["metadata"]["identity_link_status"], "unverified")


if __name__ == "__main__":
    unittest.main()
