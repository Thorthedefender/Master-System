import copy
import hashlib
import hmac
import json
from unittest.mock import patch
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_delivery import IngestDelivery, select_adapter
from msc_ingest_handoff_contract import SCHEMA, RECEIPT_SCHEMA, identity
from msc_ingest_delivery_recovery import sha  # noqa: E402
from msc_ingest_review import IngestReview  # noqa: E402
from msc_ingest_store import IngestStore  # noqa: E402


class IngestDeliveryTests(unittest.TestCase):
    ENV_VARS = (
        "MSC_INGEST_PERSON_STORE_URL",
        "MSC_INGEST_GROWTH_URL",
        "MSC_INGEST_KNOWLEDGE_URL",
        "MSC_INGEST_CALIBRATION_CANDIDATE_URL",
        "MSC_INGEST_FINANCIAL_CANDIDATE_URL",
        "MSC_INGEST_MEDICAL_CANDIDATE_URL",
        "MSC_INGEST_CALENDAR_CANDIDATE_URL",
        "MSC_INGEST_RELATIONAL_CANDIDATE_URL",
        "MSC_INGEST_ARCHIVE_URL",
    )

    def setUp(self):
        self._saved = {key: os.environ.get(key) for key in (*self.ENV_VARS, "MSC_INGEST_HANDOFF_CONTRACTS", "MSC_INGEST_DESTINATION_TOKEN_FIXTURE", "MSC_INGEST_RECEIPT_KEY_FIXTURE")}
        for key in self.ENV_VARS:
            os.environ.pop(key, None)

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def configure_contract(self, adapter="growth-engine", endpoint="http://growth.internal/api/import"):
        os.environ["MSC_INGEST_DESTINATION_TOKEN_FIXTURE"]="fixture-token-"+"t"*32
        os.environ["MSC_INGEST_RECEIPT_KEY_FIXTURE"]="fixture-signing-"+"s"*32
        os.environ["MSC_INGEST_HANDOFF_CONTRACTS"]=json.dumps({adapter:{
            "endpoint":endpoint,"capability_url":endpoint+"/capability",
            "token_env":"MSC_INGEST_DESTINATION_TOKEN_FIXTURE",
            "receipt_key_env":"MSC_INGEST_RECEIPT_KEY_FIXTURE","allow_internal_http":True}})
        def capability(url,payload,timeout,*,method,headers):
            self.assertEqual(url,endpoint+"/capability")
            self.assertIsNone(payload)
            self.assertEqual(method,"GET")
            self.assertEqual(headers["Authorization"],"Bearer "+os.environ["MSC_INGEST_DESTINATION_TOKEN_FIXTURE"])
            return {"schema":SCHEMA,"adapter_id":adapter,"authenticated":True,"mode":"HANDOFF_ONLY",
                    "receipt_schema":RECEIPT_SCHEMA,"atomic_idempotency":True,"authoritative_write_permitted":False}
        patcher=patch("msc_ingest_delivery.request_json",side_effect=capability)
        patcher.start()
        self.addCleanup(patcher.stop)

    def signed_receipt(self,payload,receipt_id):
        result={"schema":RECEIPT_SCHEMA,"ok":True,"mode":"HANDOFF_ONLY","authoritative_write_performed":False,
                "receipt_id":receipt_id,**identity(payload,sha(payload))}
        result["receipt_signature"]=hmac.new(os.environ["MSC_INGEST_RECEIPT_KEY_FIXTURE"].encode(),
            json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),hashlib.sha256).hexdigest()
        return result

    def _ready_growth(self, root: Path):
        data = b'{"growth": true, "score": 3}'
        staged = root / "staged" / "growth.json"
        staged.parent.mkdir(parents=True)
        staged.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()

        store = IngestStore(root / "ingest.sqlite3")
        store.create_job(
            job_id="ing_delivery_test",
            source_name="growth-export.zip",
            source_path="/drop/growth-export.zip",
            source_sha256="a" * 64,
            size_bytes=1024,
            source_project="Project-X",
        )
        store.add_artifact(
            {
                "id": "art_growth",
                "job_id": "ing_delivery_test",
                "relative_path": "people/alice/growth.json",
                "sha256": digest,
                "size_bytes": len(data),
                "media_type": "application/json",
                "artifact_type": "growth_data",
                "domain": "growth",
                "person_ref": "alice",
                "confidence": 0.98,
                "proposed_route": "growth/alice",
                "disposition": "AUTO_STAGE",
                "status": "STAGED",
                "staged_path": str(staged),
                "reason": "test growth artifact",
                "metadata": {},
            }
        )
        store.finish_job(
            "ing_delivery_test",
            status="STAGED",
            disposition="AUTO_STAGE",
            summary={"authoritative_write_performed": False},
        )
        review = IngestReview(store)
        review.decide("art_growth", action="approve", actor="test")
        envelope = review.ready_for_promotion()[0]
        return store, review, envelope, staged

    def test_unconfigured_adapter_is_visible_but_blocked(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-delivery-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            delivery = IngestDelivery(store, transport=lambda *_: {})
            result = delivery.validate(envelope)
            self.assertFalse(result["ok"])
            self.assertFalse(result["configured"])
            self.assertEqual(result["validation"]["status"], "BLOCKED_NOT_CONFIGURED")
            self.assertEqual(result["adapter"]["adapter_id"], "growth-engine")

    def test_dispatch_requires_receipt_and_is_idempotent_after_success(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-delivery-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            os.environ["MSC_INGEST_GROWTH_URL"] = "http://growth.internal/api/import"
            self.configure_contract()
            calls = []

            def transport(url, payload, timeout):
                calls.append((url, payload, timeout))
                return self.signed_receipt(payload,"receipt-001")

            delivery = IngestDelivery(store, transport=transport)
            validated = delivery.validate(envelope)
            self.assertTrue(validated["ok"])
            self.assertEqual(validated["validation"]["status"], "VALIDATED")

            first = delivery.dispatch(envelope)
            self.assertTrue(first["ok"])
            self.assertFalse(first["deduplicated"])
            self.assertEqual(first["delivery"]["status"], "DELIVERED")
            self.assertEqual(first["delivery"]["receipt_id"], "receipt-001")
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1]["schema"], "MSC-INGEST-DELIVERY-1.0")
            self.assertEqual(calls[0][1]["adapter_id"], "growth-engine")
            self.assertEqual(calls[0][1]["content"]["sha256"], envelope["artifact"]["sha256"])

            second = delivery.dispatch(envelope)
            self.assertTrue(second["ok"])
            self.assertTrue(second["deduplicated"])
            self.assertEqual(len(calls), 1)

            events = store.list_events(job_id="ing_delivery_test")
            delivered = [x for x in events if x["event_type"] == "ARTIFACT_DELIVERED"]
            self.assertEqual(len(delivered), 1)

    def test_concurrent_dispatch_claim_prevents_duplicate_send(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-delivery-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            os.environ["MSC_INGEST_GROWTH_URL"] = "http://growth.internal/api/import"
            self.configure_contract()
            started = threading.Event()
            release = threading.Event()
            calls = []
            results = {}

            def transport(url, payload, timeout):
                calls.append((url, payload, timeout))
                started.set()
                if not release.wait(timeout=2):
                    raise TimeoutError("test transport release timed out")
                return self.signed_receipt(payload,"receipt-concurrent")

            first_delivery = IngestDelivery(store, transport=transport)
            second_delivery = IngestDelivery(store, transport=transport)

            def first_worker():
                results["first"] = first_delivery.dispatch(envelope)

            thread = threading.Thread(target=first_worker)
            thread.start()
            self.assertTrue(started.wait(timeout=2))

            second = second_delivery.dispatch(envelope)
            self.assertFalse(second["ok"])
            self.assertTrue(second["deferred"])
            self.assertTrue(second["retryable"])
            self.assertEqual(len(calls), 1)

            release.set()
            thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
            self.assertTrue(results["first"]["ok"])

            third = second_delivery.dispatch(envelope)
            self.assertTrue(third["ok"])
            self.assertTrue(third["deduplicated"])
            self.assertEqual(len(calls), 1)
            with store.connect() as c:
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM delivery_claims").fetchone()[0],
                    0,
                )

    def test_caller_modified_envelope_cannot_create_new_delivery_revision(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-delivery-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            os.environ["MSC_INGEST_GROWTH_URL"] = "http://growth.internal/api/import"
            self.configure_contract()
            calls = []

            def transport(url, payload, timeout):
                calls.append((url, payload, timeout))
                return self.signed_receipt(payload,f"receipt-{len(calls):03d}")

            delivery = IngestDelivery(store, transport=transport)
            first = delivery.dispatch(envelope)
            self.assertTrue(first["ok"])
            self.assertFalse(first["deduplicated"])
            self.assertEqual(len(calls), 1)

            revised = copy.deepcopy(envelope)
            revised["artifact"]["people"] = [
                {
                    "person_ref": "alice",
                    "relationship_role": "subject",
                    "confidence": 1.0,
                    "source": "owner_review",
                },
                {
                    "person_ref": "bob",
                    "relationship_role": "participant",
                    "confidence": 1.0,
                    "source": "owner_review",
                },
            ]
            revised["artifact"].setdefault("metadata", {})["related_person_refs"] = [
                "alice",
                "bob",
            ]

            self.assertFalse(delivery.is_delivered(revised))
            second = delivery.dispatch(revised)
            self.assertFalse(second["ok"])
            self.assertEqual(second["error"],"current_approval_envelope_changed")
            self.assertEqual(len(calls),1)
            self.assertTrue(delivery.dispatch(envelope)["deduplicated"])

    def test_success_without_receipt_is_recorded_as_failure(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-delivery-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            os.environ["MSC_INGEST_GROWTH_URL"] = "http://growth.internal/api/import"
            self.configure_contract()
            delivery = IngestDelivery(store, transport=lambda *_: {"ok": True})
            result = delivery.dispatch(envelope)
            self.assertFalse(result["ok"])
            self.assertEqual(result["delivery"]["status"], "FAILED")
            self.assertIn("receipt", result["error"])

    def test_staged_bytes_are_hash_checked_before_transport(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-delivery-") as td:
            store, _review, envelope, staged = self._ready_growth(Path(td))
            os.environ["MSC_INGEST_GROWTH_URL"] = "http://growth.internal/api/import"
            self.configure_contract()
            staged.write_bytes(b"changed after approval")
            calls = []
            delivery = IngestDelivery(store, transport=lambda *args: calls.append(args) or {"receipt_id": "x"})
            result = delivery.dispatch(envelope)
            self.assertFalse(result["ok"])
            self.assertIn(result["error"], {"source_size_mismatch", "source_checksum_mismatch"})
            self.assertEqual(calls, [])

    def test_runtime_registry_can_add_and_remap_adapter(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-adapter-registry-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            self.configure_contract("growth-v2","http://growth-v2.internal/import")
            delivery = IngestDelivery(store, transport=lambda url,payload,timeout: self.signed_receipt(payload,"registry-receipt"))
            builtins = {
                row["adapter_id"]: row
                for row in delivery.adapter_status()
            }
            self.assertIn("growth-engine", builtins)
            self.assertTrue(builtins["growth-engine"]["builtin"])

            # Move the growth mapping away from the built-in lane.
            growth = builtins["growth-engine"]
            delivery.upsert_adapter({
                "adapter_id": "growth-engine",
                "title": growth["title"],
                "endpoint": "",
                "domains": [],
                "route_prefixes": ["legacy-growth"],
                "description": growth["description"],
                "enabled": True,
            })
            custom = delivery.upsert_adapter({
                "adapter_id": "growth-v2",
                "title": "Growth Engine v2",
                "endpoint": "http://growth-v2.internal/import",
                "domains": ["growth"],
                "route_prefixes": ["growth"],
                "description": "Owner-added replacement growth lane.",
                "enabled": True,
            })
            self.assertTrue(custom["configured"])
            self.assertEqual(custom["endpoint_source"], "registry")

            selected = delivery.select_adapter(envelope)
            self.assertEqual(selected.adapter_id, "growth-v2")
            dispatched = delivery.dispatch(envelope)
            self.assertTrue(dispatched["ok"])
            self.assertEqual(
                dispatched["delivery"]["adapter_id"],
                "growth-v2",
            )

    def test_unconfigured_custom_adapter_error_names_the_adapter(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-adapter-registry-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            delivery = IngestDelivery(store)
            growth = next(
                row for row in delivery.adapter_status()
                if row["adapter_id"] == "growth-engine"
            )
            delivery.upsert_adapter({
                "adapter_id": "growth-engine",
                "title": growth["title"],
                "endpoint": "",
                "domains": [],
                "route_prefixes": ["legacy-growth"],
                "description": growth["description"],
                "enabled": True,
            })
            delivery.upsert_adapter({
                "adapter_id": "growth-v2",
                "title": "Growth Engine v2",
                "endpoint": "",
                "domains": ["growth"],
                "route_prefixes": ["growth"],
                "description": "Replacement lane awaiting endpoint configuration.",
                "enabled": True,
            })

            result = delivery.validate(envelope)
            self.assertFalse(result["ok"])
            self.assertEqual(
                result["validation"]["status"],
                "BLOCKED_NOT_CONFIGURED",
            )
            self.assertIn("growth-v2", result["problems"][0])
            self.assertIn("configured endpoint", result["problems"][0])

    def test_more_specific_runtime_route_mapping_overrides_broad_builtin(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-adapter-registry-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            delivery = IngestDelivery(store)
            delivery.upsert_adapter({
                "adapter_id": "growth-specialist",
                "title": "Growth Specialist",
                "endpoint": "http://growth-specialist.internal/import",
                "domains": [],
                "route_prefixes": ["growth/alice"],
                "description": "More-specific owner-managed growth lane.",
                "enabled": True,
            })
            selected = delivery.select_adapter(envelope)
            self.assertEqual(selected.adapter_id, "growth-specialist")

    def test_equal_specificity_runtime_route_mapping_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-adapter-registry-") as td:
            store, _review, envelope, _staged = self._ready_growth(Path(td))
            delivery = IngestDelivery(store)
            for adapter_id in ("growth-specialist-a", "growth-specialist-b"):
                delivery.upsert_adapter({
                    "adapter_id": adapter_id,
                    "title": adapter_id,
                    "endpoint": f"http://{adapter_id}.internal/import",
                    "domains": [],
                    "route_prefixes": ["growth/alice"],
                    "description": "Conflicting exact-specificity test lane.",
                    "enabled": True,
                })
            with self.assertRaisesRegex(ValueError, "equal specificity"):
                delivery.select_adapter(envelope)

    def test_registry_persists_across_delivery_instances(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-adapter-registry-") as td:
            root = Path(td)
            store, _review, envelope, _staged = self._ready_growth(root)
            first = IngestDelivery(store)
            first.upsert_adapter({
                "adapter_id": "relationship-engine",
                "title": "Relationship Engine",
                "endpoint": "http://relationship.internal/ingest",
                "domains": ["relationship"],
                "route_prefixes": ["relationship"],
                "description": "Specialist relationship handoff.",
                "enabled": True,
            })
            first.upsert_adapter({
                "adapter_id": "growth-engine",
                "title": "Growth Engine",
                "endpoint": "",
                "domains": [],
                "route_prefixes": ["legacy-growth"],
                "description": "Built-in lane remapped away from growth.",
                "enabled": True,
            })
            first.upsert_adapter({
                "adapter_id": "growth-v2",
                "title": "Growth Engine v2",
                "endpoint": "http://growth-v2.internal/import",
                "domains": ["growth"],
                "route_prefixes": ["growth"],
                "description": "Persisted replacement growth lane.",
                "enabled": True,
            })

            second = IngestDelivery(store)
            rows = {
                row["adapter_id"]: row
                for row in second.adapter_status()
            }
            self.assertIn("relationship-engine", rows)
            self.assertEqual(
                rows["relationship-engine"]["endpoint"],
                "http://relationship.internal/ingest",
            )
            self.assertEqual(
                second.select_adapter(envelope).adapter_id,
                "growth-v2",
            )
            self.assertEqual(
                rows["growth-engine"]["route_prefixes"],
                ["legacy-growth"],
            )

    def test_native_candidate_domains_have_builtin_adapters(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-adapter-registry-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            delivery = IngestDelivery(store)
            expected = {
                "financial": "financial-candidate-registry",
                "medical": "medical-candidate-registry",
                "calendar": "calendar-candidate-registry",
                "relational": "relational-candidate-registry",
            }
            rows = {row["adapter_id"]: row for row in delivery.adapter_status()}
            for domain, adapter_id in expected.items():
                with self.subTest(domain=domain):
                    self.assertIn(adapter_id, rows)
                    envelope = {
                        "schema": "MSC-INGEST-PROMOTION-ENVELOPE-1.0",
                        "mode": "HANDOFF_ONLY",
                        "job_id": "j",
                        "artifact_id": "a-" + domain,
                        "source": {
                            "name": "x",
                            "sha256": "a" * 64,
                            "project": None,
                        },
                        "artifact": {
                            "relative_path": domain + "/candidate.json",
                            "sha256": "b" * 64,
                            "size_bytes": 1,
                            "staged_path": "/tmp/x",
                            "domain": domain,
                            "artifact_type": domain + "_candidate",
                            "classification_person_ref": "alice",
                            "classification_route": domain + "/candidates/alice",
                            "confidence": 1.0,
                        },
                        "approval": {
                            "decision_id": "d",
                            "actor": "test",
                            "approved_at": "now",
                            "effective_route": domain + "/candidates/alice",
                            "effective_person_ref": "alice",
                        },
                        "authoritative_write_performed": False,
                    }
                    self.assertEqual(
                        delivery.select_adapter(envelope).adapter_id,
                        adapter_id,
                    )

    def test_calibration_exact_candidate_root_route_is_valid(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-adapter-registry-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            delivery = IngestDelivery(store)
            envelope = {
                "schema": "MSC-INGEST-PROMOTION-ENVELOPE-1.0",
                "mode": "HANDOFF_ONLY",
                "job_id": "j",
                "artifact_id": "a",
                "source": {"name": "x", "sha256": "a" * 64, "project": None},
                "artifact": {
                    "relative_path": "calibration/Telegram Decoder.md",
                    "sha256": "b" * 64,
                    "size_bytes": 1,
                    "staged_path": "/tmp/x",
                    "domain": "calibration",
                    "artifact_type": "calibration_candidate",
                    "classification_person_ref": None,
                    "classification_route": "calibration/candidates",
                    "confidence": 1.0,
                },
                "approval": {
                    "decision_id": "d",
                    "actor": "test",
                    "approved_at": "now",
                    "effective_route": "calibration/candidates",
                    "effective_person_ref": None,
                },
                "authoritative_write_performed": False,
            }
            selected = delivery.select_adapter(envelope)
            self.assertEqual(
                selected.adapter_id,
                "calibration-candidate-registry",
            )

    def test_calibration_cannot_escape_candidate_adapter_by_reroute(self):
        envelope = {
            "schema": "MSC-INGEST-PROMOTION-ENVELOPE-1.0",
            "mode": "HANDOFF_ONLY",
            "job_id": "j",
            "artifact_id": "a",
            "source": {"name": "x", "sha256": "a" * 64, "project": None},
            "artifact": {
                "relative_path": "calibration/new.json",
                "sha256": "b" * 64,
                "size_bytes": 1,
                "staged_path": "/tmp/x",
                "domain": "calibration",
                "artifact_type": "calibration_candidate",
                "classification_person_ref": "alice",
                "classification_route": "calibration/candidates/alice",
                "confidence": 1.0,
            },
            "approval": {
                "decision_id": "d",
                "actor": "test",
                "approved_at": "now",
                "effective_route": "growth/alice",
                "effective_person_ref": "alice",
            },
            "authoritative_write_performed": False,
        }
        with self.assertRaises(ValueError):
            select_adapter(envelope)


if __name__ == "__main__":
    unittest.main()
