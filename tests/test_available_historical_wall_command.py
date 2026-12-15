"""CAP-006 read-only historical wall command: mocked, no native replay."""
import copy
import unittest
from pathlib import Path

from services.system.msc_available_historical_wall_command import (
    COMMAND, SCHEMA, SOURCE_FIELDS, REPORT_OBLIGATIONS,
    execute_available_historical_wall_command,
)


class FakeStore:
    def __init__(self, **overrides):
        self.calls = []
        self.mutations = []
        self.state_result = {
            "ok": True,
            "relations": [{"relation_id": "relation-a"}],
            **{field: [] for field in SOURCE_FIELDS},
        }
        self.state_result.update(overrides)

    def state(self, relation_id=None, *, limit=100):
        self.calls.append((relation_id, limit))
        return copy.deepcopy(self.state_result)


class AvailableWallCommandTests(unittest.TestCase):
    def run_command(self, store=None, **changes):
        target = store or FakeStore()
        args = dict(command=COMMAND, relation_id="relation-a",
                    relational_store=target)
        args.update(changes)
        return execute_available_historical_wall_command(**args)

    def test_empty_sources_remain_unknown(self):
        store = FakeStore()
        result = self.run_command(store)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["source_capability"], "CAP-006")
        self.assertEqual(result["status"], "HISTORICAL_WALL_CONTEXT_UNKNOWN")
        self.assertEqual(store.calls, [("relation-a", 200)])
        self.assertIsNone(result["historical_wall"])
        self.assertFalse(result["historical_wall_computed"])
        self.assertFalse(result["inventory_complete"])

    def test_import_sources_are_references_only(self):
        store = FakeStore(migration_wall_snapshots=[
            {"relation_id": "relation-a", "source_ref": "PRIVATE/SECRET",
             "coordinates": ["secret"], "source_horizon": "2025-09-01"}
        ])
        result = self.run_command(store)
        self.assertEqual(result["status"],
                         "HISTORICAL_IMPORT_REFERENCES_AVAILABLE_UNVERIFIED")
        self.assertEqual(result["historical_import_candidate_rows_bounded"], 1)
        self.assertNotIn("PRIVATE/SECRET", str(result))
        self.assertNotIn("2025-09-01", str(result))
        self.assertIsNone(result["historical_topology"])
        self.assertIsNone(result["historical_frontier"])

    def test_eod_and_normal_snapshots_do_not_prove_historical_wall(self):
        result = self.run_command(FakeStore(
            snapshots=[{"relation_id": "relation-a", "value": 5}],
            eod_closes=[{"relation_id": "relation-a", "frozen": True}],
        ))
        self.assertEqual(result["status"], "HISTORICAL_WALL_CONTEXT_UNKNOWN")
        self.assertFalse(result["calendar_cutoff_locked"])

    def test_requirements_remain_explicit_unknown(self):
        result = self.run_command()
        self.assertEqual([r["obligation"] for r in result["obligations"]],
                         list(REPORT_OBLIGATIONS))
        self.assertTrue(all(x["status"] == "UNKNOWN" and x["value"] is None
                            and not x["verified"] for x in result["obligations"]))

    def test_rejects_wrong_relation_and_no_relation(self):
        for state in (
            {"ok": True, "relations": []},
            {"ok": True, "relations": [{"relation_id": "relation-b"}]},
            {"ok": True, "relations": [{"relation_id": "relation-a"},
                                      {"relation_id": "relation-b"}]},
            {"ok": False, "relations": [{"relation_id": "relation-a"}]},
        ):
            with self.subTest(state=state), self.assertRaises(ValueError):
                self.run_command(FakeStore(**state))

    def test_rejects_cross_relation_source_rows(self):
        for field in SOURCE_FIELDS:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.run_command(FakeStore(**{
                    field: [{"relation_id": "other"}]
                }))

    def test_rejects_unscoped_and_malformed_rows(self):
        for field in SOURCE_FIELDS:
            for row in ({}, "raw value", {"relation_id": None}):
                with self.subTest(field=field, row=row), self.assertRaises(ValueError):
                    self.run_command(FakeStore(**{field: [row]}))

    def test_no_source_executable_methods_are_invoked(self):
        store = FakeStore()
        self.run_command(store)
        self.assertFalse(store.mutations)
        self.assertEqual(len(store.calls), 1)

    def test_wrong_command_does_not_read_store(self):
        for value in ("Recalculate the live wall", "wall", None, "",
                      "Run the full historical wall"):
            store = FakeStore()
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_command(store, command=value)
            self.assertEqual(store.calls, [])

    def test_invalid_relation_never_reads_store(self):
        for value in (None, "", "a b", " r ", "\n", "x" * 129, 9):
            store = FakeStore()
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_command(store, relation_id=value)
            self.assertEqual(store.calls, [])

    def test_bounded_limit_is_not_full_coverage(self):
        result = self.run_command(FakeStore(migration_head_seeds=[
            {"relation_id": "relation-a"} for _ in range(200)
        ]))
        self.assertEqual(result["historical_import_candidate_rows_bounded"], 200)
        self.assertFalse(result["inventory_complete"])
        self.assertTrue(all(not x["count_is_complete"] for x in result["source_slots"]))

    def test_overlimit_fixture_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "bounded inventory"):
            self.run_command(FakeStore(migration_head_seeds=[
                {"relation_id": "relation-a"} for _ in range(201)
            ]))

    def test_derived_output_never_promotes_wall_or_consent(self):
        result = self.run_command()
        self.assertEqual(result["authority"]["output_tier"], "TIER3 / MODEL-DERIVED")
        self.assertTrue(result["authority"]["read_only"])
        self.assertFalse(result["authority"]["writes_historical_or_live_state"])
        self.assertFalse(result["authority"]["writes_formal_eod_or_calibration"])
        self.assertFalse(result["authority"]["promotes_consent_gates_or_counterpart_state"])

    def test_route_reuses_guard_and_exact_request_fields(self):
        source = Path("server_runtime.py").read_text(encoding="utf-8")
        start = source.index("    def _relational_post(")
        end = source.index("    def ", start + 8)
        body = source[start:end]
        self.assertIn("if not self._relational_mutation_allowed():", body)
        self.assertIn('if route == "/api/relational/historian/available-wall/command":', body)
        self.assertIn('set(body) != {"command", "relation_id"}', body)
        self.assertIn("execute_available_historical_wall_command(", body)


if __name__ == "__main__":
    unittest.main()
