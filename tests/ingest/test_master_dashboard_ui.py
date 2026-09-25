import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


class MasterDashboardUiTests(unittest.TestCase):
    def test_dashboard_surface_is_wired_to_integrated_runtime(self):
        page = (REPO_ROOT / "apps/master-system/web/routes/master/dashboard/index.html").read_text(encoding="utf-8")
        client = (REPO_ROOT / "apps/master-system/web/assets/dashboard.js").read_text(encoding="utf-8")
        server = (REPO_ROOT / "server_runtime.py").read_text(encoding="utf-8")

        self.assertIn('data-route="/master/dashboard"', page)
        self.assertIn('/assets/dashboard.js', page)
        self.assertIn('id="node-master"', page)
        self.assertIn('id="node-ingest"', page)
        self.assertIn('id="node-connector"', page)
        self.assertIn('id="node-learning"', page)
        self.assertIn('id="node-people"', page)
        self.assertIn("/api/master/status", client)
        self.assertIn("/api/ingest/summary", client)
        self.assertIn("/api/ingest/adapters", client)
        self.assertIn("/api/ingest/deliveries", client)
        self.assertIn("/api/identity/state", client)
        self.assertIn("/api/learning/state", client)
        self.assertIn('"/master/dashboard"', server)
        self.assertIn("DASHBOARD_SCRIPTS", server)
        self.assertIn("/assets/dashboard-readiness.js", server)

    def test_dashboard_contract_marks_live_inputs_and_connector_trust_boundary(self):
        contract_path = REPO_ROOT / "apps/master-system/route-contracts/dashboard-route.json"
        contract = json.loads(contract_path.read_text(encoding="utf-8"))

        self.assertEqual(contract["route"], "/master/dashboard")
        self.assertEqual(contract["status"], "implemented")
        self.assertEqual(contract["page_role"], "functional live operational dashboard")
        self.assertIn("live Secure Connector", contract["service_states"]["node_connector"])
        self.assertIn("scan ingest drop", contract["interactions"])
        self.assertIn("Ingest delivery receipts", contract["live_inputs"])
        self.assertIn("Runtime data-readiness diagnostics", contract["live_inputs"])

    def test_dashboard_connector_status_is_resolved_by_trusted_edge_client(self):
        client = (REPO_ROOT / "apps/master-system/web/assets/dashboard.js").read_text(encoding="utf-8").lower()
        remote = (REPO_ROOT / "apps/master-system/web/assets/dashboard-remote.js").read_text(encoding="utf-8").lower()
        self.assertNotIn("node-connector:8443", client)
        self.assertIn("/api/connector/me", remote)
        self.assertIn("/api/connector-admin/state", remote)
        self.assertIn("/api/remote/status", remote)


if __name__ == "__main__":
    unittest.main()
