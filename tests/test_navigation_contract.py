import http.client
import re
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime


ROOT = Path(__file__).resolve().parents[1]
NAV_JS = ROOT / "apps" / "master-system" / "web" / "assets" / "msc-nav.js"


class CanonicalNavigationContractTests(unittest.TestCase):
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

    @staticmethod
    def nav_routes():
        text = NAV_JS.read_text(encoding="utf-8")
        return re.findall(r"\['([^']+)','([^']+)'\]", text)

    def get(self, path):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        conn.request("GET", path)
        response = conn.getresponse()
        body = response.read().decode("utf-8", errors="replace")
        status = response.status
        conn.close()
        return status, body

    def test_navigation_routes_are_unique_and_canonical(self):
        routes = [route for route, _label in self.nav_routes()]
        self.assertEqual(len(routes), len(set(routes)), "canonical navigation contains duplicate hrefs")
        allowed = set(server_runtime.CANONICAL_PAGES) | {
            "/master/remote", "/master/notifications", "/master/connector"
        }
        self.assertTrue(routes)
        for route in routes:
            self.assertIn(route, allowed, f"navigation points to non-canonical route {route}")

    def test_every_visible_navigation_destination_serves_real_page(self):
        shell_markers = (
            "page shell only",
            "shell only",
            "market manager platform",
            "pending migration placeholder",
        )
        for route, label in self.nav_routes():
            with self.subTest(route=route, label=label):
                status, body = self.get(route)
                self.assertEqual(status, 200, f"{route} returned HTTP {status}")
                self.assertIn(f'data-route="{route}"', body, f"{route} does not identify itself as its canonical route")
                lowered = body.lower()
                for marker in shell_markers:
                    self.assertNotIn(marker, lowered, f"{route} still exposes legacy/shell marker: {marker}")
                self.assertIn("/assets/master.css", body, f"{route} is outside the current MSC visual shell")
                legacy_links = re.findall(r'href="(/master/(?:dev|settings|apps|ai|state|health|operations)(?:/[^"]*)?)"', body)
                self.assertEqual(
                    legacy_links, [],
                    f"{route} still links into legacy generic Master surfaces: {legacy_links}",
                )

    def test_navigation_does_not_reintroduce_generic_master_or_legacy_dev_routes(self):
        routes = [route for route, _label in self.nav_routes()]
        self.assertNotIn("/master", routes)
        self.assertFalse(any(route.startswith("/master/dev") for route in routes))
        self.assertFalse(any(route.startswith("/master/apps") for route in routes))
        self.assertFalse(any(route.startswith("/master/ai") for route in routes))

    def test_global_navigation_is_primary_surfaces_not_internal_submodules(self):
        routes = [route for route, _label in self.nav_routes()]
        hidden_from_global = {
            "/master/attention",
            "/master/decision",
            "/master/homeostasis",
            "/master/skills",
            "/master/fabrics",
            "/master/control",
            "/master/handoff-lab",
            "/master/capabilities",
        }
        self.assertTrue(hidden_from_global.isdisjoint(routes), f"internal/deprecated routes leaked into global nav: {hidden_from_global & set(routes)}")
        for route in (
            "/master/dashboard",
            "/master/brain",
            "/master/memory",
            "/master/world",
            "/master/learning",
            "/master/people",
            "/master/updates",
        ):
            self.assertIn(route, routes)

    def test_navigation_has_safe_back_recovery(self):
        text = NAV_JS.read_text(encoding="utf-8")
        self.assertIn("msc-safe-nav-history-v1", text)
        self.assertIn('data-msc-back="1"', text)
        self.assertIn("ArrowLeft", text)
        # Navigation must consume persisted history before following it; if
        # persistence fails, the existing Dashboard fallback must be retained.
        # Match the contract independent of whitespace/quote formatting.
        self.assertRegex(
            text,
            r"""location\.assign\(\s*saveHistory\(items\)\s*\?\s*target\s*:\s*['"]/master/dashboard['"]\s*\)""",
        )

    def test_runtime_strips_stale_embedded_nav_before_serving_page(self):
        status, body = self.get("/master/dashboard")
        self.assertEqual(status, 200)
        match = re.search(r'<nav class="mainnav"[^>]*>(.*?)</nav>', body, flags=re.DOTALL)
        self.assertIsNotNone(match)
        served_nav = match.group(1)
        self.assertIn("/master/dashboard", served_nav)
        self.assertNotIn("/master/control", served_nav)
        self.assertNotIn("/master/handoff-lab", served_nav)
        self.assertNotIn("/master/fabrics", served_nav)
        self.assertIn("/assets/msc-nav.js", body)


if __name__ == "__main__":
    unittest.main()
