import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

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

    def test_ingest_supersession_retires_learning_source_and_outdates_observation(self):
        legacy_job = {
            "id": "ing-legacy",
            "artifacts": [{
                "id": "art-legacy",
                "relative_path": "legacy.jpg",
                "sha256": "d" * 64,
                "media_type": "image/jpeg",
                "domain": "multimodal",
                "artifact_type": "image_media",
                "person_ref": "person-runtime",
                "confidence": 0.95,
                "status": "STAGED",
                "disposition": "REVIEW_REQUIRED",
                "proposed_route": "multimodal/person-runtime",
                "metadata": {
                    "multimodal": {
                        "modality": "image",
                        "media_type": "image/jpeg",
                        "extraction": {
                            "status": "metadata_only",
                            "model_required": True,
                            "planned_features": ["visual_characteristics"],
                        },
                        "layers": {},
                    }
                },
            }],
        }
        self.assertEqual(server_runtime._learning_register_job(legacy_job), 1)
        state = server_runtime.LEARNING_STORE.state()
        legacy_source = next(x for x in state["sources"] if x["source_ref"] == "art-legacy")
        observation = server_runtime.LEARNING_STORE.add_observation(
            source_id=legacy_source["source_id"],
            feature_type="image.scene",
            value={"scene": "legacy"},
            confidence=0.91,
            derivation_type="extracted",
            extractor="test-model",
            review_state="approved",
        )
        self.assertEqual(
            server_runtime.LEARNING_STORE.context(person_id="person-runtime")["count"],
            1,
        )

        stats = {
            "sources_retired": 0,
            "sources_retirement_missing": 0,
            "observations_outdated": 0,
        }
        replacement_job = {
            "id": "ing-replacement",
            "summary": {
                "trusted_package_reconciliation": {
                    "trusted_package": True,
                    "superseded_artifact_ids": ["art-legacy"],
                }
            },
            "artifacts": [{
                "id": "art-replacement",
                "relative_path": "trusted.jpg",
                "sha256": "e" * 64,
                "media_type": "image/jpeg",
                "domain": "knowledge",
                "artifact_type": "raw_evidence",
                "person_ref": None,
                "confidence": 0.99,
                "status": "APPROVED",
                "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                "proposed_route": "knowledge/learning-thor/current/raw-screenshots",
                "metadata": {
                    "related_person_refs": ["Thor", "Els"],
                    "package": {
                        "trusted_package_manifest": True,
                        "project_scoped": True,
                        "related_person_refs": ["Thor", "Els"],
                    },
                    "multimodal": {
                        "modality": "image",
                        "media_type": "image/jpeg",
                        "extraction": {
                            "status": "metadata_only",
                            "model_required": True,
                            "planned_features": ["visual_characteristics"],
                        },
                        "layers": {},
                    },
                },
            }],
        }
        self.assertEqual(
            server_runtime._learning_register_job(replacement_job, stats=stats),
            1,
        )
        self.assertEqual(stats["sources_retired"], 1)
        self.assertEqual(stats["observations_outdated"], 1)

        state = server_runtime.LEARNING_STORE.state()
        legacy_source = next(x for x in state["sources"] if x["source_ref"] == "art-legacy")
        replacement_source = next(x for x in state["sources"] if x["source_ref"] == "art-replacement")
        self.assertEqual(legacy_source["status"], "superseded")
        self.assertEqual(replacement_source["status"], "registered")
        self.assertEqual(state["summary"]["sources_superseded"], 1)
        self.assertEqual(state["summary"]["outdated"], 1)

        updated = server_runtime.LEARNING_STORE.get_observation(observation["observation_id"])
        self.assertEqual(updated["review_state"], "outdated")
        self.assertEqual(updated["reviews"][0]["action"], "outdated")
        self.assertEqual(
            server_runtime.LEARNING_STORE.context(person_id="person-runtime")["count"],
            0,
        )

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
