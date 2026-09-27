import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestAdapterRegistryApiTests(unittest.TestCase):
    def test_http_adapter_add_edit_and_disable(self):
        with tempfile.TemporaryDirectory(prefix="msc-adapter-api-") as td:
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
                import urllib.request

                import msc_ingest_node as runtime
                import msc_ingest_api as api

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
                    with urllib.request.urlopen(req, timeout=3) as response:
                        return response.status, json.load(response)

                try:
                    status, created = request("POST", "/api/ingest/adapters", {
                        "adapter_id": "relationship-engine",
                        "title": "Relationship Engine",
                        "endpoint": "http://relationship.internal/ingest",
                        "domains": ["relationship"],
                        "route_prefixes": ["relationship"],
                        "description": "Owner-managed specialist lane.",
                        "enabled": True,
                    })
                    assert status == 201, (status, created)
                    assert created["adapter"]["configured"] is True, created
                    assert created["adapter"]["endpoint_source"] == "registry", created

                    status, listed = request("GET", "/api/ingest/adapters")
                    assert status == 200, (status, listed)
                    row = next(x for x in listed["adapters"] if x["adapter_id"] == "relationship-engine")
                    assert row["endpoint"] == "http://relationship.internal/ingest", row

                    status, edited = request("POST", "/api/ingest/adapters/relationship-engine", {
                        "title": "Relationship Engine v2",
                        "endpoint": "http://relationship-v2.internal/import",
                        "domains": ["relationship", "relational"],
                        "route_prefixes": ["relationship", "relational"],
                        "description": "Remapped lane.",
                        "enabled": True,
                    })
                    assert status == 200, (status, edited)
                    assert edited["adapter"]["endpoint"] == "http://relationship-v2.internal/import", edited
                    assert "relational" in edited["adapter"]["domains"], edited

                    status, disabled = request("DELETE", "/api/ingest/adapters/relationship-engine")
                    assert status == 200, (status, disabled)
                    assert disabled["adapter"]["enabled"] is False, disabled
                    assert disabled["adapter"]["configured"] is False, disabled
                    print("MSC_ADAPTER_REGISTRY_API_PASS")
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
            self.assertIn("MSC_ADAPTER_REGISTRY_API_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
