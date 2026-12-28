"""CAP-238 local fault routing: deterministic, safe, one-owner previews."""
import unittest
from pathlib import Path

from services.system.msc_local_fault_router import (
    SCHEMA, OWNER_ROUTES, FAULT_KINDS, SAFETY_KINDS, route_local_fault,
)


class LocalFaultRouterTests(unittest.TestCase):
    def route(self, **overrides):
        item = {"subsystem": "INGEST",
                "fault_kind": "PARSER_CONTRACT_MISMATCH",
                "reproduction": "REPRODUCED"}
        item.update(overrides)
        return route_local_fault(item)

    def test_capability_identity(self):
        r = self.route()
        self.assertEqual(r["schema"], SCHEMA)
        self.assertEqual(r["source_capability"], "CAP-238")
        self.assertEqual(r["audit_unit"], "LT-AUDIT-MIG-238")

    def test_known_fault_stays_local(self):
        r = self.route()
        self.assertEqual(r["local_owner"], "MSC Ingest")
        self.assertEqual(r["owner_code_path"], "services/ingest")
        self.assertEqual(r["focused_fixture_family"], "INGEST")
        self.assertEqual(r["status"], "ROUTED_PENDING_FIXTURE")
        self.assertEqual(r["routing_disposition"], "LOCAL_CANDIDATE_ONLY")

    def test_one_owner_per_subsystem(self):
        for name, spec in OWNER_ROUTES.items():
            with self.subTest(name=name):
                r = self.route(subsystem=name)
                self.assertEqual(r["subsystem"], name)
                self.assertEqual(r["local_owner"], spec[0])
                self.assertEqual(r["owner_code_path"], spec[1])

    def test_all_supported_faults_have_no_automatic_execution(self):
        for kind in FAULT_KINDS:
            with self.subTest(kind=kind):
                r = self.route(fault_kind=kind)
                self.assertFalse(r["repair_executed"])
                self.assertFalse(r["tests_executed"])
                self.assertFalse(r["authoritative_write_performed"])
                self.assertFalse(r["github_actions_started"])

    def test_unconfirmed_requires_reproduction(self):
        r = self.route(reproduction="UNCONFIRMED")
        self.assertEqual(r["status"], "REPRODUCTION_REQUIRED")
        self.assertEqual(r["suggested_next_gate"], "REPRODUCE_AND_SOURCE_VERIFY")
        self.assertFalse(r["reproduction_verified"])

    def test_not_reproduced_cannot_claim_pass(self):
        r = self.route(reproduction="NOT_REPRODUCED")
        self.assertFalse(r["focused_regression_passed"])
        self.assertFalse(r["cross_regression_passed"])
        self.assertFalse(r["fault_closed"])

    def test_reported_reproduced_is_not_authenticated(self):
        r = self.route(reproduction="REPRODUCED")
        self.assertEqual(r["reproduction_claim"], "REPRODUCED")
        self.assertFalse(r["reproduction_verified"])
        self.assertFalse(r["evidence_authenticity_verified"])

    def test_safety_faults_require_review_even_if_reproduced(self):
        for kind in SAFETY_KINDS:
            with self.subTest(kind=kind):
                r = self.route(fault_kind=kind)
                self.assertEqual(r["status"], "SAFETY_REVIEW_REQUIRED")
                self.assertTrue(r["safety_review_required"])
                self.assertTrue(r["migration_freeze_review_recommended"])
                self.assertFalse(r["migration_freeze_changed"])

    def test_safety_review_does_not_mutate_gates(self):
        r = self.route(fault_kind="CONSENT_GATE_VIOLATION")
        self.assertTrue(r["owner_review_required"])
        self.assertFalse(r["authority"]["mutates_consent_or_gates"])
        self.assertFalse(r["authority"]["approves_repair_or_clears_freeze"])

    def test_unknown_subsystem_fails_to_manual_triage(self):
        r = self.route(subsystem="MAGIC_SUPERUSER")
        self.assertEqual(r["status"], "MANUAL_TRIAGE_REQUIRED")
        self.assertEqual(r["subsystem"], "UNCLASSIFIED")
        self.assertIsNone(r["local_owner"])
        self.assertEqual(r["cross_regression_scope"], [])

    def test_unknown_fault_kind_fails_to_manual_triage(self):
        r = self.route(fault_kind="PRIVATE_PAYLOAD")
        self.assertEqual(r["status"], "MANUAL_TRIAGE_REQUIRED")
        self.assertEqual(r["fault_kind"], "UNCLASSIFIED")
        self.assertFalse(r["focused_fixture_registered"])

    def test_unknown_label_does_not_leak_private_text(self):
        private = "PASSWORD_IS_SECRET"
        r = self.route(subsystem=private)
        self.assertNotIn(private, str(r))

    def test_unknown_safety_kind_does_not_clear_freeze(self):
        r = self.route(subsystem="UNKNOWN", fault_kind="SOURCE_INTEGRITY_MISMATCH")
        self.assertTrue(r["manual_triage_required"])
        self.assertFalse(r["migration_freeze_changed"])
        self.assertFalse(r["fault_closed"])

    def test_whitespace_and_lowercase_enum_normalization(self):
        r = self.route(subsystem=" ingest ", fault_kind=" parser_contract_mismatch ")
        self.assertEqual(r["status"], "ROUTED_PENDING_FIXTURE")
        self.assertEqual(r["subsystem"], "INGEST")

    def test_missing_keys_rejected(self):
        for key in ("subsystem", "fault_kind", "reproduction"):
            item = {"subsystem": "INGEST",
                    "fault_kind": "RUNTIME_EXCEPTION", "reproduction": "REPRODUCED"}
            del item[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                route_local_fault(item)

    def test_extra_untrusted_payload_rejected(self):
        item = {"subsystem": "INGEST", "fault_kind": "RUNTIME_EXCEPTION",
                "reproduction": "REPRODUCED", "private_stack_trace": "SECRET"}
        with self.assertRaises(ValueError):
            route_local_fault(item)

    def test_nonobject_rejected(self):
        for item in (None, [], "", 15):
            with self.subTest(item=item), self.assertRaises(ValueError):
                route_local_fault(item)

    def test_invalid_label_types_rejected(self):
        for value in (None, True, ["INGEST"], {"x": 1}, ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.route(subsystem=value)

    def test_oversized_label_rejected_without_echo(self):
        with self.assertRaises(ValueError) as exc:
            self.route(fault_kind="A"*81)
        self.assertNotIn("AAAA", str(exc.exception))

    def test_invalid_reproduction_state_rejected(self):
        with self.assertRaises(ValueError):
            self.route(reproduction="PASSED")

    def test_routing_is_deterministic(self):
        self.assertEqual(self.route(), self.route())

    def test_regression_scope_is_planned_not_executed(self):
        r = self.route()
        self.assertIn("INGEST", r["cross_regression_scope"])
        self.assertEqual(r["focused_fixture_registry_state"], "PENDING_CAP_239")
        self.assertEqual(r["focused_runner_state"], "PENDING_CAP_240")
        self.assertEqual(r["cross_regression_runner_state"], "PENDING_CAP_241")
        self.assertFalse(r["live_validation_passed"])

    def test_no_unearned_source_parity(self):
        r = self.route()
        self.assertFalse(r["source_project_parity_verified"])
        self.assertFalse(r["focused_regression_passed"])
        self.assertFalse(r["cross_regression_passed"])

    def test_preview_api_in_runtime_without_runner_call(self):
        runtime = Path("server_runtime.py").read_text()
        self.assertIn("from services.system.msc_local_fault_router import route_local_fault", runtime)
        self.assertIn('if route == "/api/repair/local-fault/preview":', runtime)
        self.assertIn("route_local_fault(body)", runtime)
        self.assertIn("invalid_local_fault_preview", runtime)

    def test_owner_review_cannot_be_bypassed(self):
        for name in OWNER_ROUTES:
            r = self.route(subsystem=name)
            self.assertTrue(r["owner_review_required"])
            self.assertFalse(r["repair_executed"])


if __name__ == "__main__":
    unittest.main()
