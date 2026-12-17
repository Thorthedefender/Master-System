import http.client
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import server_runtime
from tests.pr37_proxy_fixture import fresh_ingest_health,health_response


class CanonicalRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def request(self, path, headers=None, method="GET"):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        conn.request(method, path, headers=headers or {})
        response = conn.getresponse()
        body = response.read().decode("utf-8")
        headers = dict(response.getheaders())
        conn.close()
        return response.status, headers, body

    def test_root_and_master_alias_redirect_to_canonical_dashboard(self):
        for route in ("/", "/master"):
            status, headers, _ = self.request(route)
            self.assertEqual(status, 302)
            self.assertEqual(headers.get("Location"), "/master/dashboard")

    def test_dashboard_is_modern_operational_surface(self):
        status, _, body = self.request("/master/dashboard")
        self.assertEqual(status, 200)
        self.assertIn('data-route="/master/dashboard"', body)
        self.assertIn("Operational dashboard", body)

    def test_capabilities_and_audit_are_live_named_surfaces(self):
        for route in ("/master/capabilities", "/master/audit"):
            status, _, body = self.request(route)
            self.assertEqual(status, 200)
            self.assertIn(f'data-route="{route}"', body)
            self.assertNotIn("page shell only", body.lower())

    def test_unknown_legacy_master_route_does_not_fall_back_to_generic_spa(self):
        status, _, body = self.request("/master/dev/legacy-route-that-should-not-exist")
        self.assertEqual(status, 404)
        payload = json.loads(body)
        self.assertEqual(payload["error"], "msc_route_not_available")
        self.assertEqual(payload["dashboard"], "/master/dashboard")

    def test_unknown_master_route_has_browser_recovery_page(self):
        status, headers, body = self.request(
            "/master/control/old-panel",
            headers={"Accept": "text/html,application/xhtml+xml"},
        )
        self.assertEqual(status, 404)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn("That route is no longer available.", body)
        self.assertIn("msc-safe-nav-history-v1", body)
        self.assertIn("/master/dashboard", body)
        self.assertIn("← Back", body)

    def test_every_canonical_page_exists(self):
        for route, (page, _scripts) in server_runtime.CANONICAL_PAGES.items():
            self.assertTrue(page.is_file(), f"{route} is mapped to missing page {page}")

    def test_ingest_delete_is_proxied_for_adapter_management(self):
        seen = {}

        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, _fmt, *_args):
                return

            def do_GET(self):
                health_response(self)

            def do_DELETE(self):
                seen["method"] = self.command
                seen["path"] = self.path
                raw = json.dumps({"ok": True, "disabled": self.path}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        thread = threading.Thread(target=upstream.serve_forever, daemon=True)
        thread.start()
        old = server_runtime.cognitive.integrated.INGEST_UPSTREAM
        server_runtime.cognitive.integrated.INGEST_UPSTREAM = (
            f"http://127.0.0.1:{upstream.server_address[1]}"
        )
        try:
            with fresh_ingest_health(server_runtime.cognitive.integrated,server_runtime.cognitive.integrated.INGEST_UPSTREAM):
                status, _headers, body = self.request(
                    "/api/ingest/adapters/growth-v2",
                    method="DELETE",
                )
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(body)["ok"])
            self.assertEqual(seen["method"], "DELETE")
            self.assertEqual(
                seen["path"],
                "/api/ingest/adapters/growth-v2",
            )
        finally:
            server_runtime.cognitive.integrated.INGEST_UPSTREAM = old
            upstream.shutdown()
            upstream.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
