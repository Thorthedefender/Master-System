import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestReanalysisApiTests(unittest.TestCase):
    def test_staged_reanalysis_updates_analysis_and_rejects_sha_drift(self):
        with tempfile.TemporaryDirectory(prefix="msc-reanalyze-api-") as td:
            root = Path(td)
            (root / "drop").mkdir()
            (root / "data").mkdir()
            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(root / "drop"),
                "MSC_INGEST_DATA_DIR": str(root / "data"),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_SCAN_SECONDS": "999",
            })
            script = textwrap.dedent(r"""
                import json
                import threading
                import urllib.error
                import urllib.request
                from pathlib import Path

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                source = runtime.DROP_DIR / "Learning Notes.md"
                source.write_text(
                    "# Learning notes\n"
                    "BehavioralSelection differs from FormalSelection.\n"
                    "password: should-not-survive\n",
                    encoding="utf-8",
                )
                result = runtime.process_source(source, assume_settled=True)
                job = runtime.STORE.get_job(
                    result["job"]["id"],
                    include_artifacts=True,
                )
                artifact = job["artifacts"][0]
                metadata = dict(artifact.get("metadata") or {})
                metadata["content_analysis"] = {
                    "schema": "MSC-INGEST-CONTENT-ANALYSIS-1.0",
                    "status": "profiled",
                    "parser": "text-profile",
                    "review_candidate_text_extracted": False,
                }
                runtime.STORE.replace_artifact_metadata(
                    artifact["id"],
                    metadata,
                    note="simulate pre-upgrade analysis metadata",
                )

                server = runtime.ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                def request(method, path, payload=None):
                    data = None if payload is None else json.dumps(payload).encode()
                    req = urllib.request.Request(
                        base + path,
                        data=data,
                        headers={"Content-Type":"application/json"} if data is not None else {},
                        method=method,
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=3) as response:
                            return response.status, json.load(response)
                    except urllib.error.HTTPError as exc:
                        return exc.code, json.loads(exc.read().decode() or "{}")

                try:
                    status, batch = request(
                        "POST",
                        "/api/ingest/reanalyze",
                        {"job_id": job["id"], "limit": 100},
                    )
                    assert status == 200, (status, batch)
                    assert batch["updated_count"] == 1, batch
                    assert batch["errors"] == [], batch
                    assert batch["updated"][0]["review_candidate_text_extracted"] is True, batch

                    updated = runtime.STORE.get_job(
                        job["id"],
                        include_artifacts=True,
                    )["artifacts"][0]
                    analysis = updated["metadata"]["content_analysis"]
                    candidate = analysis["document_candidate"]
                    assert "BehavioralSelection differs from FormalSelection." in candidate["text"], candidate
                    assert "should-not-survive" not in candidate["text"], candidate
                    assert candidate["secret_like_lines_redacted"] == 1, candidate

                    staged = Path(updated["staged_path"])
                    staged.write_text("changed after ingest", encoding="utf-8")
                    status, rejected = request(
                        "POST",
                        f"/api/ingest/artifacts/{updated['id']}/reanalyze",
                        {},
                    )
                    assert status == 409, (status, rejected)
                    assert rejected["error"] == "artifact_reanalysis_rejected", rejected
                    assert "SHA-256" in rejected["detail"], rejected
                    print("MSC_REANALYSIS_API_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            """)
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_REANALYSIS_API_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
