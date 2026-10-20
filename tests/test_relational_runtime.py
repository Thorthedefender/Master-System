import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime
from services.identity.msc_identity_store import HumanIdentityStore
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class RelationalRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_relational = server_runtime.RELATIONAL_STORE
        cls.original_identity = server_runtime.IDENTITY_STORE
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        server_runtime.RELATIONAL_STORE = cls.original_relational
        server_runtime.IDENTITY_STORE = cls.original_identity
        cls.temp.cleanup()

    def setUp(self):
        root = Path(self.temp.name) / self._testMethodName
        root.mkdir(parents=True, exist_ok=True)
        server_runtime.RELATIONAL_STORE = RelationalCalibrationStore(
            root / "relational.sqlite3"
        )
        server_runtime.IDENTITY_STORE = HumanIdentityStore(root / "identity.sqlite3")
        server_runtime.IDENTITY_STORE.create_person(
            "Owner Example", "self", person_id="person-owner"
        )
        server_runtime.IDENTITY_STORE.create_person(
            "Other Example", "friend", person_id="person-other"
        )

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        raw = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if raw is not None else {}
        conn.request(method, path, body=raw, headers=headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8") or "{}")
        conn.close()
        return response.status, payload

    def create_relation(self):
        status, payload = self.request(
            "POST",
            "/api/relational/relations",
            {
                "person_a_id": "person-owner",
                "person_b_id": "person-other",
                "label": "Owner ↔ Other",
                "model_epoch": "epoch-runtime",
            },
        )
        self.assertEqual(status, 201, payload)
        return payload["relation"]

    def test_runtime_records_bitemporal_event_and_replays_without_reinference(self):
        relation = self.create_relation()
        status, event_payload = self.request(
            "POST",
            "/api/relational/events",
            {
                "relation_id": relation["relation_id"],
                "source_kind": "ingest_artifact",
                "source_ref": "art-runtime-rel-1",
                "source_revision_id": "sha-runtime-1",
                "evidence_unit_id": "message-runtime-1",
                "event_time": "2026-09-27T08:00:00-05:00",
                "available_to_engine_at": "2026-09-27T08:05:00-05:00",
                "source_tier": "tier1",
                "modality": "telegram_screenshot",
                "channel": "direct_dm",
                "actor_person_id": "person-other",
                "target_person_id": "person-owner",
                "summary": "Observed reply from direct source.",
                "coverage": {"reply_target_visible": True},
            },
        )
        self.assertEqual(status, 201, event_payload)
        event = event_payload["event"]
        self.assertEqual(
            event["available_to_engine_at"], "2026-09-27T08:05:00-05:00"
        )

        status, decision_payload = self.request(
            "POST",
            "/api/relational/decisions",
            {
                "relation_id": relation["relation_id"],
                "event_id": event["event_id"],
                "engine": "temporal",
                "decision_kind": "view_reply_timing",
                "decision": {"class": "direct_observed"},
                "confidence": 1.0,
                "source_tier": "tier1",
                "model_epoch": "epoch-runtime",
                "decision_schema": "MSC-TEMPORAL-VIEW-REPLY-1.0",
                "prestate": {
                    "timing_class": "unresolved",
                    "basis_event_id": event["event_id"],
                },
            },
        )
        self.assertEqual(status, 201, decision_payload)
        decision = decision_payload["decision"]
        self.assertTrue(decision["record_complete"])
        self.assertEqual(
            decision["source"]["event_id"],
            event["event_id"],
        )
        self.assertEqual(
            decision["decision_schema"],
            "MSC-TEMPORAL-VIEW-REPLY-1.0",
        )

        status, decision_state = self.request(
            "GET",
            "/api/relational/decisions?relation_id="
            + relation["relation_id"]
            + "&active_only=true",
        )
        self.assertEqual(status, 200, decision_state)
        self.assertEqual(len(decision_state["decisions"]), 1)
        self.assertEqual(
            decision_state["decisions"][0]["decision_id"],
            decision["decision_id"],
        )

        status, replay = self.request(
            "GET",
            "/api/relational/replay?relation_id=" + relation["relation_id"],
        )
        self.assertEqual(status, 200, replay)
        self.assertFalse(replay["reinference"])
        self.assertFalse(replay["recalibration"])
        self.assertEqual(len(replay["events"]), 1)
        self.assertEqual(len(replay["decisions"]), 1)
        self.assertEqual(replay["schema"], "MSC-HISTORIAN-REPLAY-1.0")
        self.assertTrue(replay["read_only"])
        self.assertFalse(replay["live_state_mutated"])
        self.assertEqual(len(replay["replay_fingerprint"]), 64)
        self.assertEqual(
            replay["version_manifest"]["decisions"][0]["decision_id"],
            decision["decision_id"],
        )

        status, bounded = self.request(
            "GET",
            "/api/relational/replay?relation_id="
            + relation["relation_id"]
            + "&knowledge_cutoff=2026-09-30T00:00:00Z",
        )
        self.assertEqual(status, 200, bounded)
        self.assertEqual(
            bounded["horizon"]["knowledge_cutoff"],
            "2026-09-30T00:00:00Z",
        )

    def test_reanalysis_endpoint_creates_versioned_owner_validated_decision(self):
        relation = self.create_relation()
        status, event_payload = self.request(
            "POST",
            "/api/relational/events",
            {
                "relation_id": relation["relation_id"],
                "source_kind": "learning_thor_interaction",
                "source_ref": "lt-runtime-reanalysis",
                "source_revision_id": "c" * 64,
                "evidence_unit_id": "lt-runtime-reanalysis-message",
                "event_time": "2026-09-27T08:00:00-05:00",
                "available_to_engine_at": "2026-09-27T08:05:00-05:00",
                "source_tier": "tier1",
                "modality": "text",
                "summary": "Runtime reanalysis source.",
            },
        )
        self.assertEqual(status, 201, event_payload)
        event = event_payload["event"]

        status, original_payload = self.request(
            "POST",
            "/api/relational/decisions",
            {
                "relation_id": relation["relation_id"],
                "event_id": event["event_id"],
                "engine": "temporal",
                "decision_kind": "runtime_reanalysis_fixture",
                "decision": {"class": "unresolved"},
                "confidence": 0.5,
                "source_tier": "tier1",
                "model_epoch": "runtime-model-1",
                "decision_schema": "MSC-RUNTIME-REANALYSIS-1.0",
                "prestate": {"state": "unknown"},
            },
        )
        self.assertEqual(status, 201, original_payload)
        original = original_payload["decision"]

        status, payload = self.request(
            "POST",
            "/api/relational/reanalysis",
            {
                "relation_id": relation["relation_id"],
                "prior_decision_id": original["decision_id"],
                "decision": {"class": "post_view"},
                "confidence": 0.95,
                "model_epoch": "runtime-model-2",
                "decision_schema": "MSC-RUNTIME-REANALYSIS-2.0",
                "rationale": "Owner-validated historical reinterpretation.",
                "validation": {
                    "validation_id": "runtime-reanalysis-validation",
                    "status": "approved",
                    "owner_engine": "temporal",
                    "validated_by": "owner-admin",
                },
            },
        )
        self.assertEqual(status, 201, payload)
        item = payload["reanalysis"]
        self.assertEqual(item["mode"], "reanalysis")
        self.assertEqual(
            item["new_decision"]["supersedes_decision_id"],
            original["decision_id"],
        )
        self.assertTrue(
            item["policy"]["replay_is_not_reanalysis"]
        )
        self.assertFalse(
            item["effects"]["live_state_auto_mutated"]
        )

    def test_user_correction_api_preserves_source_and_versions_decision(self):
        relation = self.create_relation()
        status, event_payload = self.request(
            "POST",
            "/api/relational/events",
            {
                "relation_id": relation["relation_id"],
                "source_kind": "learning_thor_interaction",
                "source_ref": "runtime-correction-original",
                "source_revision_id": "e" * 64,
                "evidence_unit_id": "runtime-correction-message",
                "event_time": "2026-09-27T08:00:00-05:00",
                "available_to_engine_at": "2026-09-27T08:05:00-05:00",
                "source_tier": "tier1",
                "modality": "text",
                "summary": "Original runtime correction source.",
            },
        )
        self.assertEqual(status, 201, event_payload)
        event = event_payload["event"]

        status, decision_payload = self.request(
            "POST",
            "/api/relational/decisions",
            {
                "relation_id": relation["relation_id"],
                "event_id": event["event_id"],
                "engine": "evidence",
                "decision_kind": "runtime_correction_fixture",
                "decision": {"value": "old"},
                "confidence": 0.5,
                "source_tier": "tier1",
                "model_epoch": "runtime-evidence-1",
                "decision_schema": "MSC-RUNTIME-CORRECTION-1.0",
                "prestate": {"value": "unknown"},
            },
        )
        self.assertEqual(status, 201, decision_payload)
        original = decision_payload["decision"]

        body = {
            "relation_id": relation["relation_id"],
            "claim": {
                "summary": "User supplied corrected interpretation.",
                "corrected_value": "new",
            },
            "source_ref": "runtime-user-correction-1",
            "source_revision_id": "correction-v1",
            "correction_time": "2026-09-28T12:00:00-05:00",
            "source_recheck": {
                "status": "verified",
                "checked_by": "owner-admin",
            },
            "idempotency_key": "runtime-correction-1",
            "target_event_id": event["event_id"],
            "target_decision_id": original["decision_id"],
            "replacement_decision": {"value": "new"},
            "replacement_confidence": 1.0,
            "owner_validation": {
                "status": "approved",
                "owner_engine": "evidence",
                "validation_id": "runtime-correction-validation",
                "validated_by": "owner-admin",
            },
        }
        status, payload = self.request(
            "POST",
            "/api/relational/corrections",
            body,
        )
        self.assertEqual(status, 201, payload)
        item = payload["correction"]
        self.assertFalse(item["effects"]["raw_source_mutated"])
        self.assertEqual(
            item["new_decision"]["supersedes_decision_id"],
            original["decision_id"],
        )

        status, duplicate = self.request(
            "POST",
            "/api/relational/corrections",
            body,
        )
        self.assertEqual(status, 201, duplicate)
        self.assertTrue(
            duplicate["correction"]["deduplicated"]
        )

        status, inventory = self.request(
            "GET",
            "/api/relational/corrections?relation_id="
            + relation["relation_id"],
        )
        self.assertEqual(status, 200, inventory)
        self.assertEqual(len(inventory["corrections"]), 1)
        self.assertEqual(
            inventory["corrections"][0]["target_decision_id"],
            original["decision_id"],
        )

    def test_exact_raw_text_endpoint_round_trips_verbatim_payload(self):
        relation = self.create_relation()
        status, event_payload = self.request(
            "POST",
            "/api/relational/events",
            {
                "relation_id": relation["relation_id"],
                "source_kind": "learning_thor_interaction",
                "source_ref": "runtime-raw-text",
                "source_revision_id": "f" * 64,
                "evidence_unit_id": "runtime-raw-text-message",
                "event_time": "2026-09-28T08:00:00-05:00",
                "available_to_engine_at": "2026-09-28T08:01:00-05:00",
                "source_tier": "tier1",
                "modality": "text",
                "summary": "Raw text endpoint fixture.",
            },
        )
        self.assertEqual(status, 201, event_payload)
        event = event_payload["event"]
        exact = "  teh exact txt\nline 2 — 😅  "
        server_runtime.RELATIONAL_STORE.record_text_evidence(
            relation_id=relation["relation_id"],
            event_id=event["event_id"],
            raw_text=exact,
            content_origin="runtime_test_fixture",
        )
        status, payload = self.request(
            "GET",
            "/api/relational/text-evidence?event_id="
            + event["event_id"],
        )
        self.assertEqual(status, 200, payload)
        item = payload["text_evidence"]
        self.assertEqual(item["raw_text"], exact)
        self.assertTrue(item["raw_text_hash_verified"])
        self.assertFalse(item["normalization_performed"])
        self.assertFalse(
            item["authority"]["presentation_may_rewrite_raw_text"]
        )

    def test_text_correction_sequence_endpoint_is_read_only_interpretation(self):
        relation = self.create_relation()
        event_ids = []
        for key, text_value in (
            ("runtime-typo", "A but"),
            ("runtime-correction", "Bit"),
        ):
            status, event_payload = self.request(
                "POST",
                "/api/relational/events",
                {
                    "relation_id": relation["relation_id"],
                    "source_kind": "learning_thor_interaction",
                    "source_ref": "runtime-text-correction",
                    "source_revision_id": "a" * 64,
                    "evidence_unit_id": key,
                    "event_time": "2026-09-22T08:13:00-05:00",
                    "available_to_engine_at": "2026-09-22T08:13:00-05:00",
                    "source_tier": "tier1",
                    "modality": "text",
                    "summary": key,
                },
            )
            self.assertEqual(status, 201, event_payload)
            event_id = event_payload["event"]["event_id"]
            event_ids.append(event_id)
            server_runtime.RELATIONAL_STORE.record_text_evidence(
                relation_id=relation["relation_id"],
                event_id=event_id,
                raw_text=text_value,
                content_origin="runtime_test_fixture",
            )
        server_runtime.RELATIONAL_STORE.record_text_correction_sequence(
            relation_id=relation["relation_id"],
            sequence_key="runtime-a-but-bit",
            original_event_id=event_ids[0],
            correction_event_id=event_ids[1],
            classification="likely_token_correction",
            interpretation_status="likely_unconfirmed",
            confidence=0.9,
            normalized_interpretation="A bit",
            normalization_schema=(
                "MSC-TEXT-CORRECTION-NORMALIZATION-1.0"
            ),
            target_span={
                "kind": "final_token",
                "original": "but",
                "replacement": "Bit",
                "edit_distance": 1,
            },
            basis={"adjacent_messages": True},
        )
        status, payload = self.request(
            "GET",
            "/api/relational/text-corrections?relation_id="
            + relation["relation_id"],
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(len(payload["text_corrections"]), 1)
        item = payload["text_corrections"][0]
        self.assertEqual(item["normalized_interpretation"], "A bit")
        self.assertTrue(item["authority"]["raw_messages_preserved"])
        self.assertFalse(item["authority"]["wall_state_auto_mutated"])

    def test_bitemporal_knowledge_view_endpoint_respects_availability(self):
        relation = self.create_relation()
        for payload in (
            {
                "source_ref": "known-source",
                "source_revision_id": "known-v1",
                "evidence_unit_id": "known-event",
                "event_time": "2026-09-27T08:00:00-05:00",
                "available_to_engine_at": "2026-09-27T08:05:00-05:00",
            },
            {
                "source_ref": "late-source",
                "source_revision_id": "late-v1",
                "evidence_unit_id": "late-event",
                "event_time": "2026-09-26T07:00:00-05:00",
                "available_to_engine_at": "2026-09-28T09:00:00-05:00",
            },
        ):
            status, body = self.request(
                "POST",
                "/api/relational/events",
                {
                    "relation_id": relation["relation_id"],
                    "source_kind": "ingest_artifact",
                    "source_tier": "tier1",
                    "modality": "message",
                    "summary": "Bitemporal endpoint fixture.",
                    **payload,
                },
            )
            self.assertEqual(status, 201, body)
            self.assertEqual(
                body["event"]["bitemporal_clock"]["status"],
                "valid",
            )

        status, view = self.request(
            "GET",
            "/api/relational/evidence-known-at?relation_id="
            + relation["relation_id"]
            + "&cutoff=2026-09-27T23:59:59Z",
        )
        self.assertEqual(status, 200, view)
        self.assertEqual(
            [item["evidence_unit_id"] for item in view["events"]],
            ["known-event"],
        )
        self.assertEqual(
            view["summary"]["excluded_available_after_cutoff"],
            1,
        )
        self.assertFalse(
            view["policy"][
                "late_recovered_evidence_rewrites_prior_knowledge"
            ]
        )

    def test_runtime_requires_canonical_people_for_relation(self):
        status, payload = self.request(
            "POST",
            "/api/relational/relations",
            {
                "person_a_id": "person-owner",
                "person_b_id": "person-missing",
            },
        )
        self.assertEqual(status, 404, payload)
        self.assertEqual(
            payload["error"], "relational_identity_or_entity_not_found"
        )

    def test_gate_and_evidence_hard_calibration_boundary(self):
        relation = self.create_relation()
        status, event_payload = self.request(
            "POST",
            "/api/relational/events",
            {
                "relation_id": relation["relation_id"],
                "source_kind": "manual",
                "source_ref": "boundary-source",
                "source_revision_id": "v1",
                "evidence_unit_id": "boundary-1",
                "event_time": "2026-09-27T09:00:00-05:00",
                "available_to_engine_at": "2026-09-27T09:00:00-05:00",
                "source_tier": "tier1",
                "modality": "owner_reviewed_source",
                "summary": "Explicit boundary source.",
            },
        )
        self.assertEqual(status, 201, event_payload)
        event_id = event_payload["event"]["event_id"]

        status, gate_payload = self.request(
            "POST",
            "/api/relational/gates",
            {
                "relation_id": relation["relation_id"],
                "gate_key": "physical_contact",
                "direction": "person-other->person-owner",
                "gate_type": "hard_boundary",
                "state": "closed",
                "consent_required": True,
                "source_event_id": event_id,
                "confidence": 1.0,
                "note": "Explicit boundary; numeric state cannot override.",
            },
        )
        self.assertEqual(status, 201, gate_payload)
        self.assertEqual(gate_payload["gate"]["state"], "closed")

        def snapshot(kind, value):
            status, payload = self.request(
                "POST",
                "/api/relational/snapshots",
                {
                    "relation_id": relation["relation_id"],
                    "snapshot_kind": kind,
                    "as_of_time": "2026-09-27T09:00:00-05:00",
                    "event_id": event_id,
                    "model_epoch": "epoch-runtime",
                    "coordinates": [
                        {
                            "node_key": "REL",
                            "coordinate_key": "formal_selection",
                            "value": value,
                            "live_value": value,
                            "confidence": 1.0,
                            "observability": "known",
                            "source_type": "explicit",
                        }
                    ],
                },
            )
            self.assertEqual(status, 201, payload)
            return payload["snapshot"]["snapshot_id"]

        pre = snapshot("pre_event", 0)
        post = snapshot("post_event", 1)

        status, denied = self.request(
            "POST",
            "/api/relational/calibrations",
            {
                "relation_id": relation["relation_id"],
                "event_id": event_id,
                "pre_snapshot_id": pre,
                "post_snapshot_id": post,
                "node_key": "REL",
                "coordinate_key": "formal_selection",
                "before": 0,
                "delta": 1,
                "after": 1,
                "confidence": 0.7,
                "rationale": "Warm interaction only.",
                "model_epoch": "epoch-runtime",
                "hard_evidence": False,
            },
        )
        self.assertEqual(status, 400, denied)
        self.assertEqual(denied["error"], "invalid_relational_request")

        status, allowed = self.request(
            "POST",
            "/api/relational/calibrations",
            {
                "relation_id": relation["relation_id"],
                "event_id": event_id,
                "pre_snapshot_id": pre,
                "post_snapshot_id": post,
                "node_key": "REL",
                "coordinate_key": "formal_selection",
                "before": 0,
                "delta": 1,
                "after": 1,
                "confidence": 1.0,
                "rationale": "Explicit evidence-hard source.",
                "model_epoch": "epoch-runtime",
                "hard_evidence": True,
            },
        )
        self.assertEqual(status, 201, allowed)
        self.assertTrue(allowed["calibration"]["hard_evidence"])

    def test_runtime_state_exposes_authority_invariants(self):
        relation = self.create_relation()
        status, payload = self.request(
            "GET",
            "/api/relational/state?relation_id=" + relation["relation_id"],
        )
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["invariants"]["raw_source_immutable"])
        self.assertTrue(payload["invariants"]["boundary_consent_owns_gates"])
        self.assertTrue(payload["invariants"]["calibration_owns_numeric_magnitude"])
        self.assertFalse(payload["invariants"]["dashboard_creates_evidence"])


if __name__ == "__main__":
    unittest.main()
