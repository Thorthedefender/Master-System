import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestArtifactPreviewTests(unittest.TestCase):
    def test_image_preview_is_limited_to_staging_root(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-preview-") as td:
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
                r"""
                import json
                import threading
                import urllib.error
                import urllib.request

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                staged = runtime.STAGE_DIR / "ing_preview" / "1.jpg"
                staged.parent.mkdir(parents=True, exist_ok=True)
                payload = b"\xff\xd8\xffpreview-bytes\xff\xd9"
                staged.write_bytes(payload)

                runtime.STORE.create_job(
                    job_id="ing_preview",
                    source_name="1.jpg",
                    source_path="/drop/1.jpg",
                    source_sha256="a" * 64,
                    size_bytes=len(payload),
                    source_project=None,
                )
                runtime.STORE.add_artifact(
                    {
                        "id": "art_preview",
                        "job_id": "ing_preview",
                        "relative_path": "1.jpg",
                        "sha256": "b" * 64,
                        "size_bytes": len(payload),
                        "media_type": "image/jpeg",
                        "artifact_type": "image_media",
                        "domain": "multimodal",
                        "person_ref": None,
                        "confidence": 0.95,
                        "proposed_route": "multimodal/unassigned",
                        "disposition": "REVIEW_REQUIRED",
                        "status": "STAGED",
                        "staged_path": str(staged),
                        "reason": "test preview",
                        "metadata": {"multimodal": {"modality": "image"}},
                    }
                )
                runtime.STORE.finish_job(
                    "ing_preview",
                    status="STAGED",
                    disposition="REVIEW_REQUIRED",
                    summary={"authoritative_write_performed": False},
                )

                server = runtime.ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                try:
                    with urllib.request.urlopen(base + "/api/ingest/artifacts/art_preview/preview", timeout=3) as response:
                        assert response.headers["Content-Type"] == "image/jpeg", response.headers
                        assert response.headers["Cache-Control"] == "no-store", response.headers
                        assert response.read() == payload

                    outside = runtime.DATA_DIR / "outside.jpg"
                    outside.write_bytes(payload)
                    with runtime.STORE.connect() as c:
                        c.execute("UPDATE artifacts SET staged_path=? WHERE id=?", (str(outside), "art_preview"))
                    try:
                        urllib.request.urlopen(base + "/api/ingest/artifacts/art_preview/preview", timeout=3)
                        raise AssertionError("unsafe preview path unexpectedly succeeded")
                    except urllib.error.HTTPError as exc:
                        assert exc.code == 403, exc.code

                    print("MSC_INGEST_ARTIFACT_PREVIEW_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
                """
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
            self.assertIn("MSC_INGEST_ARTIFACT_PREVIEW_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
