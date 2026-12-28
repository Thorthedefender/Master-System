"""CAP-004 bounded Naughty Test command tests; no Monte Carlo executed."""
import copy
import unittest
from pathlib import Path

from services.system.msc_naughty_test_command import (
    COMMAND, COUNT, SCHEMA, execute_naughty_test_command,
)


class FakeDependency:
    def __init__(self, *, ready=True, verified=True, status=None):
        self.calls = []
        self.ready = ready
        self.verified = verified
        self.status = status or (
            "RESOLVED_CURRENT_COMPATIBLE_HEADS" if ready
            else "BLOCKED_MISSING_DEPENDENCIES"
        )

    def resolve(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "relation_id": kwargs["relation_id"],
            "receipt_id": "nt-deps-test",
            "ready_for_simulation": self.ready,
            "dependency_status": self.status,
            "verification": {"ok": self.verified},
        }


class FakeMillion:
    def __init__(self, *, verified=True, count=COUNT, test_mode=False):
        self.calls = []
        self.verified = verified
        self.count = count
        self.test_mode = test_mode

    def run(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "relation_id": kwargs["relation_id"],
            "dependency_receipt_id": kwargs["dependency_receipt_id"],
            "receipt_id": "nt-1m-test",
            "cap201_run_id": "nt-mc-test",
            "simulation_count": self.count,
            "test_mode": self.test_mode,
            "production_mode": True,
            "verification": {"ok": self.verified},
        }


class FakeZero:
    def __init__(self, *, verified=True, zero=True):
        self.calls = []
        self.verified = verified
        self.zero = zero

    def run(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "relation_id": kwargs["relation_id"],
            "cap201_run_id": kwargs["cap201_run_id"],
            "receipt_id": "nt-zero-test",
            "zero_mutation_status": (
                "VERIFIED_ZERO_MUTATION" if self.zero else "UNVERIFIED"
            ),
            "zero_mutation_verified": self.zero,
            "verification": {"ok": self.verified},
        }


class NaughtyTestCommandTests(unittest.TestCase):
    def harness(self, **overrides):
        dep = overrides.pop("dependency_resolver", FakeDependency())
        million = overrides.pop("million_runner", FakeMillion())
        zero = overrides.pop("zero_mutation_engine", FakeZero())
        args = {
            "command": COMMAND, "relation_id": "relation-test",
            "request_id": "invocation-test-001", "confirmed": True,
            "dependency_resolver": dep, "million_runner": million,
            "zero_mutation_engine": zero, "actor": "operator-unverified",
        }
        args.update(overrides)
        return (lambda: execute_naughty_test_command(**args)), dep, million, zero

    def test_explicit_command_resolves_runs_and_verifies_in_order(self):
        invoke, dep, million, zero = self.harness()
        result = invoke()
        self.assertTrue(result["ok"])
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["status"], "NATIVE_SIMULATION_VERIFIED")
        self.assertEqual(result["simulation_count"], 1_000_000)
        self.assertFalse(result["test_mode"])
        self.assertEqual(result["source_capability"], "CAP-004")
        self.assertEqual(dep.calls[0]["profile_id"], None)
        self.assertEqual(dep.calls[0]["request_id"], "cap004-deps-invocation-test-001")
        self.assertEqual(million.calls[0]["request_id"], "cap004-million-invocation-test-001")
        self.assertEqual(million.calls[0]["dependency_receipt_id"], "nt-deps-test")
        self.assertEqual(zero.calls[0]["request_id"], "cap004-zero-invocation-test-001")
        self.assertEqual(zero.calls[0]["cap201_run_id"], "nt-mc-test")

    def test_simulated_outcomes_never_gain_relationship_authority(self):
        value = self.harness()[0]()
        self.assertEqual(value["output_source_tier"], "TIER3 / MODEL-DERIVED")
        self.assertFalse(value["output_is_evidence"])
        self.assertFalse(value["forecast_is_person_outcome_probability"])
        self.assertFalse(value["simulation_promotes_formal_wall_or_consent"])
        self.assertFalse(value["owner_acceptance_verified"])
        self.assertFalse(value["source_project_semantic_parity_verified"])

    def test_invalid_commands_fail_without_dependency_mutation(self):
        invoke, dep, million, zero = self.harness(command="run that back again")
        with self.assertRaises(ValueError):
            invoke()
        self.assertEqual(dep.calls, [])
        self.assertEqual(million.calls, [])
        self.assertEqual(zero.calls, [])

    def test_no_aliases_or_eod_commands(self):
        for phrase in ("Run the Naughty Test", "run naughty test",
                       "EOD", "morning", "Run Growth Engine V2.", "", None):
            with self.subTest(phrase=phrase):
                invoke, dep, million, zero = self.harness(command=phrase)
                with self.assertRaises(ValueError):
                    invoke()
                self.assertEqual(dep.calls, [])
                self.assertEqual(million.calls, [])

    def test_confirmation_must_be_boolean_true(self):
        for ack in (False, None, 1, "true"):
            with self.subTest(ack=ack):
                invoke, dep, million, zero = self.harness(confirmed=ack)
                with self.assertRaises(PermissionError):
                    invoke()
                self.assertEqual(dep.calls, [])

    def test_bounded_relation_and_request_identity(self):
        for field in ("relation_id", "request_id"):
            for invalid in (None, "", " space", "white space", "x" * 129, 4):
                with self.subTest(field=field, invalid=invalid):
                    invoke, dep, million, zero = self.harness(**{field: invalid})
                    with self.assertRaises(ValueError):
                        invoke()
                    self.assertEqual(dep.calls, [])

    def test_blocked_dependencies_do_not_run_simulator(self):
        invoke, dep, million, zero = self.harness(
            dependency_resolver=FakeDependency(ready=False),
        )
        result = invoke()
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "BLOCKED_DEPENDENCIES")
        self.assertEqual(result["dependency_status"], "BLOCKED_MISSING_DEPENDENCIES")
        self.assertFalse(result["simulation_started"])
        self.assertEqual(million.calls, [])
        self.assertEqual(zero.calls, [])

    def test_inconsistent_dependency_status_fails_closed(self):
        invoke, dep, million, zero = self.harness(
            dependency_resolver=FakeDependency(
                ready=True, status="BLOCKED_NOT_CURRENT_PROMOTED_HEAD"
            )
        )
        self.assertFalse(invoke()["ok"])
        self.assertEqual(million.calls, [])

    def test_unverified_dependency_receipt_stops_before_execution(self):
        invoke, dep, million, zero = self.harness(
            dependency_resolver=FakeDependency(verified=False),
        )
        with self.assertRaisesRegex(RuntimeError, "dependency resolution"):
            invoke()
        self.assertEqual(million.calls, [])

    def test_unverified_or_reduced_or_test_mode_million_run_fails_closed(self):
        for item in (
            FakeMillion(verified=False), FakeMillion(count=100),
            FakeMillion(test_mode=True)
        ):
            with self.subTest(item=item):
                invoke, dep, million, zero = self.harness(million_runner=item)
                with self.assertRaisesRegex(RuntimeError, "million-run"):
                    invoke()
                self.assertEqual(zero.calls, [])

    def test_missing_or_failed_zero_mutation_proof_fails_closed(self):
        for item in (FakeZero(verified=False), FakeZero(zero=False)):
            with self.subTest(item=item):
                invoke, dep, million, zero = self.harness(zero_mutation_engine=item)
                with self.assertRaisesRegex(RuntimeError, "zero-mutation"):
                    invoke()
                self.assertEqual(len(million.calls), 1)

    def test_underlying_native_failure_is_not_relabeled_pass(self):
        class Broken(FakeMillion):
            def run(self, **kwargs):
                raise RuntimeError("native CAP-202 aborted")
        invoke, dep, million, zero = self.harness(million_runner=Broken())
        with self.assertRaisesRegex(RuntimeError, "CAP-202 aborted"):
            invoke()
        self.assertEqual(zero.calls, [])

    def test_request_replay_uses_same_scoped_identity_not_new_seed(self):
        invoke, dep, million, zero = self.harness()
        first = invoke()
        again = invoke()
        self.assertEqual(first["request_id"], again["request_id"])
        self.assertEqual(dep.calls[0]["request_id"], dep.calls[1]["request_id"])
        self.assertEqual(million.calls[0]["request_id"], million.calls[1]["request_id"])
        self.assertNotIn("seed", million.calls[0])
        self.assertNotIn("simulation_count", million.calls[0])
        self.assertNotIn("test_mode", million.calls[0])

    def test_route_requires_exact_fields_and_relational_role(self):
        source = Path("server_runtime.py").read_text(encoding="utf-8")
        start = source.index("    def _relational_post(")
        end = source.index("    def ", start + 8)
        body = source[start:end]
        self.assertIn("if not self._relational_mutation_allowed():", body)
        self.assertIn('if route == "/api/relational/simulator/naughty-test/command":', body)
        self.assertIn("execute_naughty_test_command(", body)
        self.assertIn('{"command", "relation_id", "request_id", "confirm_execute"}', body)


if __name__ == "__main__":
    unittest.main()
