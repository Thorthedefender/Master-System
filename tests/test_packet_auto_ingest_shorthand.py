"""CAP-010 exact source intake regression fixtures; no GitHub Actions."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.system.msc_packet_auto_ingest_shorthand import (
    PacketAutoIngestShorthand, SCHEMA,
)


class Store:
    def __init__(self, db):
        self.db = db
        self.candidates = []

    def connect(self):
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        return con

    def get_relation(self, relation_id):
        if relation_id != "r1":
            raise KeyError(relation_id)
        return {"relation_id": relation_id}

    def list_ingest_candidates_for_job(self, job_id, *, status, limit):
        return self.candidates


class Projections:
    def __init__(self):
        self.result = None
        self.calls = []

    def artifact_state(self, artifact_id):
        self.calls.append(artifact_id)
        return self.result


class PacketIntakeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(str(Path(tmp.name) / "relational.sqlite"))
        self.projections = Projections()
        self.svc = PacketAutoIngestShorthand(self.store, self.projections)

    def call(self, **kwargs):
        args = dict(command="ingest packet", relation_id="r1",
                    request_id="req1", source_kind="exact_text",
                    confirmed=True, raw_text="Hello,\n spelling mistkae.\n")
        args.update(kwargs)
        return self.svc.execute(**args)

    def count(self):
        with self.store.connect() as c:
            return c.execute("SELECT COUNT(*) FROM cap010_packet_intakes").fetchone()[0]

    def fixture_artifact(self):
        digest = "a" * 64
        self.projections.result = {
            "core_projection_complete": True, "retired": False,
            "evidence": {"artifact_id": "a1", "job_id": "j1",
                         "domain": "relational", "sha256": digest},
        }
        self.store.candidates = [{
            "candidate_id": "c1", "artifact_id": "a1", "job_id": "j1",
            "artifact_sha256": digest, "status": "pending",
            "source_state": "active",
            "payload": {"domain": "relational", "owner_review_required": True},
        }]
        return dict(source_kind="captured_artifact", raw_text=None,
                    artifact_id="a1", job_id="j1")

    def test_text_is_archived_verbatim(self):
        result = self.call()
        self.assertEqual(result["schema"], SCHEMA)
        raw = "Hello,\n spelling mistkae.\n"
        self.assertEqual(result["content_sha256"],
                         hashlib.sha256(raw.encode("utf-8")).hexdigest())
        with self.store.connect() as c:
            stored = c.execute("SELECT raw_text FROM cap010_packet_intakes").fetchone()[0]
        self.assertEqual(stored, raw)
        self.assertNotIn("mistkae", str(result))

    def test_retry_has_same_intake_id(self):
        first = self.call()
        later = self.call()
        self.assertTrue(later["deduplicated"])
        self.assertEqual(first["intake_id"], later["intake_id"])
        self.assertEqual(self.count(), 1)

    def test_exact_duplicate_different_request_adds_zero_credit(self):
        first = self.call()
        second = self.call(request_id="req2")
        self.assertEqual(second["status"], "DUPLICATE_SOURCE_NO_NEW_CREDIT")
        self.assertEqual(first["intake_id"], second["intake_id"])
        self.assertFalse(second["new_evidence_credit_awarded"])
        self.assertEqual(self.count(), 1)

    def test_request_id_cannot_bind_changed_text(self):
        self.call()
        with self.assertRaisesRegex(ValueError, "request_id"):
            self.call(raw_text="altered")

    def test_distinct_text_is_separate_intake_not_evidence(self):
        self.call()
        result = self.call(raw_text="hello again", request_id="req2")
        self.assertEqual(self.count(), 2)
        self.assertFalse(result["native_event_ledger_written"])

    def test_captured_artifact_requires_matching_provenance(self):
        args = self.fixture_artifact()
        result = self.call(**args)
        self.assertEqual(result["candidate_id"], "c1")
        self.assertEqual(result["artifact_id"], "a1")
        self.assertTrue(result["upstream_artifact_core_provenance_verified"])
        self.assertEqual(self.projections.calls, ["a1"])

    def test_missing_core_projection_blocks_before_intake(self):
        args = self.fixture_artifact()
        self.projections.result["core_projection_complete"] = False
        with self.assertRaises(ValueError):
            self.call(**args)
        self.assertEqual(self.count(), 0)

    def test_retired_source_is_rejected(self):
        args = self.fixture_artifact()
        self.projections.result["retired"] = True
        with self.assertRaises(ValueError):
            self.call(**args)

    def test_cross_domain_source_is_rejected(self):
        args = self.fixture_artifact()
        self.projections.result["evidence"]["domain"] = "medical"
        with self.assertRaises(ValueError):
            self.call(**args)

    def test_job_id_mismatch_rejected(self):
        args = self.fixture_artifact()
        with self.assertRaises(ValueError):
            self.call(**{**args, "job_id": "another-job"})

    def test_hash_mismatch_and_review_policy_rejected(self):
        args = self.fixture_artifact()
        self.store.candidates[0]["artifact_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            self.call(**args)
        self.store.candidates[0]["artifact_sha256"] = "a" * 64
        self.store.candidates[0]["payload"]["owner_review_required"] = False
        with self.assertRaises(ValueError):
            self.call(**args)

    def test_approved_candidate_is_not_silently_reset(self):
        args = self.fixture_artifact()
        self.store.candidates[0]["status"] = "approved"
        with self.assertRaises(ValueError):
            self.call(**args)
        self.assertEqual(self.count(), 0)

    def test_literal_confirmation_required(self):
        for value in (False, None, 1, "true"):
            with self.subTest(value=value), self.assertRaises(PermissionError):
                self.call(confirmed=value)
        self.assertEqual(self.count(), 0)

    def test_invalid_text_and_mode_shapes(self):
        fixtures = (
            {"raw_text": ""},
            {"raw_text": None},
            {"raw_text": "a" * 65537},
            {"source_kind": "unsupported"},
            {"artifact_id": "a1"},
            {"source_kind": "captured_artifact", "raw_text": "body"},
            {"source_kind": "captured_artifact", "raw_text": None},
        )
        for kwargs in fixtures:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.call(**kwargs)
        self.assertEqual(self.count(), 0)

    def test_bad_command_does_not_store(self):
        for text in ("recalculate", "", None, "ingest through yesterday"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.call(command=text)
        self.assertEqual(self.count(), 0)

    def test_bad_relation_and_request_ids_are_rejected(self):
        for field in ("relation_id", "request_id"):
            for value in ("", None, "has space", " r1", "x" * 129):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.call(**{field: value})
        self.assertEqual(self.count(), 0)

    def test_nonexistent_relation_does_not_store_packet(self):
        with self.assertRaises(KeyError):
            self.call(relation_id="r2")
        self.assertEqual(self.count(), 0)

    def test_packet_has_no_unreviewed_downstream_side_effects(self):
        item = self.call()
        for key in ("native_decoder_executed", "native_event_ledger_written",
                    "cursor_advanced", "downstream_engine_executed",
                    "wall_or_consent_mutated", "person_channel_reply_target_verified"):
            self.assertFalse(item[key])
        self.assertTrue(item["owner_review_required"])
        self.assertFalse(item["relation_is_verified_actor_attribution"])

    def test_http_endpoint_uses_existing_relational_role_guard(self):
        source = Path("server_runtime.py").read_text(encoding="utf-8")
        start = source.index("    def _relational_post(")
        end = source.index("    def ", start + 8)
        body = source[start:end]
        self.assertIn("if not self._relational_mutation_allowed():", body)
        self.assertIn('if route == "/api/relational/ingest/packet/shorthand":', body)
        self.assertIn("PacketAutoIngestShorthand", source)
        self.assertIn("if set(body) not in (text_fields, artifact_fields):", body)


if __name__ == "__main__":
    unittest.main()
