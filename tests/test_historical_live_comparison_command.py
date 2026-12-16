"""CAP-008 historical/live command: read-only existing native receipt tests."""
import unittest
from pathlib import Path
from services.system.msc_historical_live_comparison_command import (
    COMMAND, SCHEMA, execute_historical_live_comparison_command,
)


class Store:
    def __init__(self, **kwargs):
        self.rows = {"ok": True, "relations": [{"relation_id": "rel"}],
                     "migration_wall_snapshots": [], "migration_head_seeds": [],
                     "events": [], "snapshots": []}
        self.rows.update(kwargs)
        self.calls = []

    def state(self, relation_id=None, limit=None):
        self.calls.append((relation_id, limit))
        return self.rows


class Historian:
    def __init__(self, alignment=True, gap=True, velocity=True, morphology=True):
        self.alignment_valid, self.gap_valid = True, True
        self.velocity_valid, self.morphology_valid = True, True
        self.calls = []
        self.alignments = [{
            "relation_id": "rel", "alignment_id": "a1",
            "status": "ALIGNED_CALENDAR_LOCK",
            "historical_calendar_date": "2025-09-15",
            "current_calendar_date": "2026-09-15",
            "historical_snapshot_id": "s2025",
            "current_snapshot_id": "s2026",
        }] if alignment else []
        self.gaps = [{
            "relation_id": "rel", "gap_id": "g1", "alignment_id": "a1",
            "status": "PARTIAL",
            "coordinate_results": [
                {"coordinate_key": "R.value", "status": "NUMERIC_GAP", "gap": 2.5},
                {"coordinate_key": "S.value", "status": "CURRENT_VALUE_UNAVAILABLE", "gap": None},
            ],
        }] if gap else []
        self.velocities = [{
            "relation_id": "rel", "velocity_id": "v1", "later_gap_id": "g1",
            "prior_gap_id": "g0",
            "coordinate_results": [
                {"coordinate_key": "R.value", "status": "NUMERIC_GAP_VELOCITY",
                 "gap_velocity": -0.5}
            ],
        }] if velocity else []
        self.morphologies = [{
            "relation_id": "rel", "morphology_id": "m1",
            "alignment_id": "a1", "knowledge_cutoff": "2026-09-15T23:59:00-05:00",
            "status": "PARTIAL",
        }] if morphology else []

    def list_calendar_alignments(self, relation_id, *, limit):
        self.calls.append("list_align")
        return self.alignments

    def verify_calendar_alignment(self, alignment_id):
        self.calls.append("verify_align")
        return {"ok": self.alignment_valid, "relation_id": "rel"}

    def list_gap_calculations(self, relation_id, *, alignment_id, limit):
        self.calls.append("list_gap")
        return self.gaps

    def verify_gap_calculation(self, gap_id):
        self.calls.append("verify_gap")
        return {"ok": self.gap_valid, "relation_id": "rel"}

    def list_gap_velocities(self, relation_id, *, later_gap_id, limit):
        self.calls.append("list_velocity")
        return self.velocities

    def verify_gap_velocity(self, velocity_id):
        self.calls.append("verify_velocity")
        return {"ok": self.velocity_valid, "relation_id": "rel"}

    def list_morphology_comparisons(self, relation_id, *, alignment_id, limit):
        self.calls.append("list_morphology")
        return self.morphologies

    def verify_morphology_comparison(self, morphology_id):
        self.calls.append("verify_morphology")
        return {"ok": self.morphology_valid, "relation_id": "rel"}


class ComparisonCommandTests(unittest.TestCase):
    def call(self, historian=None, store=None, **kwargs):
        args = dict(command=COMMAND, relation_id="rel",
                    historian=historian if historian is not None else Historian(),
                    relational_store=store if store is not None else Store())
        args.update(kwargs)
        return execute_historical_live_comparison_command(**args)

    def test_native_preverified_receipts_are_projected_not_recomputed(self):
        h, s = Historian(), Store()
        out = self.call(h,s)
        self.assertEqual(out["schema"], SCHEMA)
        self.assertEqual(out["source_capability"], "CAP-008")
        self.assertEqual(out["status"], "VERIFIED_NATIVE_COMPONENTS_SOURCE_PARITY_PENDING")
        self.assertEqual(s.calls, [("rel", 200)])
        self.assertEqual(out["numeric_gaps"], [{"coordinate": "R.value", "gap": 2.5}])
        self.assertEqual(out["numeric_gap_velocities"],
                         [{"coordinate": "R.value", "gap_velocity": -0.5}])
        self.assertEqual(out["alignment"]["historical_date"], "2025-09-15")
        self.assertIn("verify_morphology", h.calls)
        self.assertFalse(out["source_project_parity_verified"])

    def test_missing_alignment_has_no_made_up_gap(self):
        h = Historian(alignment=False)
        out = self.call(h)
        self.assertEqual(out["status"], "COMPARISON_CONTEXT_UNKNOWN")
        self.assertIsNone(out["alignment"])
        self.assertEqual(out["numeric_gaps"], [])
        self.assertNotIn("list_gap", h.calls)

    def test_unverified_alignment_blocks_component_lookups(self):
        h = Historian()
        h.alignment_valid = False
        out = self.call(h)
        self.assertEqual(out["status"], "COMPARISON_ALIGNMENT_UNVERIFIED")
        self.assertIsNone(out["alignment"])
        self.assertNotIn("list_gap", h.calls)

    def test_alignment_only_stays_partial(self):
        out = self.call(Historian(gap=False,morphology=False))
        self.assertEqual(out["status"], "VERIFIED_NATIVE_ALIGNMENT_SOURCE_PARITY_PENDING")
        self.assertIsNone(out["gap_receipt"])
        self.assertIsNone(out["morphology_receipt"])

    def test_unverified_gap_cannot_supply_numbers(self):
        h = Historian()
        h.gap_valid = False
        out = self.call(h)
        self.assertEqual(out["numeric_gaps"], [])
        self.assertIsNone(out["gap_receipt"])
        self.assertNotIn("list_velocity", h.calls)

    def test_unverified_velocity_cannot_supply_numbers(self):
        h = Historian()
        h.velocity_valid = False
        out = self.call(h)
        self.assertEqual(out["numeric_gap_velocities"], [])
        self.assertIsNone(out["velocity_receipt"])

    def test_unverified_morphology_cannot_supply_status(self):
        h = Historian()
        h.morphology_valid = False
        out = self.call(h)
        self.assertIsNone(out["morphology_native_status"])

    def test_exact_date_pair_resolves(self):
        out = self.call(historical_date="2025-09-15", live_date="2026-09-15")
        self.assertEqual(out["selection_mode"], "EXACT_CALENDAR_PAIR")
        self.assertTrue(out["alignment"]["calendar_lock_native_verified"])

    def test_nonmatching_dates_return_unknown(self):
        out = self.call(historical_date="2025-09-16", live_date="2026-09-16")
        self.assertEqual(out["status"], "COMPARISON_CONTEXT_UNKNOWN")

    def test_invalid_calendar_lock_rejected(self):
        for dates in [
            ("2025-09-15", "2026-09-16"),
            ("2026-09-15", "2025-09-15"),
            ("2026-09-15", "2026-09-15"),
            ("2025-02-30", "2026-02-28")
        ]:
            with self.subTest(dates=dates), self.assertRaises(ValueError):
                self.call(historical_date=dates[0], live_date=dates[1])

    def test_partial_date_pair_rejected(self):
        with self.assertRaises(ValueError):
            self.call(historical_date="2025-09-15")
        with self.assertRaises(ValueError):
            self.call(live_date="2026-09-15")

    def test_cross_relation_inventory_rejected(self):
        with self.assertRaises(ValueError):
            self.call(store=Store(migration_wall_snapshots=[
                {"relation_id": "another", "secret": "private"}]))
        with self.assertRaises(ValueError):
            self.call(store=Store(relations=[{"relation_id": "another"}]))

    def test_source_private_payload_redacted(self):
        phrase="secret-person-data"
        out = self.call(store=Store(migration_wall_snapshots=[
            {"relation_id":"rel","secret":phrase}]))
        self.assertNotIn(phrase, str(out))

    def test_cross_relation_native_alignment_fails_closed(self):
        h=Historian()
        h.alignments[0]["relation_id"]="another"
        out=self.call(h)
        self.assertEqual(out["status"], "COMPARISON_ALIGNMENT_UNVERIFIED")

    def test_unknown_coordinates_are_not_zero(self):
        out=self.call()
        self.assertNotIn({"coordinate": "S.value", "gap": 0}, out["numeric_gaps"])
        self.assertFalse(out["source_inventory_complete"])
        self.assertFalse(out["global_historical_and_live_heads_verified"])

    def test_no_replay_writeback_or_hindsight(self):
        h=Historian()
        out=self.call(h)
        self.assertFalse(out["authority"]["executes_replay_or_recalibration"])
        self.assertFalse(out["authority"]["mutates_evidence_or_lineage"])
        self.assertFalse(out["phase_shift_applied"])
        self.assertFalse(out["outcome_hindsight_imported"])
        self.assertTrue(all("calculate_" not in name for name in h.calls))

    def test_canonical_report_obligation_order_preserved(self):
        out=self.call()
        self.assertEqual(len(out["obligations"]),7)
        self.assertEqual([x["name"] for x in out["obligations"]],
                         ["historical_state_at_cutoff","live_state_at_matching_cutoff",
                          "calendar_locked_alignment","state_delta","gap_inventory",
                          "gap_velocity","morphology_comparison"])

    def test_invalid_command_scope_fails_before_queries(self):
        store=Store()
        for value in ("recalculate","",None,"Run Naughty Test"):
            with self.assertRaises(ValueError):
                self.call(store=store,command=value)
        for value in ("","has space","x"*129,None):
            with self.assertRaises(ValueError):
                self.call(store=store,relation_id=value)
        self.assertEqual(store.calls, [])

    def test_ui_route_guard_and_exact_request_fields(self):
        s=Path("server_runtime.py").read_text(encoding="utf-8")
        start=s.index("    def _relational_post(")
        end=s.index("    def ",start+8)
        section=s[start:end]
        self.assertIn("if not self._relational_mutation_allowed():",section)
        self.assertIn('if route == "/api/relational/historian/historical-live/compare":',section)
        self.assertIn('{"command", "relation_id"}',section)
        self.assertIn('{"command", "relation_id", "historical_date", "live_date"}',section)


if __name__ == "__main__":
    unittest.main()
