import http.client
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import server_integrated
from tests.pr37_proxy_fixture import fresh_ingest_health,health_response


class MasterLargeIngestProxyTests(unittest.TestCase):
    def test_ingest_upload_streams_past_general_proxy_limit(self):
        captured = {}

        class IngestProbe(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                health_response(self)

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                remaining = length
                received = 0
                while remaining:
                    chunk = self.rfile.read(min(128 * 1024, remaining))
                    if not chunk:
                        break
                    received += len(chunk)
                    remaining -= len(chunk)
                captured["path"] = self.path
                captured["received"] = received
                raw = json.dumps({"ok": True, "received": received}).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), IngestProbe)
        upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
        upstream_thread.start()

        old_upstream = server_integrated.INGEST_UPSTREAM
        old_general_limit = server_integrated.PROXY_MAX_BODY
        old_upload_limit = server_integrated.INGEST_UPLOAD_MAX_BODY
        old_timeout = server_integrated.PROXY_TIMEOUT
        server_integrated.INGEST_UPSTREAM = f"http://127.0.0.1:{upstream.server_address[1]}"
        server_integrated.PROXY_MAX_BODY = 1024
        server_integrated.INGEST_UPLOAD_MAX_BODY = 2 * 1024 * 1024
        server_integrated.PROXY_TIMEOUT = 10

        master = ThreadingHTTPServer(("127.0.0.1", 0), server_integrated.H)
        master_thread = threading.Thread(target=master.serve_forever, daemon=True)
        master_thread.start()

        try:
            with fresh_ingest_health(server_integrated,server_integrated.INGEST_UPSTREAM):
                body = b"y" * (1536 * 1024)
                conn = http.client.HTTPConnection(*master.server_address, timeout=10)
                conn.request(
                    "POST",
                    "/api/ingest/upload?filename=large.zip&relative_path=large.zip",
                    body=body,
                    headers={
                        "Content-Type": "application/octet-stream",
                        "Content-Length": str(len(body)),
                    },
                )
                response = conn.getresponse()
                payload = json.loads(response.read().decode("utf-8") or "{}")
                conn.close()

                self.assertEqual(response.status, 201)
                self.assertEqual(payload["received"], len(body))
                self.assertEqual(captured["received"], len(body))
                self.assertIn("/api/ingest/upload", captured["path"])
        finally:
            master.shutdown()
            master.server_close()
            master_thread.join(timeout=3)
            upstream.shutdown()
            upstream.server_close()
            upstream_thread.join(timeout=3)
            server_integrated.INGEST_UPSTREAM = old_upstream
            server_integrated.PROXY_MAX_BODY = old_general_limit
            server_integrated.INGEST_UPLOAD_MAX_BODY = old_upload_limit
            server_integrated.PROXY_TIMEOUT = old_timeout


if __name__ == "__main__":
    unittest.main()
