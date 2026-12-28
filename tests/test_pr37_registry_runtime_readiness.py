"""PR37 registry readiness: no unnecessary peer calls or false configured claims.

Keep the historically pinned Learning runtime fixture byte-identical. Its
real HTTP regression is exercised by the existing-root suite.
"""
import unittest
from unittest.mock import patch

import server_runtime

ENDPOINT = "http://decoder.example.invalid/ingest"


def item(system_id="system-test", **changes):
    return {
        "system_id": system_id,
        "activation_status": "active",
        "activation_targets": ["ingest"],
        "executable_endpoint": ENDPOINT,
        **changes,
    }


class RegistryRuntimeReadinessTests(unittest.TestCase):
    def project(self, items, reply):
        with patch.object(server_runtime.SYSTEM_REGISTRY, "state", return_value={
            "systems": items, "summary": {"confirmed": len(items)}
        }), patch.object(server_runtime, "_json_get", return_value=reply) as probe:
            state = server_runtime._system_registry_runtime_state(limit=20)
        return state, probe

    def assert_checked(self, report, probe, available):
        self.assertTrue(report["ingest_adapter_inventory_checked"])
        self.assertEqual(report["ingest_adapter_inventory_available"], available)
        probe.assert_called_once_with(
            server_runtime.cognitive.integrated.INGEST_UPSTREAM.rstrip("/") + "/api/ingest/adapters",
            timeout=2.0,
        )

    def adapter(self, **changes):
        return {
            "adapter_id": server_runtime._system_adapter_id("system-test"),
            "enabled": True, "configured": True, "endpoint": ENDPOINT, **changes
        }

    def test_confirmed_inactive_definition_does_not_probe(self):
        state, probe = self.project([item(activation_status="inactive")], (0, {}))
        probe.assert_not_called()
        self.assertFalse(state["ingest_adapter_inventory_checked"])
        self.assertFalse(state["ingest_adapter_inventory_available"])
        self.assertEqual(state["systems"][0]["runtime_status"], "inactive")

    def test_active_non_ingest_or_missing_endpoint_does_not_probe(self):
        state, probe = self.project([
            item(activation_targets=["review"]),
            item("other", executable_endpoint=""),
        ], (0, {}))
        probe.assert_not_called()
        self.assertEqual([r["runtime_status"] for r in state["systems"]],
                         ["active_definition", "active_definition_no_endpoint"])

    def test_active_inventory_empty_is_not_running(self):
        state, probe = self.project([item()], (200, {"ok": True, "adapters": []}))
        self.assert_checked(state, probe, True)
        self.assertEqual(state["systems"][0]["runtime_status"], "ingest_registration_failed")
        self.assertEqual(state["summary"]["running"], 0)

    def test_active_and_inactive_mix_probes_once(self):
        state, probe = self.project([
            item(), item("other", activation_status="inactive")
        ], (200, {"ok": True, "adapters": [self.adapter()]}))
        self.assert_checked(state, probe, True)
        self.assertEqual([r["runtime_status"] for r in state["systems"]], ["running", "inactive"])
        self.assertEqual(state["summary"]["running"], 1)

    def test_malformed_or_unavailable_inventory_does_not_prove_registration(self):
        adapter = self.adapter()
        cases = [
            (200, {"ok": True}),
            (200, {"ok": True, "adapters": [None]}),
            (200, {"ok": True, "adapters": [adapter, adapter]}),
            (200, {"ok": False, "adapters": [adapter]}),
            (200, {"adapters": [adapter]}),
            (0, {"error": "unavailable"}),
        ]
        for reply in cases:
            with self.subTest(reply=reply):
                state, probe = self.project([item()], reply)
                self.assert_checked(state, probe, False)
                self.assertEqual(state["systems"][0]["runtime_status"], "runtime_verification_unavailable")
                self.assertEqual(state["summary"]["running"], 0)

    def test_nonboolean_peer_flags_are_not_running(self):
        state, probe = self.project([item()], (200, {"ok": True, "adapters": [
            self.adapter(enabled="false", configured="true")
        ]}))
        self.assert_checked(state, probe, True)
        self.assertEqual(state["systems"][0]["runtime_status"], "ingest_adapter_unconfigured")
        self.assertEqual(state["summary"]["running"], 0)

    def test_configured_adapter_cannot_claim_running_for_another_endpoint(self):
        for endpoint in (None, "http://wrong.example.invalid/ingest"):
            with self.subTest(endpoint=endpoint):
                state, probe = self.project([item()], (200, {"ok": True, "adapters": [
                    self.adapter(endpoint=endpoint)
                ]}))
                self.assert_checked(state, probe, True)
                self.assertEqual(state["systems"][0]["runtime_status"], "ingest_registration_failed")
                self.assertEqual(state["summary"]["running"], 0)

    def test_unobserved_item_requires_real_inventory(self):
        state = server_runtime._system_runtime_item(item())
        self.assertEqual(state["runtime_status"], "runtime_verification_unavailable")
