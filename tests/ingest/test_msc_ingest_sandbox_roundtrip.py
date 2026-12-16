import hashlib
import json
from unittest.mock import patch
import importlib.util
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
SANDBOX_FILE = REPO_ROOT / "services" / "sandbox" / "msc_receipt_sandbox.py"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_auto import auto_resolve_job  # noqa: E402
from msc_ingest_delivery import IngestDelivery  # noqa: E402
from msc_ingest_review import IngestReview  # noqa: E402
from msc_ingest_store import IngestStore  # noqa: E402


class IngestSandboxRoundTripTests(unittest.TestCase):
    def configure_sandbox_contract(self,port,adapter):
        base=f"http://127.0.0.1:{port}"
        token="fixture-sandbox-token-"+"t"*32
        key="fixture-sandbox-signing-"+"s"*32
        env={"MSC_SANDBOX_HANDOFF_TOKEN":token,"MSC_SANDBOX_RECEIPT_KEY":key,
            "MSC_INGEST_DESTINATION_TOKEN_FIXTURE":token,"MSC_INGEST_RECEIPT_KEY_FIXTURE":key,
            "MSC_INGEST_HANDOFF_CONTRACTS":json.dumps({adapter:{
                "endpoint":base+"/ingest/"+adapter,"capability_url":base+"/api/sandbox/capability/"+adapter,
                "token_env":"MSC_INGEST_DESTINATION_TOKEN_FIXTURE","receipt_key_env":"MSC_INGEST_RECEIPT_KEY_FIXTURE",
                "allow_internal_http":True}})}
        for name,value in env.items():
            previous=os.environ.get(name)
            self.addCleanup(lambda n=name,v=previous: os.environ.pop(n,None) if v is None else os.environ.__setitem__(n,v))
            os.environ[name]=value

    def test_approved_growth_artifact_completes_real_http_receipt_round_trip(self):
        saved_growth = os.environ.get("MSC_INGEST_GROWTH_URL")
        saved_data = os.environ.get("MSC_SANDBOX_DATA_DIR")
        with tempfile.TemporaryDirectory(prefix="msc-sandbox-roundtrip-") as td:
            sandbox_data = Path(td) / "sandbox"
            sandbox_data.mkdir()
            os.environ["MSC_SANDBOX_DATA_DIR"] = str(sandbox_data)

            spec = importlib.util.spec_from_file_location("msc_receipt_sandbox_roundtrip", SANDBOX_FILE)
            sandbox = importlib.util.module_from_spec(spec)
            assert spec and spec.loader
            spec.loader.exec_module(sandbox)

            server = ThreadingHTTPServer(("127.0.0.1", 0), sandbox.Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            port = server.server_address[1]
            os.environ["MSC_INGEST_GROWTH_URL"] = f"http://127.0.0.1:{port}/ingest/growth-engine"
            self.configure_sandbox_contract(port,"growth-engine")

            try:
                root = Path(td) / "ingest"
                root.mkdir()
                raw = b'{"growth": true, "score": 9}'
                staged = root / "staged" / "growth.json"
                staged.parent.mkdir(parents=True)
                staged.write_bytes(raw)
                digest = hashlib.sha256(raw).hexdigest()

                store = IngestStore(root / "ingest.sqlite3")
                store.create_job(
                    job_id="ing_roundtrip",
                    source_name="growth-export.zip",
                    source_path="/drop/growth-export.zip",
                    source_sha256="a" * 64,
                    size_bytes=len(raw),
                    source_project="Project-X",
                )
                store.add_artifact(
                    {
                        "id": "art_roundtrip",
                        "job_id": "ing_roundtrip",
                        "relative_path": "people/alice/growth.json",
                        "sha256": digest,
                        "size_bytes": len(raw),
                        "media_type": "application/json",
                        "artifact_type": "growth_data",
                        "domain": "growth",
                        "person_ref": "alice",
                        "confidence": 0.98,
                        "proposed_route": "growth/alice",
                        "disposition": "AUTO_STAGE",
                        "status": "STAGED",
                        "staged_path": str(staged),
                        "reason": "roundtrip test",
                        "metadata": {},
                    }
                )
                store.finish_job(
                    "ing_roundtrip",
                    status="STAGED",
                    disposition="AUTO_STAGE",
                    summary={"authoritative_write_performed": False},
                )
                review = IngestReview(store)
                review.decide("art_roundtrip", action="approve", actor="roundtrip-test")
                envelope = review.ready_for_promotion()[0]

                delivery = IngestDelivery(store)
                result = delivery.dispatch(envelope)
                self.assertTrue(result["ok"])
                self.assertEqual(result["delivery"]["status"], "DELIVERED")
                receipt_id = result["delivery"]["receipt_id"]
                self.assertTrue(receipt_id.startswith("rcpt_"))

                receipts = sandbox.list_receipts()
                self.assertEqual(len(receipts), 1)
                self.assertEqual(receipts[0]["receipt_id"], receipt_id)
                self.assertEqual(receipts[0]["person_ref"], "alice")
                self.assertEqual(receipts[0]["content_sha256"], digest)
                self.assertEqual(receipts[0]["adapter_id"], "growth-engine")

                second = delivery.dispatch(envelope)
                self.assertTrue(second["deduplicated"])
                self.assertEqual(len(sandbox.list_receipts()), 1)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

        if saved_growth is None:
            os.environ.pop("MSC_INGEST_GROWTH_URL", None)
        else:
            os.environ["MSC_INGEST_GROWTH_URL"] = saved_growth
        if saved_data is None:
            os.environ.pop("MSC_SANDBOX_DATA_DIR", None)
        else:
            os.environ["MSC_SANDBOX_DATA_DIR"] = saved_data


    def test_learning_thor_project_scoped_knowledge_auto_delivers_without_primary_person(self):
        saved_knowledge = os.environ.get("MSC_INGEST_KNOWLEDGE_URL")
        saved_data = os.environ.get("MSC_SANDBOX_DATA_DIR")
        with tempfile.TemporaryDirectory(prefix="msc-lt-roundtrip-") as td:
            sandbox_data = Path(td) / "sandbox"
            sandbox_data.mkdir()
            os.environ["MSC_SANDBOX_DATA_DIR"] = str(sandbox_data)

            spec = importlib.util.spec_from_file_location(
                "msc_receipt_sandbox_lt_roundtrip",
                SANDBOX_FILE,
            )
            sandbox = importlib.util.module_from_spec(spec)
            assert spec and spec.loader
            spec.loader.exec_module(sandbox)

            server = ThreadingHTTPServer(("127.0.0.1", 0), sandbox.Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            port = server.server_address[1]
            os.environ["MSC_INGEST_KNOWLEDGE_URL"] = (
                f"http://127.0.0.1:{port}/ingest/knowledge-fabric"
            )
            self.configure_sandbox_contract(port,"knowledge-fabric")

            try:
                root = Path(td) / "ingest"
                root.mkdir()
                raw = b"fake-learning-thor-screenshot"
                staged = root / "staged" / "15621.jpg"
                staged.parent.mkdir(parents=True)
                staged.write_bytes(raw)
                digest = hashlib.sha256(raw).hexdigest()

                store = IngestStore(root / "ingest.sqlite3")
                store.create_job(
                    job_id="ing_lt_roundtrip",
                    source_name="MSC_Learning_Thor_Ingest.folder.zip",
                    source_path="/data/incoming/MSC_Learning_Thor_Ingest.folder.zip",
                    source_sha256="f" * 64,
                    size_bytes=len(raw),
                    source_project="Learning Thor",
                )
                store.add_artifact(
                    {
                        "id": "art_lt_screenshot",
                        "job_id": "ing_lt_roundtrip",
                        "relative_path": "raw_project/Source Screenshots/2026-09-15 Live/15621.jpg",
                        "sha256": digest,
                        "size_bytes": len(raw),
                        "media_type": "image/jpeg",
                        "artifact_type": "raw_evidence",
                        "domain": "knowledge",
                        "person_ref": None,
                        "confidence": 0.99,
                        "proposed_route": "knowledge/learning-thor/current/raw-screenshots",
                        "disposition": "AUTO_STAGE",
                        "status": "STAGED",
                        "staged_path": str(staged),
                        "reason": "trusted Learning Thor package manifest",
                        "metadata": {
                            "related_person_refs": ["Thor", "Els"],
                            "package": {
                                "trusted_package_manifest": True,
                                "project_scoped": True,
                                "related_person_refs": ["Thor", "Els"],
                                "artifact_class": "RAW_SCREENSHOT",
                            },
                        },
                    }
                )
                store.finish_job(
                    "ing_lt_roundtrip",
                    status="STAGED",
                    disposition="AUTO_STAGE",
                    summary={"authoritative_write_performed": False},
                )

                result = auto_resolve_job(store, "ing_lt_roundtrip")
                self.assertEqual(result["handoff"]["status"], "DELIVERED", result)
                self.assertEqual(result["approved"], ["art_lt_screenshot"])
                self.assertEqual(result["delivered"], ["art_lt_screenshot"])
                self.assertEqual(result["blocked"], [])

                job = store.get_job("ing_lt_roundtrip", include_artifacts=True)
                self.assertEqual(job["status"], "APPROVED")
                self.assertEqual(
                    job["summary"]["handoff"]["delivered_count"],
                    1,
                )

                receipts = sandbox.list_receipts()
                self.assertEqual(len(receipts), 1)
                self.assertEqual(receipts[0]["adapter_id"], "knowledge-fabric")
                self.assertIsNone(receipts[0]["person_ref"])
                self.assertEqual(receipts[0]["source_project"], "Learning Thor")
                self.assertEqual(receipts[0]["content_sha256"], digest)
                self.assertTrue(receipts[0]["receipt_id"].startswith("rcpt_"))
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

        if saved_knowledge is None:
            os.environ.pop("MSC_INGEST_KNOWLEDGE_URL", None)
        else:
            os.environ["MSC_INGEST_KNOWLEDGE_URL"] = saved_knowledge
        if saved_data is None:
            os.environ.pop("MSC_SANDBOX_DATA_DIR", None)
        else:
            os.environ["MSC_SANDBOX_DATA_DIR"] = saved_data


if __name__ == "__main__":
    unittest.main()
