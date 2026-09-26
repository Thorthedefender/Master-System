import hashlib
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_decoder import decode_image, reprocess_pending_decoders  # noqa: E402
from msc_ingest_store import IngestStore  # noqa: E402


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        if self.path == "/identity":
            body = json.dumps({
                "people": [
                    {"person_id": "Thor", "display_name": "Thor"},
                    {"person_id": "Els", "display_name": "Ellie"},
                ]
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path != "/decode":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length).decode())
        assert request["schema"] == "MSC-INGEST-DECODER-REQUEST-1.0"
        assert request["protocol"]["order"][0] == "visible_source_content"
        body = json.dumps({
            "ok": True,
            "status": "completed",
            "confidence": 0.97,
            "primary_person": "Ellie",
            "related_people": ["Thor", "Ellie"],
            "channel": {"name": "The Squad", "type": "private_group"},
            "observations": [
                {
                    "feature_type": "telegram.delivery_state",
                    "value": {"state": "seen"},
                    "confidence": 0.99,
                    "derivation_type": "observed",
                }
            ],
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class DecoderTests(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in (
            "MSC_INGEST_DECODER_URL",
            "MSC_INGEST_IDENTITY_URL",
            "MSC_INGEST_DECODER_MAX_BYTES",
        )}

    def tearDown(self):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_unconfigured_provider_keeps_semantics_pending_without_blocking_archive(self):
        os.environ.pop("MSC_INGEST_DECODER_URL", None)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "image.jpg"
            raw = b"fake-image"
            path.write_bytes(raw)
            result = decode_image(
                path,
                artifact_id="art-1",
                relative_path="image.jpg",
                sha256=hashlib.sha256(raw).hexdigest(),
                media_type="image/jpeg",
            )
        self.assertEqual(result["status"], "pending_decoder")
        self.assertFalse(result["provider_configured"])
        self.assertFalse(result["authoritative_write_performed"] if "authoritative_write_performed" in result else False)

    def test_provider_output_resolves_only_against_authoritative_identity_roster(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            os.environ["MSC_INGEST_DECODER_URL"] = base + "/decode"
            os.environ["MSC_INGEST_IDENTITY_URL"] = base + "/identity"
            with tempfile.TemporaryDirectory() as td:
                path = Path(td) / "image.jpg"
                raw = b"fake-image-two"
                path.write_bytes(raw)
                result = decode_image(
                    path,
                    artifact_id="art-2",
                    relative_path="15621.jpg",
                    sha256=hashlib.sha256(raw).hexdigest(),
                    media_type="image/jpeg",
                )
            self.assertEqual(result["status"], "decoded")
            self.assertEqual(result["primary_person_ref"], "Els")
            self.assertEqual(set(result["related_person_refs"]), {"Thor", "Els"})
            self.assertEqual(result["observations"][0]["feature_type"], "telegram.delivery_state")
            self.assertFalse(result["requires_review"])
        finally:
            server.shutdown()
            server.server_close()

    def test_pending_decoder_backlog_can_be_reprocessed_without_reupload(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            os.environ["MSC_INGEST_DECODER_URL"] = base + "/decode"
            os.environ["MSC_INGEST_IDENTITY_URL"] = base + "/identity"
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                raw = b"fake-image-three"
                staged = root / "staged.jpg"
                staged.write_bytes(raw)
                store = IngestStore(root / "ingest.sqlite3")
                store.create_job(
                    job_id="ing-1",
                    source_name="staged.jpg",
                    source_path=str(staged),
                    source_sha256="e" * 64,
                    size_bytes=len(raw),
                    source_project="Learning Thor",
                )
                store.add_artifact({
                    "id": "art-3",
                    "job_id": "ing-1",
                    "relative_path": "staged.jpg",
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "size_bytes": len(raw),
                    "media_type": "image/jpeg",
                    "artifact_type": "raw_screenshot",
                    "domain": "archive",
                    "person_ref": None,
                    "confidence": 0.9,
                    "proposed_route": "project/learning-thor/source-evidence",
                    "disposition": "AUTO_STAGE",
                    "status": "STAGED",
                    "staged_path": str(staged),
                    "reason": "test",
                    "metadata": {
                        "decoder": {"status": "pending_decoder"},
                        "corpus": {"project_ref": "learning-thor", "source_tier": "TIER_1"},
                    },
                })
                store.finish_job("ing-1", status="STAGED", disposition="AUTO_STAGE", summary={})
                result = reprocess_pending_decoders(store, limit=10)
                artifact = store.get_job("ing-1")["artifacts"][0]
            self.assertEqual(result["decoded"], 1)
            self.assertEqual(artifact["metadata"]["decoder"]["status"], "decoded")
            self.assertEqual(set(artifact["metadata"]["related_person_refs"]), {"Thor", "Els"})
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
