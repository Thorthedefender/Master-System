import base64
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SANDBOX_DIR = REPO_ROOT / "services" / "sandbox"
_SANDBOX_TMP = tempfile.mkdtemp(prefix="msc-receipt-sandbox-test-")
os.environ["MSC_SANDBOX_DATA_DIR"] = _SANDBOX_TMP
sys.path.insert(0, str(SANDBOX_DIR))

import msc_receipt_sandbox as sandbox  # noqa: E402


def payload(adapter="growth-engine", domain="growth", route="growth/alice", person="alice"):
    raw = b'{"growth": 42}'
    digest = hashlib.sha256(raw).hexdigest()
    promotion = {
        "schema": "MSC-INGEST-PROMOTION-ENVELOPE-1.0",
        "mode": "HANDOFF_ONLY",
        "job_id": "ing_sandbox_test",
        "artifact_id": "art_sandbox_test",
        "source": {"name": "export.zip", "sha256": "a" * 64, "project": "Project-X"},
        "artifact": {
            "relative_path": "growth.json",
            "sha256": digest,
            "size_bytes": len(raw),
            "staged_path": "/data/staged/growth.json",
            "domain": domain,
            "artifact_type": "growth_data",
            "classification_person_ref": person,
            "classification_route": route,
            "confidence": 0.9,
        },
        "approval": {
            "decision_id": "dec_sandbox_test",
            "actor": "control-center",
            "approved_at": "2026-09-15T00:00:00Z",
            "effective_route": route,
            "effective_person_ref": person,
        },
        "authoritative_write_performed": False,
    }
    return {
        "schema": "MSC-INGEST-DELIVERY-1.0",
        "idempotency_key": "msc-ingest:dec_sandbox_test:art_sandbox_test",
        "adapter_id": adapter,
        "promotion": promotion,
        "content": {
            "encoding": "base64",
            "size_bytes": len(raw),
            "sha256": digest,
            "data": base64.b64encode(raw).decode("ascii"),
        },
    }


class ReceiptSandboxTests(unittest.TestCase):
    def setUp(self):
        with sandbox.connect() as c:
            c.execute("DELETE FROM receipts")

    def test_valid_delivery_returns_receipt_and_persists_metadata_only(self):
        result = sandbox.accept_delivery(payload(), "growth-engine")
        self.assertTrue(result["ok"])
        self.assertFalse(result["authoritative_write_performed"])
        self.assertTrue(result["receipt_id"].startswith("rcpt_"))

        rows = sandbox.list_receipts()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["adapter_id"], "growth-engine")
        self.assertEqual(rows[0]["person_ref"], "alice")
        self.assertEqual(rows[0]["route"], "growth/alice")
        self.assertNotIn("data", rows[0])

    def test_receipt_can_be_resolved_by_receipt_id_for_drill_down(self):
        result = sandbox.accept_delivery(payload(), "growth-engine")
        receipt = sandbox.get_receipt(result["receipt_id"])
        self.assertIsNotNone(receipt)
        self.assertEqual(receipt["receipt_id"], result["receipt_id"])
        self.assertEqual(receipt["artifact_id"], "art_sandbox_test")
        self.assertEqual(receipt["job_id"], "ing_sandbox_test")
        self.assertEqual(receipt["person_ref"], "alice")
        self.assertIsNone(sandbox.get_receipt("rcpt_missing"))

    def test_same_key_changed_payload_is_rejected(self):
        original=payload()
        receipt=sandbox.accept_delivery(original,"growth-engine")
        altered=payload()
        altered["promotion"]["source"]={"name":"changed"}
        with self.assertRaisesRegex(ValueError,"idempotency_payload_checksum_conflict"):
            sandbox.accept_delivery(altered,"growth-engine")
        found=sandbox.lookup_operation(receipt["idempotency_key"],receipt["payload_sha256"])
        self.assertEqual(found["receipt_id"],receipt["receipt_id"])
        self.assertEqual(found["status"],"delivered")

    def test_repeated_idempotency_key_returns_same_receipt(self):
        first = sandbox.accept_delivery(payload(), "growth-engine")
        second = sandbox.accept_delivery(payload(), "growth-engine")
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(len(sandbox.list_receipts()), 1)

    def test_hash_tamper_fails_closed(self):
        item = payload()
        item["content"]["sha256"] = "f" * 64
        with self.assertRaises(ValueError):
            sandbox.accept_delivery(item, "growth-engine")
        self.assertEqual(sandbox.list_receipts(), [])

    def test_project_scoped_knowledge_can_handoff_without_fake_primary_person(self):
        item = payload(
            adapter="knowledge-fabric",
            domain="knowledge",
            route="knowledge/learning-thor/current/raw-screenshots",
            person=None,
        )
        item["promotion"]["artifact"]["metadata"] = {
            "related_person_refs": ["Thor", "Els"],
            "package": {
                "project_scoped": True,
                "trusted_package_manifest": True,
            },
        }
        result = sandbox.accept_delivery(item, "knowledge-fabric")
        self.assertTrue(result["ok"])
        rows = sandbox.list_receipts()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["adapter_id"], "knowledge-fabric")
        self.assertIsNone(rows[0]["person_ref"])

    def test_unscoped_knowledge_without_person_or_project_provenance_fails_closed(self):
        item = payload(
            adapter="knowledge-fabric",
            domain="knowledge",
            route="knowledge/unassigned",
            person=None,
        )
        with self.assertRaisesRegex(ValueError, "project-scoped related-person provenance"):
            sandbox.accept_delivery(item, "knowledge-fabric")
        self.assertEqual(sandbox.list_receipts(), [])

    def test_native_domain_candidate_destinations_are_supported(self):
        for adapter, domain in (
            ("financial-candidate-registry", "financial"),
            ("medical-candidate-registry", "medical"),
            ("calendar-candidate-registry", "calendar"),
            ("relational-candidate-registry", "relational"),
        ):
            with self.subTest(domain=domain):
                item = payload(
                    adapter=adapter,
                    domain=domain,
                    route=f"{domain}/candidates/alice",
                    person="alice",
                )
                item["idempotency_key"] = f"msc-ingest:{domain}:candidate"
                item["promotion"]["artifact_id"] = f"art-{domain}"
                item["promotion"]["approval"]["decision_id"] = f"dec-{domain}"
                result = sandbox.accept_delivery(item, adapter)
                self.assertTrue(result["ok"])
                self.assertFalse(result["authoritative_write_performed"])

    def test_native_domain_candidate_adapter_rejects_authoritative_route(self):
        item = payload(
            adapter="financial-candidate-registry",
            domain="financial",
            route="financial/transactions/alice",
            person="alice",
        )
        with self.assertRaisesRegex(ValueError, "candidate routes only"):
            sandbox.accept_delivery(item, "financial-candidate-registry")

    def test_calibration_destination_stays_candidate_only(self):
        item = payload(
            adapter="calibration-candidate-registry",
            domain="calibration",
            route="calibration/controlling/alice",
            person="alice",
        )
        with self.assertRaises(ValueError):
            sandbox.accept_delivery(item, "calibration-candidate-registry")
        self.assertEqual(sandbox.list_receipts(), [])


if __name__ == "__main__":
    unittest.main()
