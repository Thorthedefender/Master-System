import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestReviewApiTests(unittest.TestCase):
    def test_http_reroute_approve_and_ready_envelope(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-api-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": str(INGEST_DIR),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                    "MSC_INGEST_SCAN_SECONDS": "999",
                }
            )

            script = textwrap.dedent(
                r'''
                import hashlib
                import json
                import threading
                import urllib.request

                from PIL import Image

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                runtime.STORE.create_job(
                    job_id="ing_api_test",
                    source_name="project-export.zip",
                    source_path="/drop/project-export.zip",
                    source_sha256="c" * 64,
                    size_bytes=2048,
                    source_project="Project-Y",
                )
                runtime.STORE.add_artifact(
                    {
                        "id": "art_api_growth",
                        "job_id": "ing_api_test",
                        "relative_path": "growth/alice.json",
                        "sha256": "d" * 64,
                        "size_bytes": 256,
                        "media_type": "application/json",
                        "artifact_type": "growth_data",
                        "domain": "growth",
                        "person_ref": "alice",
                        "confidence": 0.80,
                        "proposed_route": "people/alice/growth/alice.json",
                        "disposition": "REVIEW_REQUIRED",
                        "status": "STAGED",
                        "staged_path": "/data/staged/ing_api_test/routes/people/alice/growth/alice.json",
                        "reason": "test fixture",
                        "metadata": {},
                    }
                )
                runtime.STORE.finish_job(
                    "ing_api_test",
                    status="STAGED",
                    disposition="REVIEW_REQUIRED",
                    summary={"authoritative_write_performed": False},
                )

                image_path = runtime.STAGE_DIR / "ing_api_image" / "routes" / "multimodal" / "unassigned" / "photo.jpg"
                image_path.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (800, 600), (40, 80, 120)).save(image_path, format="JPEG")
                image_sha = hashlib.sha256(image_path.read_bytes()).hexdigest()
                runtime.STORE.create_job(
                    job_id="ing_api_image",
                    source_name="photo.jpg",
                    source_path="/drop/photo.jpg",
                    source_sha256="e" * 64,
                    size_bytes=image_path.stat().st_size,
                    source_project="Photo-Test",
                )
                runtime.STORE.add_artifact(
                    {
                        "id": "art_api_image",
                        "job_id": "ing_api_image",
                        "relative_path": "photo.jpg",
                        "sha256": image_sha,
                        "size_bytes": image_path.stat().st_size,
                        "media_type": "image/jpeg",
                        "artifact_type": "image_media",
                        "domain": "multimodal",
                        "person_ref": None,
                        "confidence": 0.95,
                        "proposed_route": "multimodal/unassigned",
                        "disposition": "REVIEW_REQUIRED",
                        "status": "STAGED",
                        "staged_path": str(image_path),
                        "reason": "image media type detected",
                        "metadata": {"multimodal": {"modality": "image", "extraction": {"status": "metadata_only"}}},
                    }
                )
                shared_path = runtime.STAGE_DIR / "ing_api_image" / "routes" / "multimodal" / "unassigned" / "shared.jpg"
                Image.new("RGB", (640, 480), (120, 80, 40)).save(shared_path, format="JPEG")
                runtime.STORE.add_artifact(
                    {
                        "id": "art_api_shared",
                        "job_id": "ing_api_image",
                        "relative_path": "shared.jpg",
                        "sha256": hashlib.sha256(shared_path.read_bytes()).hexdigest(),
                        "size_bytes": shared_path.stat().st_size,
                        "media_type": "image/jpeg",
                        "artifact_type": "image_media",
                        "domain": "multimodal",
                        "person_ref": None,
                        "confidence": 0.95,
                        "proposed_route": "multimodal/unassigned",
                        "disposition": "REVIEW_REQUIRED",
                        "status": "STAGED",
                        "staged_path": str(shared_path),
                        "reason": "image media type detected",
                        "metadata": {"multimodal": {"modality": "image", "extraction": {"status": "metadata_only"}}},
                    }
                )
                runtime.STORE.finish_job(
                    "ing_api_image",
                    status="STAGED",
                    disposition="REVIEW_REQUIRED",
                    summary={"authoritative_write_performed": False},
                )

                server = runtime.ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                def post(path, payload):
                    req = urllib.request.Request(
                        base + path,
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=3) as response:
                        return json.load(response)

                def get(path):
                    with urllib.request.urlopen(base + path, timeout=3) as response:
                        return json.load(response)

                def get_raw(path):
                    with urllib.request.urlopen(base + path, timeout=3) as response:
                        return response.status, response.headers.get("Content-Type"), response.read()

                try:
                    reroute = post(
                        "/api/ingest/artifacts/art_api_growth/decision",
                        {
                            "action": "reroute",
                            "route": "people/alice/growth/imported/alice.json",
                            "actor": "control-center-test",
                        },
                    )
                    assert reroute["ok"], reroute
                    assert reroute["artifact"]["status"] == "STAGED", reroute
                    assert reroute["artifact"]["effective_route"].endswith("imported/alice.json")

                    approved = post(
                        "/api/ingest/artifacts/art_api_growth/approve",
                        {"actor": "control-center-test", "note": "looks correct"},
                    )
                    assert approved["ok"], approved
                    assert approved["artifact"]["status"] == "APPROVED", approved

                    ready = get("/api/ingest/ready")
                    assert ready["ok"], ready
                    assert ready["authoritative_writes"] is False, ready
                    assert len(ready["envelopes"]) == 1, ready
                    envelope = ready["envelopes"][0]
                    assert envelope["artifact_id"] == "art_api_growth", envelope
                    assert envelope["approval"]["effective_person_ref"] == "alice", envelope
                    assert envelope["authoritative_write_performed"] is False, envelope

                    detail = get("/api/ingest/artifacts/art_api_growth")
                    assert len(detail["artifact"]["latest_decision"]["decision_id"]) > 10

                    queue = get("/api/ingest/review-queue?modality=image")
                    assert queue["count"] == 2, queue
                    assert {x["id"] for x in queue["artifacts"]} == {"art_api_image", "art_api_shared"}, queue

                    preview_status, preview_type, preview_bytes = get_raw("/api/ingest/artifacts/art_api_image/preview?max=240")
                    assert preview_status == 200
                    assert preview_type == "image/jpeg"
                    assert len(preview_bytes) > 100

                    batch = post(
                        "/api/ingest/review/batch",
                        {
                            "action": "approve",
                            "artifact_ids": ["art_api_image"],
                            "person_ref": "bob",
                            "actor": "control-center-test",
                        },
                    )
                    assert batch["ok"], batch
                    assert batch["succeeded"] == 1, batch
                    image_detail = get("/api/ingest/artifacts/art_api_image")
                    assert image_detail["artifact"]["status"] == "APPROVED", image_detail
                    assert image_detail["artifact"]["effective_person_ref"] == "bob", image_detail
                    assert image_detail["artifact"]["effective_route"].startswith("people/bob/media/"), image_detail

                    archived = post(
                        "/api/ingest/review/batch",
                        {
                            "action": "archive",
                            "artifact_ids": ["art_api_shared"],
                            "actor": "control-center-test",
                        },
                    )
                    assert archived["ok"], archived
                    shared_detail = get("/api/ingest/artifacts/art_api_shared")
                    assert shared_detail["artifact"]["status"] == "APPROVED", shared_detail
                    assert shared_detail["artifact"]["effective_person_ref"] is None, shared_detail
                    assert shared_detail["artifact"]["effective_route"] == "archive/shared.jpg", shared_detail

                    queue_after = get("/api/ingest/review-queue?modality=image")
                    assert queue_after["count"] == 0, queue_after

                    print("MSC_INGEST_REVIEW_API_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
                '''
            )

            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertIn("MSC_INGEST_REVIEW_API_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
