"""GAP-011 synthetic numerical captures, not historical replay evidence."""
import unittest
from services.migrations.msc_numeric_golden_replay_comparison import (
    MANIFEST_SCHEMA, compare_numeric_golden_replay,
)

BUILD = "b"*64


def row(**kw):
    return dict(fixture_id="sample", calibration_version="LT-RS-CAL-0.8",
                semantic_schema="schema", input_sha256="a"*64,
                replay_horizon="2026-09-15T16:00:00-05:00",
                event_time="2026-09-15T12:00:00-05:00",
                available_at="2026-09-15T12:30:00-05:00", source_ref="local-capture") | kw


def golden(**kw):
    return row(metrics={"metric": {"expected": "1.25", "absolute_tolerance": "0.05",
                                   "tolerance_ref": "synthetic-owner-tolerance"}}) | kw


def native(**kw):
    return row(metrics={"metric": "1.30"}, native_build_sha256=BUILD) | kw


def manifest(role, rows, **kw):
    return dict(schema=MANIFEST_SCHEMA, role=role, project_id="project",
                capture_ref="local-manifest", fixtures=rows) | kw


def compare(g=None, n=None, build=BUILD):
    return compare_numeric_golden_replay(
        golden_manifest=manifest("HISTORICAL_GOLDEN", [golden()] if g is None else g),
        native_manifest=manifest("NATIVE_REPLAY_CAPTURE", [native()] if n is None else n),
        expected_native_build_sha256=build)


class NumericGoldenReplayTests(unittest.TestCase):
    def test_missing_captures(self):
        r = compare_numeric_golden_replay()
        self.assertEqual(r["gap_status"], "OPEN_NUMERIC_FORMULA_PARITY_LIMITATION")
        self.assertIsNone(r["golden_inventory"])
        self.assertFalse(r["all_supplied_fixtures_within_tolerance"])

    def test_exact_boundary_match_not_parity(self):
        r = compare()
        self.assertTrue(r["all_supplied_fixtures_within_tolerance"])
        self.assertEqual(r["comparisons"][0]["metrics"][0]["absolute_drift"], "0.05")
        for key in ("source_authenticity_verified", "input_identity_verified",
                    "native_build_identity_verified", "tolerance_authority_verified",
                    "historical_coverage_verified", "replay_executed", "formula_reconstructed",
                    "numeric_formula_parity_verified", "calibration_promotion_eligible",
                    "calibration_promoted"):
            self.assertFalse(r[key])

    def test_numeric_drift(self):
        r = compare(n=[native(metrics={"metric": "1.31"})])
        self.assertEqual(r["numeric_drift_fixture_count"], 1)
        self.assertEqual(r["comparisons"][0]["metrics"][0]["absolute_drift"], "0.06")

    def test_negative_drift_absolute(self):
        r = compare(n=[native(metrics={"metric": "1.19"})])
        self.assertEqual(r["comparisons"][0]["metrics"][0]["absolute_drift"], "0.06")

    def test_missing_or_extra_fixture_unresolved(self):
        for g, n in (([], [native()]), ([golden()], [])):
            r = compare(g, n)
            self.assertEqual(r["unresolved_fixture_count"], 1)
            self.assertFalse(r["all_supplied_fixtures_within_tolerance"])

    def test_binding_conflict(self):
        for kw in ({"calibration_version": "v-other"}, {"semantic_schema": "other"},
                   {"input_sha256": "c"*64}, {"replay_horizon": "2026-09-15T17:00:00-05:00"}):
            self.assertEqual(compare(n=[native(**kw)])["comparisons"][0]["status"],
                             "SOURCE_BINDING_CONFLICT")

    def test_build_conflict_and_missing_binding(self):
        for build in ("c"*64, None):
            self.assertEqual(compare(build=build)["comparisons"][0]["status"],
                             "NATIVE_BUILD_UNBOUND_OR_CONFLICT")

    def test_late_capture_excluded(self):
        kw = {"available_at": "2026-09-15T17:00:00-05:00"}
        r = compare([golden(**kw)], [native(**kw)])
        self.assertEqual(r["comparisons"][0]["status"], "OUTSIDE_HISTORICAL_HORIZON")

    def test_metric_scope_conflict(self):
        r = compare(n=[native(metrics={"different": "1.25"})])
        self.assertEqual(r["comparisons"][0]["status"], "METRIC_SCOPE_CONFLICT")

    def test_required_explicit_tolerances(self):
        for metric in ({"expected": "1.25"}, {"expected": "1.25", "absolute_tolerance": "-1",
                                            "tolerance_ref": "local"},
                       {"expected": "1.25", "absolute_tolerance": "0", "tolerance_ref": ""}):
            with self.assertRaises(ValueError):
                compare(g=[golden(metrics={"metric": metric})])

    def test_reject_nonfinite_or_unbounded_values(self):
        for value in (True, 1.25, "NaN", "Infinity", "1e9", "9"*25):
            with self.subTest(value=value), self.assertRaises(ValueError):
                compare(n=[native(metrics={"metric": value})])

    def test_duplicate_and_cross_project_rejected(self):
        with self.assertRaises(ValueError):
            compare(g=[golden(), golden()])
        with self.assertRaises(ValueError):
            compare_numeric_golden_replay(
                golden_manifest=manifest("HISTORICAL_GOLDEN", [golden()]),
                native_manifest=manifest("NATIVE_REPLAY_CAPTURE", [native()], project_id="other"))

    def test_invalid_timestamps_and_payload_rejected(self):
        for kw in ({"available_at": "2026-09-15T01:00:00-05:00"},
                   {"event_time": "2026-09-15T12:00:00"}, {"raw_input": "private"}):
            with self.assertRaises(ValueError):
                compare(n=[native(**kw)])

    def test_equivalent_timezone_and_order_normalization(self):
        g2, n2 = golden(fixture_id="second"), native(fixture_id="second")
        a = compare([golden(), g2], [native(), n2])
        b = compare([g2, golden()], [n2, native(replay_horizon="2026-09-15T21:00:00+00:00")])
        self.assertEqual(a["native_inventory"]["manifest_claim_sha256"],
                         b["native_inventory"]["manifest_claim_sha256"])
        self.assertTrue(b["all_supplied_fixtures_within_tolerance"])
