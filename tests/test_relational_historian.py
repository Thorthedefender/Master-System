import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_relational_eod import RelationalEODCoordinator
from services.relational.msc_relational_historian import RelationalHistorian
from services.relational.msc_relational_runtime import RelationalRuntimeController


class RelationalHistorianTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(Path(self.temp.name) / "rel.sqlite3")
        relation = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
        )
        self.relation_id = relation["relation_id"]
        self.eod = RelationalEODCoordinator(
            self.store,
            runtime=None,
        )
        self.historian = RelationalHistorian(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def add_event(
        self,
        suffix,
        episode,
        channel="telegram",
        domain=None,
        available_to_engine_at=None,
        runtime_eligible=True,
        event_origin="native",
        event_date="2026-09-15",
        actor_person_id=None,
        target_person_id=None,
        coverage=None,
        modality="message",
    ):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"artifact-{episode}",
            source_revision_id="v1",
            evidence_unit_id=f"unit-{suffix}",
            episode_id=episode,
            source_tier="tier1",
            modality=modality,
            channel=channel,
            actor_person_id=actor_person_id,
            target_person_id=target_person_id,
            event_time=(
                f"{event_date}T12:{int(suffix):02d}:00-05:00"
            ),
            available_to_engine_at=(
                available_to_engine_at
                or f"{event_date}T12:{int(suffix):02d}:00-05:00"
            ),
            event_origin=event_origin,
            runtime_eligible=runtime_eligible,
            summary=f"event {suffix}",
            coverage=(
                coverage
                if coverage is not None
                else {
                    "message_visible": True,
                    "timing_exact": True,
                }
            ),
        )
        if domain:
            self.store.record_action_observation(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                domain=domain,
                observed_or_received="observed",
                confidence=0.9,
            )
        return event

    def freeze_date(self, *, source_horizon_sequence=0):
        metadata = {
            "formal_close_is_immutable": True,
            "same_day_reclose_mutation_allowed": False,
            "later_recovered_same_day_evidence":
                "historical_addendum_only",
        }
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO relational_formal_eod_freezes(
                    freeze_id,relation_id,close_date,close_id,
                    snapshot_id,runtime_run_id,source_horizon_sequence,
                    source_horizon_json,snapshot_sha256,freeze_sha256,
                    status,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    "freeze-2026-09-15",
                    self.relation_id,
                    "2026-09-15",
                    "close-2026-09-15",
                    "snapshot-2026-09-15",
                    "run-2026-09-15",
                    int(source_horizon_sequence),
                    '{"ingest_sequence": %d}'
                    % int(source_horizon_sequence),
                    "snapshot-sha-2026-09-15",
                    "freeze-sha-2026-09-15",
                    "FROZEN",
                    __import__("json").dumps(metadata, sort_keys=True),
                    "2026-09-15T23:59:59-05:00",
                ),
            )

    def add_snapshot(
        self,
        *,
        year,
        month=9,
        day=22,
        kind="live",
        model_epoch=None,
        measurement_architecture="MSC-MUAC-0.3_R6",
        coordinates=None,
        immutable=True,
    ):
        return self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind=kind,
            as_of_time=(
                f"{year:04d}-{month:02d}-{day:02d}"
                "T12:00:00-05:00"
            ),
            coordinates=(
                coordinates
                if coordinates is not None
                else [
                    {
                        "node_key": "C",
                        "coordinate_key": "value",
                        "value": 50,
                        "live_value": 50,
                        "confidence": 0.8,
                        "observability": "observed",
                        "source_type": "derived",
                        "status": "active",
                    }
                ]
            ),
            model_epoch=model_epoch or f"epoch-{year}",
            measurement_architecture=measurement_architecture,
            immutable=immutable,
        )

    def add_calendar_alignment(
        self,
        *,
        day=22,
        historical_coordinates=None,
        current_coordinates=None,
        historical_measurement_architecture="MSC-MUAC-0.2",
        current_measurement_architecture="MSC-MUAC-0.3_R6",
    ):
        historical = self.add_snapshot(
            year=2025,
            day=day,
            kind="migration",
            measurement_architecture=(
                historical_measurement_architecture
            ),
            coordinates=historical_coordinates,
        )
        current = self.add_snapshot(
            year=2026,
            day=day,
            kind="live",
            measurement_architecture=(
                current_measurement_architecture
            ),
            coordinates=current_coordinates,
        )
        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date=f"2025-09-{day:02d}",
            current_calendar_date=f"2026-09-{day:02d}",
        )
        return historical, current, alignment

    def add_calendar_gap(
        self,
        *,
        day,
        historical_value,
        current_value,
        historical_measurement_architecture="MSC-MUAC-0.2",
        current_measurement_architecture="MSC-MUAC-0.3_R6",
        historical_coordinates=None,
        current_coordinates=None,
    ):
        if historical_coordinates is None:
            historical_coordinates = [
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": historical_value,
                    "live_value": historical_value,
                    "confidence": 0.8,
                    "observability": (
                        "observed"
                        if historical_value is not None
                        else "unknown"
                    ),
                    "source_type": "derived",
                    "status": (
                        "active"
                        if historical_value is not None
                        else "unknown"
                    ),
                }
            ]
        if current_coordinates is None:
            current_coordinates = [
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": current_value,
                    "live_value": current_value,
                    "confidence": 0.8,
                    "observability": (
                        "observed"
                        if current_value is not None
                        else "unknown"
                    ),
                    "source_type": "derived",
                    "status": (
                        "active"
                        if current_value is not None
                        else "unknown"
                    ),
                }
            ]
        historical = self.add_snapshot(
            year=2025,
            day=day,
            kind="migration",
            measurement_architecture=(
                historical_measurement_architecture
            ),
            coordinates=historical_coordinates,
        )
        current = self.add_snapshot(
            year=2026,
            day=day,
            kind="live",
            measurement_architecture=(
                current_measurement_architecture
            ),
            coordinates=current_coordinates,
        )
        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date=f"2025-09-{day:02d}",
            current_calendar_date=f"2026-09-{day:02d}",
        )
        gap = self.historian.calculate_calendar_gap(
            relation_id=self.relation_id,
            alignment_id=alignment["alignment_id"],
        )
        return historical, current, alignment, gap

    def test_calendar_locked_alignment_matches_same_month_day_across_eras(self):
        historical = self.add_snapshot(
            year=2025,
            kind="migration",
            measurement_architecture="MSC-MUAC-0.2",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 40,
                    "live_value": 40,
                    "confidence": 0.7,
                    "observability": "observed",
                    "source_type": "derived",
                    "status": "active",
                }
            ],
        )
        current = self.add_snapshot(
            year=2026,
            kind="live",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 55,
                    "live_value": 55,
                    "confidence": 0.9,
                    "observability": "observed",
                    "source_type": "derived",
                    "status": "active",
                },
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": None,
                    "live_value": None,
                    "confidence": 0.4,
                    "observability": "unknown",
                    "source_type": "derived",
                    "status": "unknown",
                },
            ],
        )

        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )
        repeat = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )

        self.assertEqual(
            alignment["status"],
            "ALIGNED_CALENDAR_LOCK",
        )
        self.assertEqual(alignment["calendar_key"], "09-22")
        self.assertEqual(
            alignment["historical_model_epoch"],
            "epoch-2025",
        )
        self.assertEqual(
            alignment["current_model_epoch"],
            "epoch-2026",
        )
        self.assertEqual(
            alignment["historical_measurement_architecture"],
            "MSC-MUAC-0.2",
        )
        self.assertEqual(
            alignment["current_measurement_architecture"],
            "MSC-MUAC-0.3_R6",
        )
        self.assertEqual(
            alignment["shared_coordinate_keys"],
            ["C.value"],
        )
        self.assertEqual(
            alignment["historical_only_coordinate_keys"],
            [],
        )
        self.assertEqual(
            alignment["current_only_coordinate_keys"],
            ["Aff.value"],
        )
        self.assertFalse(
            alignment["metadata"]["phase_shift_applied"]
        )
        self.assertFalse(
            alignment["metadata"]["gap_calculation_performed"]
        )
        self.assertFalse(
            alignment["metadata"]["gap_velocity_performed"]
        )
        self.assertFalse(
            alignment["metadata"]["morphology_comparison_performed"]
        )
        self.assertTrue(
            alignment["metadata"]["partial_coordinate_coverage_allowed"]
        )
        self.assertTrue(alignment["verification"]["ok"])
        self.assertEqual(
            repeat["alignment_id"],
            alignment["alignment_id"],
        )
        self.assertTrue(repeat["deduplicated"])

    def test_calendar_locked_alignment_rejects_silent_phase_shift(self):
        historical = self.add_snapshot(
            year=2025,
            month=9,
            day=22,
            kind="migration",
        )
        current = self.add_snapshot(
            year=2026,
            month=9,
            day=23,
            kind="live",
        )
        with self.assertRaisesRegex(
            ValueError,
            "same calendar month-day",
        ):
            self.historian.align_calendar_locked_states(
                relation_id=self.relation_id,
                historical_snapshot_id=historical["snapshot_id"],
                current_snapshot_id=current["snapshot_id"],
                historical_calendar_date="2025-09-22",
                current_calendar_date="2026-09-23",
            )
        self.assertEqual(
            self.historian.list_calendar_alignments(
                self.relation_id
            ),
            [],
        )

    def test_calendar_locked_alignment_requires_snapshot_date_identity(self):
        historical = self.add_snapshot(
            year=2025,
            month=9,
            day=22,
            kind="migration",
        )
        current = self.add_snapshot(
            year=2026,
            month=9,
            day=22,
            kind="live",
        )
        with self.assertRaisesRegex(
            ValueError,
            "historical snapshot date does not match supplied calendar date",
        ):
            self.historian.align_calendar_locked_states(
                relation_id=self.relation_id,
                historical_snapshot_id=historical["snapshot_id"],
                current_snapshot_id=current["snapshot_id"],
                historical_calendar_date="2025-09-21",
                current_calendar_date="2026-09-21",
            )

    def test_calendar_locked_alignment_preserves_snapshot_values_and_lanes(self):
        historical = self.add_snapshot(
            year=2025,
            kind="migration",
            model_epoch="historical-epoch",
        )
        current = self.add_snapshot(
            year=2026,
            kind="live",
            model_epoch="live-epoch",
        )
        historical_before = self.store.get_snapshot(
            historical["snapshot_id"]
        )
        current_before = self.store.get_snapshot(
            current["snapshot_id"]
        )

        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )

        self.assertEqual(
            self.store.get_snapshot(historical["snapshot_id"]),
            historical_before,
        )
        self.assertEqual(
            self.store.get_snapshot(current["snapshot_id"]),
            current_before,
        )
        self.assertEqual(
            alignment["historical_model_epoch"],
            "historical-epoch",
        )
        self.assertEqual(
            alignment["current_model_epoch"],
            "live-epoch",
        )
        self.assertFalse(
            alignment["metadata"]["historical_lane_mutated"]
        )
        self.assertFalse(
            alignment["metadata"]["live_lane_mutated"]
        )
        self.assertFalse(
            alignment["metadata"]["outcome_fit_calibration_performed"]
        )

    def test_calendar_alignment_verification_detects_snapshot_tamper(self):
        historical = self.add_snapshot(
            year=2025,
            kind="migration",
        )
        current = self.add_snapshot(
            year=2026,
            kind="live",
        )
        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE snapshot_coordinates
                SET live_value=999
                WHERE snapshot_id=?
                  AND node_key='C'
                  AND coordinate_key='value'
                """,
                (historical["snapshot_id"],),
            )
        verification = self.historian.verify_calendar_alignment(
            alignment["alignment_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "historical_snapshot_hash_mismatch",
            verification["errors"],
        )

    def test_calendar_alignment_verification_detects_record_tamper(self):
        historical = self.add_snapshot(
            year=2025,
            kind="migration",
        )
        current = self.add_snapshot(
            year=2026,
            kind="live",
        )
        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calendar_alignments
                SET alignment_fingerprint='tampered'
                WHERE alignment_id=?
                """,
                (alignment["alignment_id"],),
            )
        verification = self.historian.verify_calendar_alignment(
            alignment["alignment_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "alignment_fingerprint_mismatch",
            verification["errors"],
        )

    def test_calendar_gap_calculates_only_supported_same_key_numeric_values(self):
        historical = self.add_snapshot(
            year=2025,
            kind="migration",
            measurement_architecture="MSC-MUAC-0.2",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 40,
                    "live_value": 40,
                    "confidence": 0.8,
                    "observability": "observed",
                    "source_type": "derived",
                    "status": "active",
                },
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": None,
                    "live_value": None,
                    "confidence": 0.4,
                    "observability": "unknown",
                    "source_type": "derived",
                    "status": "unknown",
                },
            ],
        )
        current = self.add_snapshot(
            year=2026,
            kind="live",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 55,
                    "live_value": 55,
                    "confidence": 0.9,
                    "observability": "observed",
                    "source_type": "derived",
                    "status": "active",
                },
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 70,
                    "live_value": 70,
                    "confidence": 0.8,
                    "observability": "observed",
                    "source_type": "derived",
                    "status": "active",
                },
                {
                    "node_key": "R",
                    "coordinate_key": "traffic",
                    "value": 12,
                    "live_value": 12,
                    "confidence": 0.7,
                    "observability": "observed",
                    "source_type": "derived",
                    "status": "active",
                },
            ],
        )
        historical_before = self.store.get_snapshot(
            historical["snapshot_id"]
        )
        current_before = self.store.get_snapshot(
            current["snapshot_id"]
        )
        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )

        gap = self.historian.calculate_calendar_gap(
            relation_id=self.relation_id,
            alignment_id=alignment["alignment_id"],
        )
        repeat = self.historian.calculate_calendar_gap(
            relation_id=self.relation_id,
            alignment_id=alignment["alignment_id"],
        )

        self.assertEqual(gap["status"], "GAP_PARTIAL")
        self.assertEqual(
            gap["numeric_coordinate_keys"],
            ["C.value"],
        )
        self.assertEqual(
            gap["unresolved_coordinate_keys"],
            ["Aff.value", "R.traffic"],
        )
        results = {
            item["coordinate_key"]: item
            for item in gap["coordinate_results"]
        }
        self.assertEqual(
            results["C.value"]["gap"],
            15.0,
        )
        self.assertEqual(
            results["C.value"]["status"],
            "NUMERIC_GAP",
        )
        self.assertIsNone(results["Aff.value"]["gap"])
        self.assertEqual(
            results["Aff.value"]["status"],
            "HISTORICAL_VALUE_UNAVAILABLE",
        )
        self.assertIsNone(results["R.traffic"]["gap"])
        self.assertEqual(
            results["R.traffic"]["status"],
            "HISTORICAL_COORDINATE_MISSING",
        )
        self.assertEqual(
            gap["historical_measurement_architecture"],
            "MSC-MUAC-0.2",
        )
        self.assertEqual(
            gap["current_measurement_architecture"],
            "MSC-MUAC-0.3_R6",
        )
        self.assertFalse(
            gap["metadata"][
                "cross_architecture_conversion_applied"
            ]
        )
        self.assertFalse(
            gap["metadata"]["gap_velocity_performed"]
        )
        self.assertFalse(
            gap["metadata"]["morphology_comparison_performed"]
        )
        self.assertTrue(gap["verification"]["ok"])
        self.assertEqual(
            self.store.get_snapshot(historical["snapshot_id"]),
            historical_before,
        )
        self.assertEqual(
            self.store.get_snapshot(current["snapshot_id"]),
            current_before,
        )
        self.assertEqual(repeat["gap_id"], gap["gap_id"])
        self.assertTrue(repeat["deduplicated"])

    def test_calendar_gap_unavailable_when_no_shared_numeric_value_exists(self):
        historical = self.add_snapshot(
            year=2025,
            kind="migration",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": None,
                    "live_value": None,
                    "confidence": 0.4,
                    "observability": "unknown",
                    "source_type": "derived",
                    "status": "unknown",
                }
            ],
        )
        current = self.add_snapshot(
            year=2026,
            kind="live",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": None,
                    "live_value": None,
                    "confidence": 0.4,
                    "observability": "unknown",
                    "source_type": "derived",
                    "status": "unknown",
                }
            ],
        )
        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )
        gap = self.historian.calculate_calendar_gap(
            relation_id=self.relation_id,
            alignment_id=alignment["alignment_id"],
        )
        self.assertEqual(gap["status"], "GAP_UNAVAILABLE")
        self.assertEqual(gap["numeric_coordinate_keys"], [])
        self.assertEqual(
            gap["unresolved_coordinate_keys"],
            ["C.value"],
        )
        self.assertEqual(
            gap["coordinate_results"][0]["status"],
            "BOTH_VALUES_UNAVAILABLE",
        )
        self.assertIsNone(
            gap["coordinate_results"][0]["gap"]
        )

    def test_calendar_gap_fails_closed_on_invalid_alignment(self):
        historical = self.add_snapshot(
            year=2025,
            kind="migration",
        )
        current = self.add_snapshot(
            year=2026,
            kind="live",
        )
        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calendar_alignments
                SET alignment_fingerprint='tampered'
                WHERE alignment_id=?
                """,
                (alignment["alignment_id"],),
            )
        with self.assertRaisesRegex(
            ValueError,
            "calendar alignment verification failed",
        ):
            self.historian.calculate_calendar_gap(
                relation_id=self.relation_id,
                alignment_id=alignment["alignment_id"],
            )
        self.assertEqual(
            self.historian.list_gap_calculations(
                self.relation_id
            ),
            [],
        )

    def test_calendar_gap_verification_detects_source_and_record_tamper(self):
        historical = self.add_snapshot(
            year=2025,
            kind="migration",
        )
        current = self.add_snapshot(
            year=2026,
            kind="live",
        )
        alignment = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical["snapshot_id"],
            current_snapshot_id=current["snapshot_id"],
            historical_calendar_date="2025-09-22",
            current_calendar_date="2026-09-22",
        )
        gap = self.historian.calculate_calendar_gap(
            relation_id=self.relation_id,
            alignment_id=alignment["alignment_id"],
        )

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE snapshot_coordinates
                SET value_json='99'
                WHERE snapshot_id=?
                  AND node_key='C'
                  AND coordinate_key='value'
                """,
                (current["snapshot_id"],),
            )
        verification = self.historian.verify_gap_calculation(
            gap["gap_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "calendar_alignment_invalid",
            verification["errors"],
        )
        self.assertIn(
            "current_snapshot_hash_mismatch",
            verification["errors"],
        )
        self.assertIn(
            "coordinate_results_mismatch",
            verification["errors"],
        )

        historical_2 = self.add_snapshot(
            year=2024,
            kind="migration",
        )
        current_2 = self.add_snapshot(
            year=2026,
            kind="live",
        )
        alignment_2 = self.historian.align_calendar_locked_states(
            relation_id=self.relation_id,
            historical_snapshot_id=historical_2["snapshot_id"],
            current_snapshot_id=current_2["snapshot_id"],
            historical_calendar_date="2024-09-22",
            current_calendar_date="2026-09-22",
        )
        gap_2 = self.historian.calculate_calendar_gap(
            relation_id=self.relation_id,
            alignment_id=alignment_2["alignment_id"],
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_gap_calculations
                SET gap_fingerprint='tampered'
                WHERE gap_id=?
                """,
                (gap_2["gap_id"],),
            )
        verification_2 = (
            self.historian.verify_gap_calculation(
                gap_2["gap_id"]
            )
        )
        self.assertFalse(verification_2["ok"])
        self.assertIn(
            "gap_fingerprint_mismatch",
            verification_2["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing gap readback verification failed",
        ):
            self.historian.calculate_calendar_gap(
                relation_id=self.relation_id,
                alignment_id=alignment_2["alignment_id"],
            )

    def test_gap_velocity_matches_delta_current_minus_delta_historical(self):
        prior_h, prior_c, _, prior_gap = self.add_calendar_gap(
            day=22,
            historical_value=40,
            current_value=55,
        )
        later_h, later_c, _, later_gap = self.add_calendar_gap(
            day=23,
            historical_value=42,
            current_value=60,
        )
        prior_h_before = self.store.get_snapshot(
            prior_h["snapshot_id"]
        )
        prior_c_before = self.store.get_snapshot(
            prior_c["snapshot_id"]
        )
        later_h_before = self.store.get_snapshot(
            later_h["snapshot_id"]
        )
        later_c_before = self.store.get_snapshot(
            later_c["snapshot_id"]
        )

        velocity = self.historian.calculate_gap_velocity(
            relation_id=self.relation_id,
            prior_gap_id=prior_gap["gap_id"],
            later_gap_id=later_gap["gap_id"],
        )
        repeat = self.historian.calculate_gap_velocity(
            relation_id=self.relation_id,
            prior_gap_id=prior_gap["gap_id"],
            later_gap_id=later_gap["gap_id"],
        )

        self.assertEqual(
            velocity["status"],
            "GAP_VELOCITY_COMPLETE",
        )
        self.assertEqual(
            velocity["numeric_coordinate_keys"],
            ["C.value"],
        )
        result = velocity["coordinate_results"][0]
        self.assertEqual(result["prior_gap"], 15.0)
        self.assertEqual(result["later_gap"], 18.0)
        self.assertEqual(
            result["delta_historical"],
            2.0,
        )
        self.assertEqual(result["delta_current"], 5.0)
        self.assertEqual(result["gap_velocity"], 3.0)
        self.assertEqual(
            result["gap_velocity"],
            result["later_gap"] - result["prior_gap"],
        )
        self.assertFalse(
            velocity["metadata"][
                "normalization_per_day_applied"
            ]
        )
        self.assertEqual(
            velocity["metadata"]["historical_span_days"],
            1,
        )
        self.assertEqual(
            velocity["metadata"]["current_span_days"],
            1,
        )
        self.assertFalse(
            velocity["metadata"][
                "cross_era_architecture_conversion_applied"
            ]
        )
        self.assertFalse(
            velocity["metadata"]["morphology_comparison_performed"]
        )
        self.assertTrue(velocity["verification"]["ok"])
        self.assertEqual(
            repeat["velocity_id"],
            velocity["velocity_id"],
        )
        self.assertTrue(repeat["deduplicated"])
        self.assertEqual(
            self.store.get_snapshot(prior_h["snapshot_id"]),
            prior_h_before,
        )
        self.assertEqual(
            self.store.get_snapshot(prior_c["snapshot_id"]),
            prior_c_before,
        )
        self.assertEqual(
            self.store.get_snapshot(later_h["snapshot_id"]),
            later_h_before,
        )
        self.assertEqual(
            self.store.get_snapshot(later_c["snapshot_id"]),
            later_c_before,
        )

    def test_gap_velocity_preserves_unresolved_gap_series(self):
        prior_historical = [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 40,
                "live_value": 40,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
            {
                "node_key": "Aff",
                "coordinate_key": "value",
                "value": None,
                "live_value": None,
                "confidence": 0.4,
                "observability": "unknown",
                "source_type": "derived",
                "status": "unknown",
            },
        ]
        prior_current = [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 55,
                "live_value": 55,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
            {
                "node_key": "Aff",
                "coordinate_key": "value",
                "value": 70,
                "live_value": 70,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
        ]
        later_historical = [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 42,
                "live_value": 42,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
            {
                "node_key": "Aff",
                "coordinate_key": "value",
                "value": 65,
                "live_value": 65,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
        ]
        later_current = [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 60,
                "live_value": 60,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
            {
                "node_key": "Aff",
                "coordinate_key": "value",
                "value": 74,
                "live_value": 74,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
        ]
        _, _, _, prior_gap = self.add_calendar_gap(
            day=22,
            historical_value=40,
            current_value=55,
            historical_coordinates=prior_historical,
            current_coordinates=prior_current,
        )
        _, _, _, later_gap = self.add_calendar_gap(
            day=23,
            historical_value=42,
            current_value=60,
            historical_coordinates=later_historical,
            current_coordinates=later_current,
        )

        velocity = self.historian.calculate_gap_velocity(
            relation_id=self.relation_id,
            prior_gap_id=prior_gap["gap_id"],
            later_gap_id=later_gap["gap_id"],
        )
        results = {
            item["coordinate_key"]: item
            for item in velocity["coordinate_results"]
        }
        self.assertEqual(
            velocity["status"],
            "GAP_VELOCITY_PARTIAL",
        )
        self.assertEqual(
            velocity["numeric_coordinate_keys"],
            ["C.value"],
        )
        self.assertEqual(
            velocity["unresolved_coordinate_keys"],
            ["Aff.value"],
        )
        self.assertEqual(
            results["Aff.value"]["status"],
            "PRIOR_GAP_UNAVAILABLE",
        )
        self.assertIsNone(
            results["Aff.value"]["gap_velocity"]
        )
        self.assertEqual(
            results["C.value"]["gap_velocity"],
            3.0,
        )

    def test_gap_velocity_requires_forward_chronology_and_stable_lane_architecture(self):
        _, _, _, prior_gap = self.add_calendar_gap(
            day=22,
            historical_value=40,
            current_value=55,
        )
        _, _, _, later_gap = self.add_calendar_gap(
            day=23,
            historical_value=42,
            current_value=60,
        )
        with self.assertRaisesRegex(
            ValueError,
            "later gap must be later in both historical and current lanes",
        ):
            self.historian.calculate_gap_velocity(
                relation_id=self.relation_id,
                prior_gap_id=later_gap["gap_id"],
                later_gap_id=prior_gap["gap_id"],
            )

        _, _, _, changed_arch_gap = self.add_calendar_gap(
            day=24,
            historical_value=45,
            current_value=62,
            historical_measurement_architecture=(
                "MSC-MUAC-0.3_R6"
            ),
        )
        with self.assertRaisesRegex(
            ValueError,
            "historical lane measurement architecture changed",
        ):
            self.historian.calculate_gap_velocity(
                relation_id=self.relation_id,
                prior_gap_id=later_gap["gap_id"],
                later_gap_id=changed_arch_gap["gap_id"],
            )

    def test_gap_velocity_verification_detects_tamper_and_blocks_dedupe(self):
        _, _, _, prior_gap = self.add_calendar_gap(
            day=22,
            historical_value=40,
            current_value=55,
        )
        _, _, _, later_gap = self.add_calendar_gap(
            day=23,
            historical_value=42,
            current_value=60,
        )
        velocity = self.historian.calculate_gap_velocity(
            relation_id=self.relation_id,
            prior_gap_id=prior_gap["gap_id"],
            later_gap_id=later_gap["gap_id"],
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_gap_velocities
                SET velocity_fingerprint='tampered'
                WHERE velocity_id=?
                """,
                (velocity["velocity_id"],),
            )
        verification = self.historian.verify_gap_velocity(
            velocity["velocity_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "velocity_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing velocity readback verification failed",
        ):
            self.historian.calculate_gap_velocity(
                relation_id=self.relation_id,
                prior_gap_id=prior_gap["gap_id"],
                later_gap_id=later_gap["gap_id"],
            )

    def test_morphology_compares_structure_without_numeric_similarity_score(self):
        historical_coordinates = [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 40,
                "live_value": 40,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
                "ratchet_status": "settled",
                "floor_value": 35,
                "upper_value": 60,
            }
        ]
        current_coordinates = [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 90,
                "live_value": 90,
                "confidence": 0.9,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
                "ratchet_status": "settled",
                "floor_value": 70,
                "upper_value": 95,
            }
        ]
        historical, current, alignment = (
            self.add_calendar_alignment(
                historical_coordinates=historical_coordinates,
                current_coordinates=current_coordinates,
            )
        )
        historical_event = self.add_event(
            "01",
            "hist-pattern",
            domain="affection",
            event_date="2025-09-22",
        )
        current_event = self.add_event(
            "02",
            "current-pattern",
            domain="affection",
            event_date="2026-09-22",
        )
        self.assertNotEqual(
            historical_event["event_id"],
            current_event["event_id"],
        )

        morphology = (
            self.historian.compare_calendar_morphology(
                relation_id=self.relation_id,
                alignment_id=alignment["alignment_id"],
            )
        )
        repeat = self.historian.compare_calendar_morphology(
            relation_id=self.relation_id,
            alignment_id=alignment["alignment_id"],
        )

        self.assertEqual(
            morphology["status"],
            "MORPHOLOGY_STRUCTURAL_MATCH",
        )
        self.assertEqual(
            morphology["state_comparison"]["status"],
            "STRUCTURAL_MATCH",
        )
        self.assertEqual(
            morphology["event_comparison"]["status"],
            "STRUCTURAL_MATCH",
        )
        self.assertFalse(
            morphology["state_comparison"][
                "numeric_similarity_score_computed"
            ]
        )
        self.assertFalse(
            morphology["metadata"][
                "numeric_state_magnitudes_compared"
            ]
        )
        self.assertFalse(
            morphology["metadata"][
                "continuous_action_magnitudes_compared"
            ]
        )
        self.assertFalse(
            morphology["metadata"][
                "formal_selection_inferred"
            ]
        )
        self.assertFalse(
            morphology["metadata"]["consent_inferred"]
        )
        self.assertFalse(
            morphology["metadata"]["hidden_state_inferred"]
        )
        self.assertTrue(morphology["verification"]["ok"])
        self.assertEqual(
            repeat["morphology_id"],
            morphology["morphology_id"],
        )
        self.assertTrue(repeat["deduplicated"])
        self.assertEqual(
            self.store.get_snapshot(historical["snapshot_id"])[
                "coordinates"
            ][0]["value"],
            40,
        )
        self.assertEqual(
            self.store.get_snapshot(current["snapshot_id"])[
                "coordinates"
            ][0]["value"],
            90,
        )

    def test_morphology_reports_state_and_event_structural_differences(self):
        historical_coordinates = [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 40,
                "live_value": 40,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            }
        ]
        current_coordinates = [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 55,
                "live_value": 55,
                "confidence": 0.9,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
            {
                "node_key": "Aff",
                "coordinate_key": "value",
                "value": 70,
                "live_value": 70,
                "confidence": 0.8,
                "observability": "observed",
                "source_type": "derived",
                "status": "active",
            },
        ]
        _, _, alignment = self.add_calendar_alignment(
            historical_coordinates=historical_coordinates,
            current_coordinates=current_coordinates,
        )
        historical_event = self.add_event(
            "01",
            "hist-morph",
            channel="telegram",
            event_date="2025-09-22",
        )
        current_event = self.add_event(
            "02",
            "current-morph",
            channel="telegram",
            event_date="2026-09-22",
        )
        self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=historical_event["event_id"],
            domain="affection",
            observed_or_received="observed",
            response_mode="text",
            escalation=False,
            confidence=0.9,
        )
        self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=current_event["event_id"],
            domain="affection",
            observed_or_received="observed",
            response_mode="sticker",
            escalation=True,
            confidence=0.9,
        )

        morphology = (
            self.historian.compare_calendar_morphology(
                relation_id=self.relation_id,
                alignment_id=alignment["alignment_id"],
            )
        )
        self.assertEqual(
            morphology["status"],
            "MORPHOLOGY_STRUCTURAL_DIFFERENCE",
        )
        self.assertEqual(
            morphology["state_comparison"]["status"],
            "STRUCTURAL_DIFFERENCE",
        )
        self.assertEqual(
            morphology["event_comparison"]["status"],
            "STRUCTURAL_DIFFERENCE",
        )
        self.assertIn(
            "coordinate:Aff.value",
            morphology["state_comparison"][
                "current_only_features"
            ],
        )
        self.assertIn(
            "response_mode:sticker",
            morphology["event_comparison"][
                "current_only_features"
            ],
        )
        self.assertIn(
            "response_mode:text",
            morphology["event_comparison"][
                "historical_only_features"
            ],
        )
        self.assertFalse(
            morphology["metadata"]["outcome_inference_performed"]
        )
        self.assertFalse(
            morphology["metadata"][
                "observed_morphology_is_formal_choice"
            ]
        )

    def test_morphology_preserves_actor_target_directionality(self):
        _, _, alignment = self.add_calendar_alignment(
            day=28,
        )
        historical_event = self.add_event(
            "01",
            "hist-direction",
            event_date="2025-09-28",
            actor_person_id="person-a",
            target_person_id="person-b",
        )
        current_event = self.add_event(
            "02",
            "current-direction",
            event_date="2026-09-28",
            actor_person_id="person-b",
            target_person_id="person-a",
        )
        self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=historical_event["event_id"],
            domain="affection",
            observed_or_received="observed",
            actor_person_id="person-a",
            target_person_id="person-b",
            confidence=0.9,
        )
        self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=current_event["event_id"],
            domain="affection",
            observed_or_received="observed",
            actor_person_id="person-b",
            target_person_id="person-a",
            confidence=0.9,
        )

        morphology = (
            self.historian.compare_calendar_morphology(
                relation_id=self.relation_id,
                alignment_id=alignment["alignment_id"],
            )
        )
        historical_only = morphology["event_comparison"][
            "historical_only_features"
        ]
        current_only = morphology["event_comparison"][
            "current_only_features"
        ]
        self.assertIn(
            "event_direction:person-a->person-b",
            historical_only,
        )
        self.assertIn(
            "event_direction:person-b->person-a",
            current_only,
        )
        self.assertIn(
            "action_direction:person-a->person-b",
            historical_only,
        )
        self.assertIn(
            "action_direction:person-b->person-a",
            current_only,
        )
        self.assertEqual(
            morphology["event_comparison"]["status"],
            "STRUCTURAL_DIFFERENCE",
        )
        self.assertFalse(
            morphology["metadata"]["hidden_state_inferred"]
        )

    def test_morphology_is_partial_without_event_pattern_on_both_eras(self):
        _, _, alignment = self.add_calendar_alignment(
            day=24,
        )
        morphology = (
            self.historian.compare_calendar_morphology(
                relation_id=self.relation_id,
                alignment_id=alignment["alignment_id"],
            )
        )
        self.assertEqual(
            morphology["status"],
            "MORPHOLOGY_PARTIAL",
        )
        self.assertEqual(
            morphology["historical_event_summary"][
                "event_count"
            ],
            0,
        )
        self.assertEqual(
            morphology["current_event_summary"]["event_count"],
            0,
        )
        self.assertTrue(morphology["verification"]["ok"])

    def test_morphology_freezes_knowledge_cutoff_and_versions_late_pattern_evidence(self):
        _, _, alignment = self.add_calendar_alignment(
            day=25,
        )
        self.add_event(
            "01",
            "hist-cutoff",
            event_date="2025-09-25",
        )
        self.add_event(
            "02",
            "current-cutoff",
            event_date="2026-09-25",
        )
        first = self.historian.compare_calendar_morphology(
            relation_id=self.relation_id,
            alignment_id=alignment["alignment_id"],
        )
        first_verification = (
            self.historian.verify_morphology_comparison(
                first["morphology_id"]
            )
        )
        self.assertTrue(first_verification["ok"])

        self.add_event(
            "03",
            "current-late",
            channel="sms",
            event_date="2026-09-25",
        )
        second = self.historian.compare_calendar_morphology(
            relation_id=self.relation_id,
            alignment_id=alignment["alignment_id"],
        )
        self.assertNotEqual(
            second["morphology_id"],
            first["morphology_id"],
        )
        self.assertNotEqual(
            second["current_event_pattern_sha256"],
            first["current_event_pattern_sha256"],
        )
        self.assertTrue(
            self.historian.verify_morphology_comparison(
                first["morphology_id"]
            )["ok"]
        )
        self.assertTrue(second["verification"]["ok"])
        self.assertTrue(
            first["metadata"]["knowledge_cutoff_frozen"]
        )
        self.assertTrue(
            first["metadata"][
                "later_evidence_requires_new_comparison"
            ]
        )

    def test_morphology_excludes_events_not_yet_available_at_knowledge_cutoff(self):
        _, _, alignment = self.add_calendar_alignment(
            day=27,
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-27T17:01:30+00:00",
        ):
            self.add_event(
                "01",
                "hist-knowledge",
                channel="telegram",
                event_date="2025-09-27",
            )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-27T17:02:30+00:00",
        ):
            self.add_event(
                "02",
                "current-knowledge",
                channel="telegram",
                event_date="2026-09-27",
            )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-27T17:03:30+00:00",
        ):
            self.add_event(
                "03",
                "current-future-available",
                channel="sms",
                event_date="2026-09-27",
                available_to_engine_at=(
                    "2026-09-27T12:03:00-05:00"
                ),
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-27T17:02:45+00:00",
        ):
            morphology = (
                self.historian.compare_calendar_morphology(
                    relation_id=self.relation_id,
                    alignment_id=alignment["alignment_id"],
                )
            )
        self.assertEqual(
            morphology["historical_event_summary"][
                "event_count"
            ],
            1,
        )
        self.assertEqual(
            morphology["current_event_summary"][
                "event_count"
            ],
            1,
        )
        self.assertNotIn(
            "channel:sms",
            morphology["current_event_features"],
        )
        self.assertTrue(
            morphology["metadata"][
                "available_to_engine_at_cutoff_enforced"
            ]
        )
        self.assertTrue(
            morphology["metadata"]["ingest_cutoff_enforced"]
        )
        self.assertTrue(morphology["verification"]["ok"])

    def test_morphology_verification_detects_record_tamper(self):
        _, _, alignment = self.add_calendar_alignment(
            day=26,
        )
        self.add_event(
            "01",
            "hist-tamper",
            event_date="2025-09-26",
        )
        self.add_event(
            "02",
            "current-tamper",
            event_date="2026-09-26",
        )
        morphology = (
            self.historian.compare_calendar_morphology(
                relation_id=self.relation_id,
                alignment_id=alignment["alignment_id"],
            )
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_morphology_comparisons
                SET morphology_fingerprint='tampered'
                WHERE morphology_id=?
                """,
                (morphology["morphology_id"],),
            )
        verification = (
            self.historian.verify_morphology_comparison(
                morphology["morphology_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "morphology_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing morphology readback verification failed",
        ):
            self.historian.compare_calendar_morphology(
                relation_id=self.relation_id,
                alignment_id=alignment["alignment_id"],
            )

    def test_negative_control_search_returns_only_declared_controls(self):
        roles = [
            ("case-1", "case", "same-burst"),
            ("negative-1", "negative_control", "control-burst"),
            ("negative-2", "negative_control", "control-burst"),
            ("neutral-1", "neutral_control", "neutral-burst"),
            ("contradiction-1", "contradictory", "contradiction-burst"),
        ]
        for index, (episode, role, independence) in enumerate(
            roles,
            start=1,
        ):
            self.add_event(
                f"0{index}",
                episode,
                domain="affection",
            )
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime="normal",
                domains=["affection"],
                control_role=role,
                independence_key=independence,
            )

        result = self.historian.search_negative_controls(
            relation_id=self.relation_id,
            candidate_key="candidate-r3-threshold",
        )
        self.assertEqual(
            result["status"],
            "NEGATIVE_CONTROLS_FOUND",
        )
        self.assertEqual(result["result_count"], 3)
        self.assertEqual(
            result["independent_control_count"],
            2,
        )
        self.assertEqual(
            {
                item["control_role"]
                for item in result["results"]
            },
            {"negative_control", "neutral_control"},
        )
        self.assertNotIn(
            "contradiction-1",
            result["result_episode_ids"],
        )
        self.assertFalse(
            result["metadata"][
                "correlated_episodes_multiply_control_weight"
            ]
        )
        self.assertFalse(
            result["metadata"][
                "automatic_regime_match_performed"
            ]
        )
        self.assertFalse(
            result["metadata"][
                "contradictory_example_retrieval_performed"
            ]
        )
        self.assertFalse(
            result["metadata"]["calibration_promoted"]
        )
        self.assertTrue(result["verification"]["ok"])

        repeated = self.historian.search_negative_controls(
            relation_id=self.relation_id,
            candidate_key="candidate-r3-threshold",
        )
        self.assertEqual(
            repeated["search_id"],
            result["search_id"],
        )
        self.assertTrue(repeated["deduplicated"])

    def test_negative_control_search_applies_only_explicit_filters(self):
        fixtures = [
            ("normal-aff", "normal", ["affection"]),
            ("travel-aff", "travel", ["affection"]),
            ("normal-romance", "normal", ["romance"]),
        ]
        for index, (episode, regime, domains) in enumerate(
            fixtures,
            start=1,
        ):
            self.add_event(f"0{index}", episode)
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime=regime,
                domains=domains,
                control_role="negative_control",
            )

        result = self.historian.search_negative_controls(
            relation_id=self.relation_id,
            candidate_key="candidate-affection",
            context_regime="normal",
            domain="affection",
        )
        self.assertEqual(
            result["result_episode_ids"],
            ["normal-aff"],
        )
        self.assertEqual(
            result["context_regime"],
            "normal",
        )
        self.assertEqual(result["domain"], "affection")
        self.assertTrue(
            result["metadata"]["explicit_context_filter_only"]
        )
        self.assertTrue(
            result["metadata"]["explicit_domain_filter_only"]
        )
        self.assertFalse(
            result["verification"]["authority"][
                "automatic_regime_match_performed"
            ]
        )

    def test_negative_control_search_freezes_annotation_and_knowledge_cutoff(self):
        self.add_event("01", "control-versioned")
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="control-versioned",
            context_regime="normal",
            control_role="negative_control",
        )
        first = self.historian.search_negative_controls(
            relation_id=self.relation_id,
            candidate_key="candidate-versioned",
        )
        self.assertEqual(first["result_count"], 1)

        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="control-versioned",
            context_regime="normal",
            control_role="case",
            note="later owner reclassification",
        )
        second = self.historian.search_negative_controls(
            relation_id=self.relation_id,
            candidate_key="candidate-versioned",
        )
        self.assertNotEqual(
            second["search_id"],
            first["search_id"],
        )
        self.assertEqual(
            second["status"],
            "NO_NEGATIVE_CONTROLS_FOUND",
        )
        self.assertEqual(second["result_count"], 0)
        self.assertTrue(
            self.historian.verify_negative_control_search(
                first["search_id"]
            )["ok"]
        )
        self.assertTrue(second["verification"]["ok"])
        self.assertTrue(
            first["metadata"]["annotation_version_cutoff_enforced"]
        )

    def test_negative_control_search_excludes_future_available_history(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T17:01:30+00:00",
        ):
            self.add_event(
                "01",
                "available-control",
                available_to_engine_at=(
                    "2026-09-15T12:01:00-05:00"
                ),
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:01:40+00:00",
        ):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="available-control",
                context_regime="normal",
                control_role="negative_control",
            )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T17:03:30+00:00",
        ):
            self.add_event(
                "02",
                "future-control",
                available_to_engine_at=(
                    "2026-09-15T12:03:00-05:00"
                ),
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:03:40+00:00",
        ):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="future-control",
                context_regime="normal",
                control_role="negative_control",
            )

        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:02:00+00:00",
        ):
            result = self.historian.search_negative_controls(
                relation_id=self.relation_id,
                candidate_key="candidate-cutoff",
            )
        self.assertEqual(
            result["result_episode_ids"],
            ["available-control"],
        )
        self.assertTrue(
            result["metadata"][
                "available_to_engine_at_cutoff_enforced"
            ]
        )
        self.assertTrue(
            result["metadata"]["ingest_cutoff_enforced"]
        )

    def test_negative_control_search_includes_runtime_ineligible_history(self):
        self.add_event(
            "01",
            "migrated-control",
            runtime_eligible=False,
            event_origin="migrated_legacy_derivation",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="migrated-control",
            context_regime="historical",
            control_role="negative_control",
        )
        result = self.historian.search_negative_controls(
            relation_id=self.relation_id,
            candidate_key="candidate-history",
        )
        self.assertEqual(
            result["result_episode_ids"],
            ["migrated-control"],
        )
        self.assertEqual(result["result_count"], 1)
        self.assertTrue(result["verification"]["ok"])

    def test_negative_control_search_empty_result_is_explicit(self):
        self.add_event("01", "ordinary-case")
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="ordinary-case",
            context_regime="normal",
            control_role="case",
        )
        result = self.historian.search_negative_controls(
            relation_id=self.relation_id,
            candidate_key="candidate-no-controls",
        )
        self.assertEqual(
            result["status"],
            "NO_NEGATIVE_CONTROLS_FOUND",
        )
        self.assertEqual(result["results"], [])
        self.assertEqual(result["result_count"], 0)
        self.assertEqual(
            result["independent_control_count"],
            0,
        )
        self.assertFalse(
            result["metadata"][
                "search_result_is_calibration_approval"
            ]
        )

    def test_negative_control_search_tamper_blocks_dedupe(self):
        self.add_event("01", "tamper-control")
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="tamper-control",
            context_regime="normal",
            control_role="negative_control",
        )
        result = self.historian.search_negative_controls(
            relation_id=self.relation_id,
            candidate_key="candidate-tamper",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_negative_control_searches
                SET search_fingerprint='tampered'
                WHERE search_id=?
                """,
                (result["search_id"],),
            )
        verification = (
            self.historian.verify_negative_control_search(
                result["search_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "negative_control_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing negative-control search readback verification failed",
        ):
            self.historian.search_negative_controls(
                relation_id=self.relation_id,
                candidate_key="candidate-tamper",
            )

    def test_contradictory_example_search_surfaces_only_declared_contradictions(self):
        roles = [
            ("case-1", "case", "case-anchor"),
            ("negative-1", "negative_control", "control-anchor"),
            ("contradiction-1", "contradictory", "shared-contradiction"),
            ("contradiction-2", "contradictory", "shared-contradiction"),
            ("neutral-1", "neutral_control", "neutral-anchor"),
        ]
        for index, (episode, role, independence) in enumerate(
            roles,
            start=1,
        ):
            self.add_event(
                f"0{index}",
                episode,
                domain="affection",
            )
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime="normal",
                domains=["affection"],
                control_role=role,
                independence_key=independence,
            )

        result = self.historian.search_contradictory_examples(
            relation_id=self.relation_id,
            claim_key="strong-pattern-r3",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTORY_EXAMPLES_FOUND",
        )
        self.assertEqual(result["result_count"], 2)
        self.assertEqual(
            result["independent_contradiction_count"],
            1,
        )
        self.assertEqual(
            {
                item["control_role"]
                for item in result["results"]
            },
            {"contradictory"},
        )
        self.assertEqual(
            set(result["result_episode_ids"]),
            {"contradiction-1", "contradiction-2"},
        )
        self.assertFalse(
            result["metadata"][
                "correlated_episodes_multiply_contradiction_weight"
            ]
        )
        self.assertFalse(
            result["metadata"]["claim_validated"]
        )
        self.assertFalse(
            result["metadata"]["claim_falsified"]
        )
        self.assertTrue(result["verification"]["ok"])

        repeated = self.historian.search_contradictory_examples(
            relation_id=self.relation_id,
            claim_key="strong-pattern-r3",
        )
        self.assertEqual(
            repeated["search_id"],
            result["search_id"],
        )
        self.assertTrue(repeated["deduplicated"])

    def test_contradictory_example_search_applies_only_explicit_filters(self):
        fixtures = [
            ("normal-aff", "normal", ["affection"]),
            ("travel-aff", "travel", ["affection"]),
            ("normal-romance", "normal", ["romance"]),
        ]
        for index, (episode, regime, domains) in enumerate(
            fixtures,
            start=1,
        ):
            self.add_event(f"0{index}", episode)
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime=regime,
                domains=domains,
                control_role="contradictory",
            )

        result = self.historian.search_contradictory_examples(
            relation_id=self.relation_id,
            claim_key="strong-pattern-affection",
            context_regime="normal",
            domain="affection",
        )
        self.assertEqual(
            result["result_episode_ids"],
            ["normal-aff"],
        )
        self.assertEqual(result["context_regime"], "normal")
        self.assertEqual(result["domain"], "affection")
        self.assertTrue(
            result["metadata"]["explicit_context_filter_only"]
        )
        self.assertTrue(
            result["metadata"]["explicit_domain_filter_only"]
        )
        self.assertFalse(
            result["verification"]["authority"][
                "automatic_regime_match_performed"
            ]
        )

    def test_contradictory_example_search_freezes_annotation_cutoff(self):
        self.add_event("01", "versioned-contradiction")
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="versioned-contradiction",
            context_regime="normal",
            control_role="contradictory",
        )
        first = self.historian.search_contradictory_examples(
            relation_id=self.relation_id,
            claim_key="strong-pattern-versioned",
        )
        self.assertEqual(first["result_count"], 1)

        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="versioned-contradiction",
            context_regime="normal",
            control_role="case",
            note="later owner reclassification",
        )
        second = self.historian.search_contradictory_examples(
            relation_id=self.relation_id,
            claim_key="strong-pattern-versioned",
        )
        self.assertNotEqual(
            second["search_id"],
            first["search_id"],
        )
        self.assertEqual(
            second["status"],
            "NO_CONTRADICTORY_EXAMPLES_FOUND",
        )
        self.assertEqual(second["result_count"], 0)
        self.assertTrue(
            self.historian.verify_contradictory_example_search(
                first["search_id"]
            )["ok"]
        )
        self.assertTrue(second["verification"]["ok"])

    def test_contradictory_example_search_excludes_future_available_history(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T17:01:30+00:00",
        ):
            self.add_event(
                "01",
                "available-contradiction",
                available_to_engine_at=(
                    "2026-09-15T12:01:00-05:00"
                ),
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:01:40+00:00",
        ):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="available-contradiction",
                context_regime="normal",
                control_role="contradictory",
            )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T17:03:30+00:00",
        ):
            self.add_event(
                "02",
                "future-contradiction",
                available_to_engine_at=(
                    "2026-09-15T12:03:00-05:00"
                ),
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:03:40+00:00",
        ):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="future-contradiction",
                context_regime="normal",
                control_role="contradictory",
            )

        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:02:00+00:00",
        ):
            result = self.historian.search_contradictory_examples(
                relation_id=self.relation_id,
                claim_key="strong-pattern-cutoff",
            )
        self.assertEqual(
            result["result_episode_ids"],
            ["available-contradiction"],
        )
        self.assertTrue(
            result["metadata"][
                "available_to_engine_at_cutoff_enforced"
            ]
        )
        self.assertTrue(
            result["metadata"]["ingest_cutoff_enforced"]
        )

    def test_contradictory_example_search_includes_runtime_ineligible_history(self):
        self.add_event(
            "01",
            "migrated-contradiction",
            runtime_eligible=False,
            event_origin="migrated_legacy_derivation",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="migrated-contradiction",
            context_regime="historical",
            control_role="contradictory",
        )
        result = self.historian.search_contradictory_examples(
            relation_id=self.relation_id,
            claim_key="strong-pattern-history",
        )
        self.assertEqual(
            result["result_episode_ids"],
            ["migrated-contradiction"],
        )
        self.assertEqual(result["result_count"], 1)
        self.assertTrue(result["verification"]["ok"])

    def test_contradictory_example_search_empty_result_is_explicit(self):
        self.add_event("01", "ordinary-case")
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="ordinary-case",
            context_regime="normal",
            control_role="case",
        )
        result = self.historian.search_contradictory_examples(
            relation_id=self.relation_id,
            claim_key="strong-pattern-no-contradictions",
        )
        self.assertEqual(
            result["status"],
            "NO_CONTRADICTORY_EXAMPLES_FOUND",
        )
        self.assertEqual(result["results"], [])
        self.assertEqual(result["result_count"], 0)
        self.assertEqual(
            result["independent_contradiction_count"],
            0,
        )
        self.assertFalse(
            result["metadata"]["search_result_is_claim_approval"]
        )
        self.assertFalse(
            result["metadata"]["search_result_is_claim_rejection"]
        )

    def test_contradictory_example_search_tamper_blocks_dedupe(self):
        self.add_event("01", "tamper-contradiction")
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="tamper-contradiction",
            context_regime="normal",
            control_role="contradictory",
        )
        result = self.historian.search_contradictory_examples(
            relation_id=self.relation_id,
            claim_key="strong-pattern-tamper",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_contradictory_example_searches
                SET search_fingerprint='tampered'
                WHERE search_id=?
                """,
                (result["search_id"],),
            )
        verification = (
            self.historian.verify_contradictory_example_search(
                result["search_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "contradictory_example_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing contradictory-example search readback "
            "verification failed",
        ):
            self.historian.search_contradictory_examples(
                relation_id=self.relation_id,
                claim_key="strong-pattern-tamper",
            )

    def test_regime_analogue_retrieval_matches_relevant_regime_not_wording(self):
        fixtures = [
            (
                "exact-history",
                "normal",
                ["affection", "romance"],
                "contradictory",
                "exact-anchor",
            ),
            (
                "compatible-history",
                "normal",
                ["affection"],
                "case",
                "compatible-anchor",
            ),
            (
                "travel-history",
                "travel",
                ["affection", "romance"],
                "case",
                "travel-anchor",
            ),
            (
                "disjoint-history",
                "normal",
                ["logistics"],
                "case",
                "disjoint-anchor",
            ),
        ]
        for index, (
            episode,
            regime,
            domains,
            role,
            independence,
        ) in enumerate(fixtures, start=1):
            self.add_event(
                f"0{index}",
                episode,
                domain=domains[0],
                event_date="2026-09-14",
            )
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime=regime,
                domains=domains,
                control_role=role,
                independence_key=independence,
            )

        self.add_event(
            "05",
            "current-packet",
            domain="affection",
            event_date="2026-09-15",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="current-packet",
            context_regime="normal",
            domains=["affection", "romance"],
            control_role="case",
        )

        result = self.historian.retrieve_regime_analogues(
            relation_id=self.relation_id,
            current_episode_id="current-packet",
        )
        self.assertEqual(
            result["status"],
            "REGIME_ANALOGUES_FOUND",
        )
        self.assertEqual(
            result["result_episode_ids"],
            ["exact-history", "compatible-history"],
        )
        self.assertEqual(result["exact_match_count"], 1)
        self.assertEqual(result["compatible_match_count"], 1)
        self.assertEqual(result["context_only_match_count"], 0)
        self.assertEqual(
            [item["match_class"] for item in result["results"]],
            [
                "EXACT_RELEVANT_REGIME",
                "COMPATIBLE_RELEVANT_REGIME",
            ],
        )
        self.assertEqual(
            result["results"][1]["shared_domains"],
            ["affection"],
        )
        self.assertEqual(
            result["results"][0]["control_role"],
            "contradictory",
        )
        self.assertFalse(
            result["metadata"]["control_role_used_for_selection"]
        )
        self.assertFalse(
            result["metadata"][
                "contradictory_role_used_for_ranking"
            ]
        )
        self.assertFalse(
            result["metadata"]["message_text_consulted"]
        )
        self.assertFalse(
            result["metadata"]["summary_wording_consulted"]
        )
        self.assertFalse(
            result["metadata"][
                "superficial_wording_used_for_matching"
            ]
        )
        self.assertFalse(
            result["metadata"]["outcome_fields_consulted"]
        )
        self.assertFalse(
            result["metadata"]["numeric_similarity_score_computed"]
        )
        self.assertTrue(result["verification"]["ok"])

        repeated = self.historian.retrieve_regime_analogues(
            relation_id=self.relation_id,
            current_episode_id="current-packet",
        )
        self.assertEqual(
            repeated["search_id"],
            result["search_id"],
        )
        self.assertTrue(repeated["deduplicated"])

    def test_regime_analogue_retrieval_includes_migrated_history(self):
        self.add_event(
            "01",
            "migrated-history",
            domain="affection",
            runtime_eligible=False,
            event_origin="migrated_legacy_derivation",
            event_date="2026-09-14",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="migrated-history",
            context_regime="normal",
            domains=["affection"],
            control_role="case",
        )
        self.add_event(
            "02",
            "current-native",
            domain="affection",
            event_date="2026-09-15",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="current-native",
            context_regime="normal",
            domains=["affection"],
            control_role="case",
        )

        result = self.historian.retrieve_regime_analogues(
            relation_id=self.relation_id,
            current_episode_id="current-native",
        )
        self.assertEqual(
            result["result_episode_ids"],
            ["migrated-history"],
        )
        self.assertTrue(
            result["metadata"][
                "runtime_ineligible_migrated_history_may_be_searched"
            ]
        )
        self.assertTrue(result["verification"]["ok"])

    def test_regime_analogue_retrieval_freezes_knowledge_and_annotation_cutoff(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T17:05:00+00:00",
        ):
            self.add_event(
                "01",
                "historical-available",
                domain="affection",
                available_to_engine_at=(
                    "2026-09-14T12:01:00-05:00"
                ),
                event_date="2026-09-14",
            )
            self.add_event(
                "03",
                "current-cutoff",
                domain="affection",
                available_to_engine_at=(
                    "2026-09-15T12:03:00-05:00"
                ),
                event_date="2026-09-15",
            )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:31:00+00:00",
        ):
            self.add_event(
                "02",
                "historical-future",
                domain="affection",
                available_to_engine_at=(
                    "2026-09-15T18:30:00+00:00"
                ),
                event_date="2026-09-14",
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:10:00+00:00",
        ):
            for episode in (
                "historical-available",
                "historical-future",
                "current-cutoff",
            ):
                self.historian.annotate_episode(
                    relation_id=self.relation_id,
                    episode_id=episode,
                    context_regime="normal",
                    domains=["affection"],
                    control_role="case",
                )

        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:20:00+00:00",
        ):
            first = self.historian.retrieve_regime_analogues(
                relation_id=self.relation_id,
                current_episode_id="current-cutoff",
            )
        self.assertEqual(
            first["result_episode_ids"],
            ["historical-available"],
        )

        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:30:00+00:00",
        ):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="historical-available",
                context_regime="travel",
                domains=["affection"],
                control_role="case",
                note="later regime reclassification",
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T19:00:00+00:00",
        ):
            second = self.historian.retrieve_regime_analogues(
                relation_id=self.relation_id,
                current_episode_id="current-cutoff",
            )

        self.assertNotEqual(
            second["search_id"],
            first["search_id"],
        )
        self.assertEqual(
            second["result_episode_ids"],
            ["historical-future"],
        )
        self.assertTrue(
            self.historian.verify_regime_analogue_search(
                first["search_id"]
            )["ok"]
        )
        self.assertTrue(second["verification"]["ok"])
        self.assertTrue(
            first["metadata"]["knowledge_cutoff_frozen"]
        )
        self.assertTrue(
            first["metadata"][
                "available_to_engine_at_cutoff_enforced"
            ]
        )
        self.assertTrue(
            first["metadata"]["annotation_version_cutoff_enforced"]
        )

    def test_regime_analogue_retrieval_context_only_and_empty_states(self):
        self.add_event(
            "01",
            "context-only-history",
            event_date="2026-09-14",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="context-only-history",
            context_regime="work",
            control_role="case",
        )
        self.add_event(
            "02",
            "context-only-current",
            event_date="2026-09-15",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="context-only-current",
            context_regime="work",
            control_role="case",
        )
        context_only = (
            self.historian.retrieve_regime_analogues(
                relation_id=self.relation_id,
                current_episode_id="context-only-current",
            )
        )
        self.assertEqual(
            context_only["result_episode_ids"],
            ["context-only-history"],
        )
        self.assertEqual(
            context_only["results"][0]["match_class"],
            "CONTEXT_ONLY_RELEVANT_REGIME",
        )
        self.assertEqual(
            context_only["context_only_match_count"],
            1,
        )

        self.add_event(
            "03",
            "travel-current-no-history",
            domain="affection",
            event_date="2026-09-16",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="travel-current-no-history",
            context_regime="travel",
            domains=["affection"],
            control_role="case",
        )
        empty = self.historian.retrieve_regime_analogues(
            relation_id=self.relation_id,
            current_episode_id="travel-current-no-history",
        )
        self.assertEqual(
            empty["status"],
            "NO_REGIME_ANALOGUES_FOUND",
        )
        self.assertEqual(empty["results"], [])
        self.assertEqual(empty["result_count"], 0)

    def test_regime_analogue_retrieval_rejects_unknown_current_regime(self):
        self.add_event(
            "01",
            "unknown-current",
            event_date="2026-09-15",
        )
        with self.assertRaisesRegex(
            ValueError,
            "current packet context_regime is unknown",
        ):
            self.historian.retrieve_regime_analogues(
                relation_id=self.relation_id,
                current_episode_id="unknown-current",
            )

    def test_regime_analogue_retrieval_tamper_blocks_dedupe(self):
        self.add_event(
            "01",
            "tamper-history",
            domain="affection",
            event_date="2026-09-14",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="tamper-history",
            context_regime="normal",
            domains=["affection"],
            control_role="case",
        )
        self.add_event(
            "02",
            "tamper-current",
            domain="affection",
            event_date="2026-09-15",
        )
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="tamper-current",
            context_regime="normal",
            domains=["affection"],
            control_role="case",
        )
        result = self.historian.retrieve_regime_analogues(
            relation_id=self.relation_id,
            current_episode_id="tamper-current",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_regime_analogue_searches
                SET search_fingerprint='tampered'
                WHERE search_id=?
                """,
                (result["search_id"],),
            )
        verification = (
            self.historian.verify_regime_analogue_search(
                result["search_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "regime_analogue_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing regime analogue readback verification failed",
        ):
            self.historian.retrieve_regime_analogues(
                relation_id=self.relation_id,
                current_episode_id="tamper-current",
            )

    def test_outcome_blind_reconstruction_excludes_future_and_late_available_evidence(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            eligible = self.add_event(
                "01",
                "eligible-history",
                domain="affection",
                available_to_engine_at=(
                    "2026-09-14T12:01:00-05:00"
                ),
                event_date="2026-09-14",
            )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T18:01:00+00:00",
        ):
            self.add_event(
                "02",
                "late-available-history",
                domain="affection",
                available_to_engine_at=(
                    "2026-09-16T18:00:00+00:00"
                ),
                event_date="2026-09-14",
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T16:30:00+00:00",
        ):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="eligible-history",
                context_regime="normal",
                domains=["affection"],
                control_role="case",
            )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T19:00:00+00:00",
        ):
            self.add_event(
                "03",
                "future-outcome",
                domain="affection",
                event_date="2026-09-16",
            )

        result = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        self.assertEqual(
            result["status"],
            "HISTORICAL_RECONSTRUCTION_AVAILABLE",
        )
        self.assertEqual(
            result["event_ids"],
            [eligible["event_id"]],
        )
        self.assertEqual(result["event_count"], 1)
        self.assertEqual(result["action_count"], 1)
        self.assertEqual(result["episode_count"], 1)
        self.assertFalse(
            result["metadata"]["outcome_fields_consulted"]
        )
        self.assertFalse(
            result["metadata"][
                "forecast_outcome_tables_consulted"
            ]
        )
        self.assertFalse(
            result["metadata"]["live_snapshots_consulted"]
        )
        self.assertFalse(
            result["metadata"]["hindsight_inference_performed"]
        )
        self.assertTrue(result["verification"]["ok"])

        repeated = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00Z",
            )
        )
        self.assertEqual(
            repeated["reconstruction_id"],
            result["reconstruction_id"],
        )
        self.assertTrue(repeated["deduplicated"])

    def test_outcome_blind_reconstruction_includes_migrated_history(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            migrated = self.add_event(
                "01",
                "migrated-history",
                domain="affection",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
                event_date="2026-09-14",
            )
        result = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        self.assertEqual(
            result["event_ids"],
            [migrated["event_id"]],
        )
        self.assertFalse(
            result["events"][0]["runtime_eligible"]
        )
        self.assertTrue(
            result["metadata"][
                "runtime_ineligible_migrated_history_may_be_reconstructed"
            ]
        )
        self.assertTrue(result["verification"]["ok"])

    def test_outcome_blind_reconstruction_freezes_annotation_version(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            self.add_event(
                "01",
                "annotation-history",
                domain="affection",
                event_date="2026-09-14",
            )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T16:30:00+00:00",
        ):
            first_annotation = self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="annotation-history",
                context_regime="normal",
                domains=["affection"],
                control_role="case",
            )
        first = self.historian.reconstruct_outcome_blind_history(
            relation_id=self.relation_id,
            historical_cutoff="2026-09-15T17:00:00+00:00",
        )
        self.assertEqual(
            first["annotation_versions"][0]["annotation_id"],
            first_annotation["annotation_id"],
        )
        self.assertEqual(
            first["annotation_versions"][0]["version"],
            1,
        )

        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-09-15T17:30:00+00:00",
        ):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="annotation-history",
                context_regime="travel",
                domains=["affection"],
                control_role="case",
                note="later knowledge must not leak backward",
            )

        repeated = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        self.assertEqual(
            repeated["reconstruction_id"],
            first["reconstruction_id"],
        )
        self.assertTrue(repeated["deduplicated"])
        self.assertEqual(
            repeated["annotation_versions"][0]["version"],
            1,
        )
        self.assertTrue(
            self.historian.verify_outcome_blind_reconstruction(
                first["reconstruction_id"]
            )["ok"]
        )

    def test_outcome_blind_reconstruction_empty_state_is_explicit(self):
        result = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        self.assertEqual(
            result["status"],
            "NO_HISTORICAL_EVIDENCE_AT_CUTOFF",
        )
        self.assertEqual(result["events"], [])
        self.assertEqual(result["event_ids"], [])
        self.assertEqual(result["event_count"], 0)
        self.assertEqual(result["episode_count"], 0)
        self.assertTrue(result["verification"]["ok"])

    def test_outcome_blind_reconstruction_requires_aware_cutoff(self):
        with self.assertRaisesRegex(
            ValueError,
            "historical cutoff must be timezone-aware",
        ):
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00",
            )

    def test_outcome_blind_reconstruction_tamper_blocks_dedupe(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            self.add_event(
                "01",
                "tamper-history",
                domain="affection",
                event_date="2026-09-14",
            )
        result = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_outcome_blind_reconstructions
                SET reconstruction_fingerprint='tampered'
                WHERE reconstruction_id=?
                """,
                (result["reconstruction_id"],),
            )
        verification = (
            self.historian.verify_outcome_blind_reconstruction(
                result["reconstruction_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "outcome_blind_reconstruction_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing historical reconstruction readback verification failed",
        ):
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )

    def test_source_bounded_history_marks_explicit_unknown_as_partial(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            self.add_event(
                "01",
                "partial-history",
                event_date="2026-09-14",
                coverage={
                    "message_visible": True,
                    "timing_exact": "unknown",
                },
            )
        reconstruction = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        result = self.historian.assess_source_bounded_history(
            relation_id=self.relation_id,
            reconstruction_id=reconstruction["reconstruction_id"],
        )
        self.assertEqual(
            result["status"],
            "SOURCE_BOUNDED_PARTIAL_HISTORY",
        )
        self.assertEqual(
            result["bounded_coverage_keys"],
            ["timing_exact"],
        )
        self.assertEqual(
            result["coverage_summary"]["timing_exact"][
                "explicit_unknown_or_unavailable"
            ],
            1,
        )
        self.assertFalse(
            result["metadata"][
                "missing_coverage_counted_as_negative_evidence"
            ]
        )
        self.assertTrue(
            result["metadata"][
                "missing_coverage_preserved_as_unknown"
            ]
        )
        self.assertTrue(result["verification"]["ok"])

    def test_source_bounded_history_marks_undeclared_coverage_as_partial(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            self.add_event(
                "01",
                "coverage-a",
                event_date="2026-09-14",
                coverage={
                    "message_visible": True,
                    "timing_exact": True,
                },
            )
            self.add_event(
                "02",
                "coverage-b",
                event_date="2026-09-14",
                coverage={
                    "message_visible": True,
                },
            )
        reconstruction = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        result = self.historian.assess_source_bounded_history(
            relation_id=self.relation_id,
            reconstruction_id=reconstruction["reconstruction_id"],
        )
        self.assertEqual(
            result["status"],
            "SOURCE_BOUNDED_PARTIAL_HISTORY",
        )
        self.assertIn(
            "timing_exact",
            result["bounded_coverage_keys"],
        )
        self.assertEqual(
            result["coverage_summary"]["timing_exact"][
                "not_declared_in_events"
            ],
            1,
        )
        self.assertFalse(
            result["metadata"][
                "undeclared_coverage_inferred_absent"
            ]
        )
        self.assertFalse(
            result["metadata"][
                "undeclared_coverage_inferred_present"
            ]
        )

    def test_source_bounded_available_history_never_asserts_global_completeness(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            self.add_event(
                "01",
                "bounded-available",
                event_date="2026-09-14",
                coverage={
                    "message_visible": True,
                    "timing_exact": True,
                },
            )
        reconstruction = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        result = self.historian.assess_source_bounded_history(
            relation_id=self.relation_id,
            reconstruction_id=reconstruction["reconstruction_id"],
        )
        self.assertEqual(
            result["status"],
            "SOURCE_BOUNDED_AVAILABLE_HISTORY",
        )
        self.assertEqual(
            result["known_coverage_keys"],
            ["message_visible", "timing_exact"],
        )
        self.assertFalse(
            result["metadata"]["global_completeness_asserted"]
        )
        self.assertFalse(
            result["metadata"][
                "source_bounded_available_status_means_complete"
            ]
        )

    def test_source_bounded_history_coverage_unspecified_and_empty_are_explicit(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            self.add_event(
                "01",
                "coverage-unspecified",
                event_date="2026-09-14",
                coverage={},
            )
        reconstruction = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        unspecified = self.historian.assess_source_bounded_history(
            relation_id=self.relation_id,
            reconstruction_id=reconstruction["reconstruction_id"],
        )
        self.assertEqual(
            unspecified["status"],
            "SOURCE_BOUNDED_COVERAGE_UNSPECIFIED",
        )
        self.assertEqual(
            len(unspecified["events_without_coverage"]),
            1,
        )

        other_store = RelationalCalibrationStore(
            Path(self.temp.name) / "empty-source.db"
        )
        other_relation = other_store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="empty history",
        )
        other_historian = RelationalHistorian(other_store)
        empty_reconstruction = (
            other_historian.reconstruct_outcome_blind_history(
                relation_id=other_relation["relation_id"],
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        empty = other_historian.assess_source_bounded_history(
            relation_id=other_relation["relation_id"],
            reconstruction_id=
                empty_reconstruction["reconstruction_id"],
        )
        self.assertEqual(
            empty["status"],
            "NO_HISTORICAL_SOURCE_AT_CUTOFF",
        )
        self.assertEqual(empty["event_count"], 0)
        self.assertEqual(
            empty["source_horizon"]["event_count"],
            0,
        )

    def test_source_bounded_history_preserves_migrated_source_horizon(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            first = self.add_event(
                "01",
                "migrated-a",
                event_date="2026-09-13",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
            )
            second = self.add_event(
                "02",
                "migrated-b",
                event_date="2026-09-14",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
            )
        reconstruction = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        result = self.historian.assess_source_bounded_history(
            relation_id=self.relation_id,
            reconstruction_id=reconstruction["reconstruction_id"],
        )
        self.assertEqual(
            result["source_horizon"]["first_event_time"],
            first["event_time"],
        )
        self.assertEqual(
            result["source_horizon"]["last_event_time"],
            second["event_time"],
        )
        self.assertEqual(
            result["source_horizon"]["event_count"],
            2,
        )
        self.assertEqual(
            result["source_horizon"]["source_anchor_count"],
            2,
        )
        self.assertTrue(
            result["metadata"]["available_source_only"]
        )
        self.assertTrue(
            result["metadata"]["source_horizon_preserved"]
        )

    def test_source_bounded_history_tamper_blocks_dedupe(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            self.add_event(
                "01",
                "bounded-tamper",
                event_date="2026-09-14",
            )
        reconstruction = (
            self.historian.reconstruct_outcome_blind_history(
                relation_id=self.relation_id,
                historical_cutoff="2026-09-15T17:00:00+00:00",
            )
        )
        result = self.historian.assess_source_bounded_history(
            relation_id=self.relation_id,
            reconstruction_id=reconstruction["reconstruction_id"],
        )
        repeated = self.historian.assess_source_bounded_history(
            relation_id=self.relation_id,
            reconstruction_id=reconstruction["reconstruction_id"],
        )
        self.assertEqual(
            repeated["assessment_id"],
            result["assessment_id"],
        )
        self.assertTrue(repeated["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_source_bounded_history_assessments
                SET assessment_fingerprint='tampered'
                WHERE assessment_id=?
                """,
                (result["assessment_id"],),
            )
        verification = (
            self.historian.verify_source_bounded_history(
                result["assessment_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "source_bounded_assessment_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing source-bounded history readback verification failed",
        ):
            self.historian.assess_source_bounded_history(
                relation_id=self.relation_id,
                reconstruction_id=
                    reconstruction["reconstruction_id"],
            )

    def test_historical_live_lane_isolation_keeps_migrated_history_out_of_live_namespace(self):
        runtime = RelationalRuntimeController(
            self.store,
            historian=self.historian,
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            historical = self.add_event(
                "01",
                "historical-lane",
                event_date="2026-09-14",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
                coverage={
                    "historian_eligible": True,
                    "runtime_eligible": False,
                    "derived_chronology": True,
                },
            )
            live = self.add_event(
                "02",
                "live-lane",
                event_date="2026-09-15",
            )
            historical_snapshot = self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="migration",
                as_of_time="2026-09-14T12:00:00-05:00",
                event_id=historical["event_id"],
                immutable=True,
                coordinates=[],
            )
            live_snapshot = self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="live",
                as_of_time="2026-09-15T12:00:00-05:00",
                event_id=live["event_id"],
                immutable=False,
                coordinates=[],
            )
        runtime.record_temporal_sample(
            relation_id=self.relation_id,
            event_id=historical["event_id"],
            channel="telegram",
            context_regime="historical",
            sample_kind="derived_timeline",
            sample_seconds=None,
            eligible=False,
            exclusion_reason="historian_only",
            observed_at="2026-09-14T12:01:00-05:00",
        )
        runtime.record_temporal_sample(
            relation_id=self.relation_id,
            event_id=live["event_id"],
            channel="telegram",
            context_regime="normal",
            sample_kind="post_view_latency",
            sample_seconds=60,
            eligible=True,
            observed_at="2026-09-15T12:03:00-05:00",
        )

        result = (
            self.historian.assess_historical_live_lane_isolation(
                relation_id=self.relation_id,
            )
        )
        self.assertEqual(
            result["status"],
            "HISTORICAL_LIVE_LANES_ISOLATED",
        )
        self.assertEqual(
            result["historical_event_ids"],
            [historical["event_id"]],
        )
        self.assertEqual(
            result["live_event_ids"],
            [live["event_id"]],
        )
        self.assertEqual(result["cross_lane_references"], [])
        self.assertIn(
            historical_snapshot["snapshot_id"],
            result["historical_snapshot_ids"],
        )
        self.assertIn(
            live_snapshot["snapshot_id"],
            result["live_snapshot_ids"],
        )
        all_patterns = self.historian.query_patterns(
            self.relation_id,
            runtime_eligible_only=False,
        )
        live_patterns = self.historian.query_patterns(
            self.relation_id,
            runtime_eligible_only=True,
        )
        self.assertIn(
            "historical-lane",
            {
                item["episode_id"]
                for item in all_patterns["episodes"]
            },
        )
        self.assertNotIn(
            "historical-lane",
            {
                item["episode_id"]
                for item in live_patterns["episodes"]
            },
        )
        self.assertTrue(result["verification"]["ok"])

    def test_historical_live_lane_isolation_detects_runtime_eligible_historical_event(self):
        RelationalRuntimeController(
            self.store,
            historian=self.historian,
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            historical = self.add_event(
                "01",
                "historical-runtime-leak",
                event_date="2026-09-14",
                runtime_eligible=True,
                event_origin="migrated_legacy_derivation",
                coverage={
                    "historian_eligible": True,
                    "derived_chronology": True,
                },
            )
        result = (
            self.historian.assess_historical_live_lane_isolation(
                relation_id=self.relation_id,
            )
        )
        self.assertEqual(
            result["status"],
            "HISTORICAL_LIVE_LANE_ISOLATION_VIOLATION",
        )
        self.assertTrue(
            any(
                item["event_id"] == historical["event_id"]
                and item["reason"]
                == "historian_eligible_event_is_runtime_eligible"
                for item in result["cross_lane_references"]
            )
        )

    def test_historical_live_lane_isolation_detects_eligible_temporal_sample(self):
        runtime = RelationalRuntimeController(
            self.store,
            historian=self.historian,
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            historical = self.add_event(
                "01",
                "historical-temporal-leak",
                event_date="2026-09-14",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
                coverage={"historian_eligible": True},
            )
        runtime.record_temporal_sample(
            relation_id=self.relation_id,
            event_id=historical["event_id"],
            channel="telegram",
            context_regime="historical",
            sample_kind="post_view_latency",
            sample_seconds=120,
            eligible=True,
            observed_at="2026-09-14T12:03:00-05:00",
        )
        result = (
            self.historian.assess_historical_live_lane_isolation(
                relation_id=self.relation_id,
            )
        )
        self.assertEqual(
            result["status"],
            "HISTORICAL_LIVE_LANE_ISOLATION_VIOLATION",
        )
        self.assertTrue(
            any(
                item["surface"] == "temporal_learning"
                and item["event_id"] == historical["event_id"]
                for item in result["cross_lane_references"]
            )
        )

    def test_historical_live_lane_isolation_detects_live_state_references(self):
        RelationalRuntimeController(
            self.store,
            historian=self.historian,
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            historical = self.add_event(
                "01",
                "historical-state-leak",
                event_date="2026-09-14",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
                coverage={"historian_eligible": True},
            )
            pre = self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="pre_event",
                as_of_time="2026-09-15T11:00:00-05:00",
                event_id=historical["event_id"],
                coordinates=[],
            )
            post = self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="post_event",
                as_of_time="2026-09-15T12:00:00-05:00",
                event_id=historical["event_id"],
                coordinates=[],
            )
            self.store.record_calibration(
                relation_id=self.relation_id,
                pre_snapshot_id=pre["snapshot_id"],
                post_snapshot_id=post["snapshot_id"],
                node_key="C",
                coordinate_key="value",
                before=1,
                delta=1,
                after=2,
                confidence=0.8,
                rationale="test isolation leak",
                model_epoch="epoch-1",
                event_id=historical["event_id"],
            )
            self.store.record_decision(
                relation_id=self.relation_id,
                engine="relationship_state",
                decision_kind="test_lane_leak",
                decision={"value": 1},
                confidence=0.8,
                source_tier="tier1",
                model_epoch="epoch-1",
                decision_schema="TEST-LANE-1.0",
                prestate={"value": 0},
                event_id=historical["event_id"],
            )
            self.store.create_forecast(
                relation_id=self.relation_id,
                evidence_cutoff="2026-09-15T17:00:00+00:00",
                claims={"claim": "test"},
                falsification={"rule": "test"},
                basis_event_ids=[historical["event_id"]],
                confidence=0.5,
            )
            live = self.add_event(
                "02",
                "live-to-history-leak",
                event_date="2026-09-15",
            )
            self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="migration",
                as_of_time="2026-09-15T13:00:00-05:00",
                event_id=live["event_id"],
                coordinates=[],
            )

        result = (
            self.historian.assess_historical_live_lane_isolation(
                relation_id=self.relation_id,
            )
        )
        self.assertEqual(
            result["status"],
            "HISTORICAL_LIVE_LANE_ISOLATION_VIOLATION",
        )
        surfaces = {
            item["surface"]
            for item in result["cross_lane_references"]
        }
        self.assertIn("live_snapshot", surfaces)
        self.assertIn("historical_snapshot", surfaces)
        self.assertIn("calibration", surfaces)
        self.assertIn("derived_decision", surfaces)
        self.assertIn("forecast", surfaces)

    def test_historical_live_lane_isolation_no_historical_namespace_is_explicit(self):
        RelationalRuntimeController(
            self.store,
            historian=self.historian,
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            live = self.add_event(
                "01",
                "live-only",
                event_date="2026-09-15",
            )
        result = (
            self.historian.assess_historical_live_lane_isolation(
                relation_id=self.relation_id,
            )
        )
        self.assertEqual(
            result["status"],
            "NO_HISTORICAL_NAMESPACE_EVENTS",
        )
        self.assertEqual(result["historical_event_count"], 0)
        self.assertEqual(
            result["live_event_ids"],
            [live["event_id"]],
        )
        self.assertEqual(result["cross_lane_reference_count"], 0)

    def test_historical_live_lane_isolation_tamper_blocks_dedupe(self):
        RelationalRuntimeController(
            self.store,
            historian=self.historian,
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T16:00:00+00:00",
        ):
            self.add_event(
                "01",
                "historical-tamper",
                event_date="2026-09-14",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
                coverage={"historian_eligible": True},
            )
        result = (
            self.historian.assess_historical_live_lane_isolation(
                relation_id=self.relation_id,
            )
        )
        repeated = (
            self.historian.assess_historical_live_lane_isolation(
                relation_id=self.relation_id,
            )
        )
        self.assertEqual(
            repeated["receipt_id"],
            result["receipt_id"],
        )
        self.assertTrue(repeated["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_historical_live_lane_receipts
                SET isolation_fingerprint='tampered'
                WHERE receipt_id=?
                """,
                (result["receipt_id"],),
            )
        verification = (
            self.historian.verify_historical_live_lane_isolation(
                result["receipt_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "historical_live_lane_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing lane-isolation receipt readback verification failed",
        ):
            self.historian.assess_historical_live_lane_isolation(
                relation_id=self.relation_id,
            )

    def test_late_history_reconstruction_inserts_late_source_by_event_time(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            first = self.add_event(
                "01",
                "baseline-first",
                event_date="2026-09-15",
            )
            third = self.add_event(
                "03",
                "baseline-third",
                event_date="2026-09-15",
            )
        self.freeze_date(
            source_horizon_sequence=int(third["ingest_sequence"])
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T13:00:00+00:00",
        ):
            late = self.add_event(
                "02",
                "late-middle",
                event_date="2026-09-15",
                available_to_engine_at=
                    "2026-09-16T08:00:00-05:00",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
                coverage={
                    "historian_eligible": True,
                    "runtime_eligible": False,
                },
            )
        addendum = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=late["event_id"],
        )
        result = (
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum["addendum_id"],
            )
        )
        self.assertEqual(
            result["status"],
            "HISTORICAL_ADDENDUM_RECONSTRUCTED",
        )
        self.assertEqual(
            result["ordered_event_ids"],
            [
                first["event_id"],
                late["event_id"],
                third["event_id"],
            ],
        )
        self.assertEqual(
            result["insertion_points"][0]["ordered_index"],
            1,
        )
        roles = {
            item["event_id"]: item["knowledge_role"]
            for item in result["ordered_events"]
        }
        self.assertEqual(
            roles[first["event_id"]],
            "KNOWN_AT_FROZEN_HORIZON",
        )
        self.assertEqual(
            roles[late["event_id"]],
            "LATE_RECOVERED_AFTER_FREEZE",
        )
        self.assertEqual(
            next(
                item
                for item in result["ordered_events"]
                if item["event_id"] == late["event_id"]
            )["available_to_engine_at"],
            "2026-09-16T08:00:00-05:00",
        )
        self.assertTrue(result["verification"]["ok"])

    def test_late_history_reconstruction_versions_follow_addendum_lineage(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            baseline = self.add_event(
                "01",
                "baseline",
                event_date="2026-09-15",
            )
        self.freeze_date(
            source_horizon_sequence=int(
                baseline["ingest_sequence"]
            )
        )
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T13:00:00+00:00",
        ):
            late_two = self.add_event(
                "02",
                "late-two",
                event_date="2026-09-15",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
            )
        addendum_v1 = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=late_two["event_id"],
        )
        reconstruction_v1 = (
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum_v1["addendum_id"],
            )
        )

        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T14:00:00+00:00",
        ):
            late_three = self.add_event(
                "03",
                "late-three",
                event_date="2026-09-15",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
            )
        addendum_v2 = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=late_three["event_id"],
        )
        reconstruction_v2 = (
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum_v2["addendum_id"],
            )
        )
        self.assertEqual(reconstruction_v1["addendum_version"], 1)
        self.assertEqual(reconstruction_v2["addendum_version"], 2)
        self.assertNotEqual(
            reconstruction_v1["reconstruction_id"],
            reconstruction_v2["reconstruction_id"],
        )
        self.assertEqual(
            reconstruction_v1["late_event_ids"],
            [late_two["event_id"]],
        )
        self.assertEqual(
            reconstruction_v2["late_event_ids"],
            [
                late_two["event_id"],
                late_three["event_id"],
            ],
        )
        listed = (
            self.historian.list_late_historical_reconstructions(
                self.relation_id,
            )
        )
        self.assertEqual(len(listed), 2)

    def test_late_history_reconstruction_preserves_freeze_forecast_and_runtime_flags(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            baseline = self.add_event(
                "01",
                "baseline-forecast",
                event_date="2026-09-15",
            )
        self.freeze_date(
            source_horizon_sequence=int(
                baseline["ingest_sequence"]
            )
        )
        self.store.create_forecast(
            relation_id=self.relation_id,
            evidence_cutoff="2026-09-15T18:00:00+00:00",
            claims={"claim": "baseline-only"},
            falsification={"rule": "future observation"},
            basis_event_ids=[baseline["event_id"]],
            confidence=0.6,
        )
        with self.store.connect() as con:
            freeze_before = dict(
                con.execute(
                    """
                    SELECT * FROM relational_formal_eod_freezes
                    WHERE relation_id=? AND close_date=?
                    """,
                    (self.relation_id, "2026-09-15"),
                ).fetchone()
            )
            forecast_before = dict(
                con.execute(
                    """
                    SELECT * FROM forecasts
                    WHERE relation_id=?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (self.relation_id,),
                ).fetchone()
            )

        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T13:00:00+00:00",
        ):
            late = self.add_event(
                "02",
                "late-after-forecast",
                event_date="2026-09-15",
                available_to_engine_at=
                    "2026-09-16T08:00:00-05:00",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
            )
        addendum = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=late["event_id"],
        )
        result = (
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum["addendum_id"],
            )
        )

        with self.store.connect() as con:
            freeze_after = dict(
                con.execute(
                    """
                    SELECT * FROM relational_formal_eod_freezes
                    WHERE relation_id=? AND close_date=?
                    """,
                    (self.relation_id, "2026-09-15"),
                ).fetchone()
            )
            forecast_after = dict(
                con.execute(
                    """
                    SELECT * FROM forecasts
                    WHERE relation_id=?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (self.relation_id,),
                ).fetchone()
            )
            runtime_eligible = int(
                con.execute(
                    """
                    SELECT runtime_eligible
                    FROM evidence_events WHERE event_id=?
                    """,
                    (late["event_id"],),
                ).fetchone()["runtime_eligible"]
            )
        self.assertEqual(freeze_before, freeze_after)
        self.assertEqual(forecast_before, forecast_after)
        self.assertEqual(runtime_eligible, 0)
        self.assertTrue(
            result["metadata"][
                "prior_forecast_knowledge_time_preserved"
            ]
        )
        self.assertFalse(
            result["metadata"]["forecast_claims_rewritten"]
        )
        self.assertFalse(
            result["metadata"]["forecast_outcomes_consulted"]
        )

    def test_late_history_reconstruction_requires_verified_addendum(self):
        self.freeze_date(source_horizon_sequence=0)
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T13:00:00+00:00",
        ):
            late = self.add_event(
                "01",
                "late-invalid-addendum",
                event_date="2026-09-15",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
            )
        addendum = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=late["event_id"],
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_late_evidence_addenda
                SET addendum_sha256='tampered'
                WHERE addendum_id=?
                """,
                (addendum["addendum_id"],),
            )
        with self.assertRaisesRegex(
            RuntimeError,
            "late-evidence addendum verification failed",
        ):
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum["addendum_id"],
            )

    def test_late_history_reconstruction_empty_baseline_is_explicit(self):
        self.freeze_date(source_horizon_sequence=0)
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T13:00:00+00:00",
        ):
            late = self.add_event(
                "01",
                "late-only",
                event_date="2026-09-15",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
            )
        addendum = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=late["event_id"],
        )
        result = (
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum["addendum_id"],
            )
        )
        self.assertEqual(
            result["status"],
            "HISTORICAL_ADDENDUM_RECONSTRUCTED_WITH_EMPTY_BASELINE",
        )
        self.assertEqual(result["baseline_event_count"], 0)
        self.assertEqual(result["late_event_count"], 1)
        self.assertEqual(
            result["ordered_event_ids"],
            [late["event_id"]],
        )

    def test_late_history_reconstruction_tamper_blocks_dedupe(self):
        self.freeze_date(source_horizon_sequence=0)
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T13:00:00+00:00",
        ):
            late = self.add_event(
                "01",
                "late-reconstruction-tamper",
                event_date="2026-09-15",
                runtime_eligible=False,
                event_origin="migrated_legacy_derivation",
            )
        addendum = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=late["event_id"],
        )
        result = (
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum["addendum_id"],
            )
        )
        repeated = (
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum["addendum_id"],
            )
        )
        self.assertEqual(
            repeated["reconstruction_id"],
            result["reconstruction_id"],
        )
        self.assertTrue(repeated["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_late_history_reconstructions
                SET reconstruction_fingerprint='tampered'
                WHERE reconstruction_id=?
                """,
                (result["reconstruction_id"],),
            )
        verification = (
            self.historian.verify_late_historical_reconstruction(
                result["reconstruction_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "late_history_reconstruction_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing reconstruction readback verification failed",
        ):
            self.historian.reconstruct_late_historical_addendum(
                relation_id=self.relation_id,
                addendum_id=addendum["addendum_id"],
            )

    def test_sampling_bias_flags_channel_and_modality_concentration(self):
        episode_ids = []
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            for index in range(1, 6):
                episode_id = f"concentrated-{index}"
                self.add_event(
                    f"{index:02d}",
                    episode_id,
                    channel="telegram",
                    modality="message",
                    coverage={
                        "message_visible": True,
                        "timing_exact": True,
                    },
                )
                episode_ids.append(episode_id)
                self.historian.annotate_episode(
                    relation_id=self.relation_id,
                    episode_id=episode_id,
                    context_regime="normal",
                    independence_key=episode_id,
                    sampling_frame="dm-history",
                )
        result = self.historian.assess_sampling_bias(
            relation_id=self.relation_id,
            episode_ids=episode_ids,
        )
        codes = {item["code"] for item in result["flags"]}
        self.assertEqual(result["status"], "SAMPLING_BIAS_FLAGGED")
        self.assertIn("CHANNEL_CONCENTRATION", codes)
        self.assertIn("MODALITY_CONCENTRATION", codes)
        self.assertEqual(
            result["diagnostics"]["top_channel_share"],
            1.0,
        )
        self.assertEqual(
            result["diagnostics"]["top_modality_share"],
            1.0,
        )
        self.assertTrue(result["verification"]["ok"])

    def test_sampling_bias_flags_shared_ancestry_without_multiplying_weight(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            self.add_event(
                "01",
                "shared-a",
                channel="telegram",
                modality="message",
            )
            self.add_event(
                "02",
                "shared-b",
                channel="discord",
                modality="timeline_record",
            )
            for episode_id in ("shared-a", "shared-b"):
                self.historian.annotate_episode(
                    relation_id=self.relation_id,
                    episode_id=episode_id,
                    context_regime="normal",
                    independence_key="same-burst",
                    sampling_frame="mixed-history",
                )
        result = self.historian.assess_sampling_bias(
            relation_id=self.relation_id,
            episode_ids=["shared-a", "shared-b"],
        )
        codes = {item["code"] for item in result["flags"]}
        self.assertIn("NON_INDEPENDENT_EPISODES", codes)
        self.assertEqual(result["episode_count"], 2)
        self.assertEqual(result["independent_anchor_count"], 1)
        self.assertEqual(
            result["diagnostics"]["independence_groups"][
                "same-burst"
            ],
            ["shared-a", "shared-b"],
        )

    def test_sampling_bias_flags_undeclared_frame_and_incomplete_coverage(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            self.add_event(
                "01",
                "coverage-complete",
                channel="telegram",
                modality="message",
                coverage={
                    "message_visible": True,
                    "timing_exact": True,
                },
            )
            self.add_event(
                "02",
                "coverage-bounded",
                channel="discord",
                modality="timeline_record",
                coverage={
                    "message_visible": True,
                },
            )
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id="coverage-complete",
                context_regime="normal",
                sampling_frame="known-frame",
            )
        result = self.historian.assess_sampling_bias(
            relation_id=self.relation_id,
            episode_ids=[
                "coverage-complete",
                "coverage-bounded",
            ],
        )
        codes = {item["code"] for item in result["flags"]}
        self.assertIn("SAMPLING_FRAME_UNDECLARED", codes)
        self.assertIn("COVERAGE_INCOMPLETE", codes)
        self.assertEqual(
            result["diagnostics"]["coverage"]["timing_exact"][
                "missing_episode_count"
            ],
            1,
        )
        self.assertFalse(
            result["metadata"][
                "missing_observation_counted_as_negative"
            ]
        )

    def test_sampling_bias_no_configured_flag_is_not_representativeness_proof(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            self.add_event(
                "01",
                "balanced-a",
                channel="telegram",
                modality="message",
                coverage={
                    "message_visible": True,
                    "timing_exact": True,
                },
            )
            self.add_event(
                "02",
                "balanced-b",
                channel="discord",
                modality="timeline_record",
                coverage={
                    "message_visible": True,
                    "timing_exact": True,
                },
            )
            for episode_id, frame in (
                ("balanced-a", "frame-a"),
                ("balanced-b", "frame-b"),
            ):
                self.historian.annotate_episode(
                    relation_id=self.relation_id,
                    episode_id=episode_id,
                    context_regime="normal",
                    independence_key=episode_id,
                    sampling_frame=frame,
                )
        result = self.historian.assess_sampling_bias(
            relation_id=self.relation_id,
            episode_ids=["balanced-a", "balanced-b"],
        )
        self.assertEqual(
            result["status"],
            "NO_CONFIGURED_SAMPLING_BIAS_FLAG",
        )
        self.assertEqual(result["flags"], [])
        self.assertFalse(
            result["metadata"][
                "absence_of_flag_proves_representativeness"
            ]
        )
        self.assertFalse(result["metadata"]["sample_reweighted"])
        self.assertFalse(
            result["metadata"]["population_distribution_inferred"]
        )

    def test_sampling_bias_explicit_sample_receipt_does_not_widen_after_ingest(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            self.add_event(
                "01",
                "sample-a",
                channel="telegram",
                modality="message",
            )
            self.add_event(
                "02",
                "sample-b",
                channel="discord",
                modality="timeline_record",
            )
            for episode_id in ("sample-a", "sample-b"):
                self.historian.annotate_episode(
                    relation_id=self.relation_id,
                    episode_id=episode_id,
                    context_regime="normal",
                    sampling_frame="explicit-sample",
                )
        result = self.historian.assess_sampling_bias(
            relation_id=self.relation_id,
            episode_ids=["sample-a", "sample-b"],
        )

        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-16T18:00:00+00:00",
        ):
            self.add_event(
                "03",
                "later-ingest",
                channel="telegram",
                modality="message",
                event_date="2026-09-16",
            )
        verification = self.historian.verify_sampling_bias_assessment(
            result["assessment_id"]
        )
        self.assertTrue(verification["ok"])
        stored = self.historian.list_sampling_bias_assessments(
            self.relation_id
        )[0]
        self.assertEqual(
            stored["episode_ids"],
            ["sample-a", "sample-b"],
        )

    def test_sampling_bias_tamper_blocks_dedupe(self):
        with patch(
            "services.relational.msc_relational_calibration_store.now",
            return_value="2026-09-15T18:00:00+00:00",
        ):
            self.add_event(
                "01",
                "bias-tamper-a",
                channel="telegram",
                modality="message",
            )
            self.add_event(
                "02",
                "bias-tamper-b",
                channel="discord",
                modality="timeline_record",
            )
            for episode_id in ("bias-tamper-a", "bias-tamper-b"):
                self.historian.annotate_episode(
                    relation_id=self.relation_id,
                    episode_id=episode_id,
                    context_regime="normal",
                    sampling_frame="tamper-frame",
                )
        sample = ["bias-tamper-a", "bias-tamper-b"]
        result = self.historian.assess_sampling_bias(
            relation_id=self.relation_id,
            episode_ids=sample,
        )
        repeated = self.historian.assess_sampling_bias(
            relation_id=self.relation_id,
            episode_ids=sample,
        )
        self.assertEqual(
            repeated["assessment_id"],
            result["assessment_id"],
        )
        self.assertTrue(repeated["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_sampling_bias_assessments
                SET assessment_fingerprint='tampered'
                WHERE assessment_id=?
                """,
                (result["assessment_id"],),
            )
        verification = self.historian.verify_sampling_bias_assessment(
            result["assessment_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "sampling_bias_assessment_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing sampling-bias assessment readback verification failed",
        ):
            self.historian.assess_sampling_bias(
                relation_id=self.relation_id,
                episode_ids=sample,
            )

    def test_historical_reconstruction_cursor_selects_current_primary(self):
        cursor = (
            self.historian.resolve_historical_reconstruction_cursor(
                relation_id=self.relation_id,
            )
        )
        self.assertEqual(
            cursor["status"],
            "CURRENT_CURSOR_RESOLVED_WITH_STALE_SOURCE",
        )
        self.assertEqual(
            cursor["complete_through"],
            "2025-10-20 EOD (supplied horizon ~19:05)",
        )
        self.assertEqual(
            cursor["visible_through"],
            "2025-10-20 ~19:05",
        )
        self.assertEqual(
            cursor["completeness"],
            "COMPLETE_AT_SUPPLIED_SOURCE_HORIZON",
        )
        self.assertEqual(cursor["next_ingest"], "2025-10-21")
        self.assertEqual(
            cursor["controlling_source_id"],
            "historical-reconstruction-current-oct20",
        )
        self.assertTrue(cursor["verification"]["ok"])

    def test_historical_reconstruction_cursor_preserves_superseded_provenance(self):
        cursor = (
            self.historian.resolve_historical_reconstruction_cursor(
                relation_id=self.relation_id,
            )
        )
        by_id = {
            item["source_id"]: item
            for item in cursor["source_candidates"]
        }
        self.assertEqual(
            by_id["historical-reconstruction-current-head-json"][
                "source_state"
            ],
            "STALE_POINTER",
        )
        self.assertEqual(
            by_id["historical-reconstruction-partial-oct20"][
                "visible_through"
            ],
            "2025-10-20 ~17:02",
        )
        self.assertEqual(
            by_id["historical-reconstruction-partial-oct20"][
                "source_state"
            ],
            "SUPERSEDED_CURSOR",
        )
        self.assertIn(
            "historical-reconstruction-current-head-json",
            cursor["stale_source_ids"],
        )
        self.assertIn(
            "historical-reconstruction-partial-oct20",
            cursor["stale_source_ids"],
        )

    def test_historical_reconstruction_cursor_does_not_imply_future_completeness(self):
        cursor = (
            self.historian.resolve_historical_reconstruction_cursor(
                relation_id=self.relation_id,
            )
        )
        metadata = cursor["metadata"]
        self.assertTrue(
            metadata[
                "complete_means_complete_at_supplied_source_horizon"
            ]
        )
        self.assertTrue(
            metadata["latest_visible_is_not_future_complete"]
        )
        self.assertFalse(metadata["later_dates_implied_complete"])
        self.assertFalse(metadata["offscreen_material_inferred"])
        self.assertFalse(metadata["missing_material_synthesized"])
        self.assertTrue(
            metadata["next_ingest_is_continuation_cursor"]
        )

    def test_historical_reconstruction_cursor_is_read_only(self):
        before = self.store.state(self.relation_id)["summary"]
        cursor = (
            self.historian.resolve_historical_reconstruction_cursor(
                relation_id=self.relation_id,
            )
        )
        after = self.store.state(self.relation_id)["summary"]
        self.assertEqual(before, after)
        self.assertFalse(
            cursor["metadata"]["source_evidence_mutated"]
        )
        self.assertFalse(
            cursor["metadata"]["historical_lane_mutated"]
        )
        self.assertFalse(
            cursor["metadata"]["live_lane_mutated"]
        )
        self.assertFalse(
            cursor["metadata"]["counterpart_state_mutated"]
        )

    def test_historical_reconstruction_cursor_deduplicates_verified_source_manifest(self):
        first = (
            self.historian.resolve_historical_reconstruction_cursor(
                relation_id=self.relation_id,
            )
        )
        second = (
            self.historian.resolve_historical_reconstruction_cursor(
                relation_id=self.relation_id,
            )
        )
        self.assertEqual(
            first["cursor_id"],
            second["cursor_id"],
        )
        self.assertTrue(second["deduplicated"])
        listed = (
            self.historian.list_historical_reconstruction_cursors(
                self.relation_id
            )
        )
        self.assertEqual(len(listed), 1)

    def test_historical_reconstruction_cursor_requires_one_current_primary(self):
        bad_sources = [
            {
                "source_id": "a",
                "source_ref": "a.md",
                "source_role": "reconstruction",
                "source_state": "SUPERSEDED_CURSOR",
                "precedence": 10,
                "complete_through": "2025-10-19 EOD",
                "visible_through": "2025-10-20 ~17:02",
                "completeness": "PARTIAL",
                "next_ingest": "2025-10-20 continuation",
            }
        ]
        with patch(
            "services.relational.msc_relational_historian."
            "HISTORICAL_RECONSTRUCTION_CURSOR_SOURCES",
            bad_sources,
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "exactly one current primary reconstruction source",
            ):
                self.historian.resolve_historical_reconstruction_cursor(
                    relation_id=self.relation_id,
                )

    def test_historical_reconstruction_cursor_tamper_blocks_dedupe(self):
        cursor = (
            self.historian.resolve_historical_reconstruction_cursor(
                relation_id=self.relation_id,
            )
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_historical_reconstruction_cursors
                SET visible_through='2099-01-01'
                WHERE cursor_id=?
                """,
                (cursor["cursor_id"],),
            )
        verification = (
            self.historian.verify_historical_reconstruction_cursor(
                cursor["cursor_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "historical_reconstruction_cursor_visible_through_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing cursor readback verification failed",
        ):
            self.historian.resolve_historical_reconstruction_cursor(
                relation_id=self.relation_id,
            )

    def test_gap015_cursor_sources_match_frozen_inventory_paths(self):
        from services.migrations.msc_learning_thor_source_inventory import (
            load_source_inventory_lock,
        )

        lock = load_source_inventory_lock()
        sizes = {item["path"]: int(item["size_bytes"]) for item in lock["records"]}
        expected = {
            "Historical Reconstruction Current Head.json": 1670,
            "Thor-Els Historical Reconstruction through 2025-10-20 PARTIAL.md": 110420,
            "Thor-Els Historical Reconstruction CURRENT.md": 121234,
        }
        cursor = self.historian.resolve_historical_reconstruction_cursor(
            relation_id=self.relation_id
        )
        self.assertEqual(cursor["source_cutoff"], "2026-09-30")
        self.assertEqual(
            {item["source_ref"] for item in cursor["source_candidates"]},
            set(expected),
        )
        for name, size in expected.items():
            with self.subTest(source=name):
                self.assertEqual(
                    sizes["/Learning Thor/Historical Reconstruction/" + name],
                    size,
                )
        self.assertTrue(cursor["verification"]["ok"])

    def test_gap015_partial_checkpoint_is_not_overwritten_by_later_head(self):
        cursor = self.historian.resolve_historical_reconstruction_cursor(
            relation_id=self.relation_id
        )
        candidates = {
            item["source_id"]: item for item in cursor["source_candidates"]
        }
        partial = candidates["historical-reconstruction-partial-oct20"]
        self.assertEqual(partial["complete_through"], "2025-10-19 EOD")
        self.assertEqual(partial["visible_through"], "2025-10-20 ~17:02")
        self.assertEqual(partial["completeness"], "PARTIAL")
        self.assertEqual(partial["next_ingest"], "2025-10-20 continuation")
        self.assertEqual(partial["source_state"], "SUPERSEDED_CURSOR")
        self.assertEqual(cursor["complete_through"],
                         "2025-10-20 EOD (supplied horizon ~19:05)")
        self.assertEqual(cursor["visible_through"], "2025-10-20 ~19:05")
        self.assertEqual(cursor["next_ingest"], "2025-10-21")
        self.assertFalse(cursor["metadata"]["later_dates_implied_complete"])
        self.assertTrue(
            cursor["metadata"]["future_hard_anchor_is_not_reconstruction_completeness"]
        )
        listed = self.historian.list_historical_reconstruction_cursors(
            self.relation_id
        )
        self.assertEqual(listed[0]["source_candidates"], cursor["source_candidates"])

    def test_gap015_conflicting_current_primaries_fail_closed(self):
        from services.relational.msc_relational_historian import (
            HISTORICAL_RECONSTRUCTION_CURSOR_SOURCES,
        )

        sources = [dict(item) for item in HISTORICAL_RECONSTRUCTION_CURSOR_SOURCES]
        # Synthetic conflict: neither precedence nor a later-looking title
        # authorizes a second primary in the frozen source manifest.
        sources.append({
            **sources[-1],
            "source_id": "synthetic-conflicting-primary",
            "source_ref": "Synthetic later CURRENT.md",
            "precedence": 999,
        })
        with patch(
            "services.relational.msc_relational_historian."
            "HISTORICAL_RECONSTRUCTION_CURSOR_SOURCES",
            sources,
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "exactly one current primary reconstruction source",
            ):
                self.historian.resolve_historical_reconstruction_cursor(
                    relation_id=self.relation_id
                )
        self.assertEqual(
            self.historian.list_historical_reconstruction_cursors(self.relation_id),
            [],
        )

    def test_gap013_lock_distinguishes_missing_narrative_from_runtime(self):
        from services.migrations.msc_learning_thor_source_inventory import (
            load_source_inventory_lock,
        )

        lock = load_source_inventory_lock()
        paths = {item["path"] for item in lock["records"]}
        expected = {
            "2026-09-24": {
                "Growth Engine Runtime/Daily/GE_Current_Day_Event_Register_2026-09-24.jsonl",
                "Growth Engine Runtime/Daily/GE_Daily_State_2026-09-24.json",
                "Growth Engine Runtime/State/GE_Next_Day_Boot_Checkpoint_2026-09-24.json",
            },
            "2026-09-25": {
                "Growth Engine Runtime/State/GE_Next_Day_Boot_Checkpoint_2026-09-25.json",
            },
        }
        for day, runtime_paths in expected.items():
            with self.subTest(day=day):
                self.assertNotIn(
                    "/Learning Thor/Daily Growth Tracker " + day + ".md", paths
                )
                guard = self.historian.assess_growth_tracker_source_guard(
                    relation_id=self.relation_id, local_date=day
                )
                self.assertEqual(guard["narrative_source_count"], 0)
                self.assertEqual(guard["runtime_source_count"], len(runtime_paths))
                actual = {
                    item["relative_path"]
                    for item in guard["source_projection"]["growth_runtime"]["artifacts"]
                }
                self.assertEqual(actual, runtime_paths)
                self.assertTrue(all("/Learning Thor/" + p in paths for p in actual))
                self.assertEqual(guard["status"], "MISSING_NARRATIVE_RUNTIME_AVAILABLE")
                self.assertTrue(guard["verification"]["ok"])

    def test_gap013_conversation_supplement_does_not_recover_original_narrative(self):
        for day in ("2026-09-24", "2026-09-25"):
            with self.subTest(day=day):
                original = self.historian.assess_growth_tracker_source_guard(
                    relation_id=self.relation_id, local_date=day
                )
                event = self.store.record_event(
                    relation_id=self.relation_id,
                    source_kind="ingest_artifact",
                    source_ref="Synthetic Growth Repair Supplement.md",
                    source_revision_id="synthetic-v1",
                    evidence_unit_id="gap013-supplement-" + day,
                    event_time=day + "T12:00:00-05:00",
                    available_to_engine_at="2026-09-30T12:00:00-05:00",
                    source_tier="tier2",
                    modality="message",
                    summary="Synthetic conversation-derived supplement fixture.",
                    metadata={
                        "package": {
                            "source_class": "CONVERSATION_DERIVED_SUPPLEMENT",
                            "project_relative_path": "Synthetic Growth Repair Supplement.md",
                        }
                    },
                )
                current = self.historian.assess_growth_tracker_source_guard(
                    relation_id=self.relation_id, local_date=day
                )
                self.assertEqual(current["status"], "MISSING_NARRATIVE_RUNTIME_AVAILABLE")
                self.assertEqual(current["narrative_source_count"], 0)
                self.assertNotIn(event["event_id"], current["indexed_event_ids"])
                self.assertEqual(
                    current["source_projection"]["growth_tracker_narrative"]["indexed_recovery_events"],
                    [],
                )
                self.assertTrue(self.historian.verify_growth_tracker_source_guard(
                    original["assessment_id"]
                )["ok"])
                self.assertTrue(current["verification"]["ok"])

    def test_growth_tracker_source_guard_preserves_sept24_gap_and_runtime(self):
        before = self.store.state(self.relation_id)["summary"]
        guard = self.historian.assess_growth_tracker_source_guard(
            relation_id=self.relation_id,
            local_date="2026-09-24",
        )
        after = self.store.state(self.relation_id)["summary"]

        self.assertEqual(
            guard["status"],
            "MISSING_NARRATIVE_RUNTIME_AVAILABLE",
        )
        self.assertEqual(guard["narrative_source_count"], 0)
        self.assertEqual(guard["runtime_source_count"], 3)
        self.assertEqual(
            guard["source_projection"]["growth_tracker_narrative"]["status"],
            "ORIGINAL_MISSING_AT_AUDIT_CUTOFF",
        )
        self.assertEqual(
            guard["source_projection"]["growth_runtime"]["inventory_status"],
            "AVAILABLE_IN_SOURCE_INVENTORY",
        )
        self.assertFalse(
            guard["source_projection"]["distinction"][
                "runtime_artifacts_fill_narrative_gap"
            ]
        )
        self.assertEqual(before, after)
        self.assertTrue(guard["verification"]["ok"])

    def test_growth_tracker_source_guard_preserves_sept25_gap_and_runtime(self):
        guard = self.historian.assess_growth_tracker_source_guard(
            relation_id=self.relation_id,
            local_date="2026-09-25",
        )
        self.assertEqual(
            guard["status"],
            "MISSING_NARRATIVE_RUNTIME_AVAILABLE",
        )
        self.assertEqual(guard["narrative_source_count"], 0)
        self.assertEqual(guard["runtime_source_count"], 1)
        runtime = guard["source_projection"]["growth_runtime"]
        self.assertEqual(len(runtime["artifacts"]), 1)
        self.assertTrue(
            runtime["artifacts"][0]["relative_path"].endswith(
                "GE_Next_Day_Boot_Checkpoint_2026-09-25.json"
            )
        )

    def test_growth_tracker_source_guard_keeps_indexed_runtime_separate(self):
        runtime = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=(
                "Growth Engine Runtime/Daily/"
                "GE_Daily_State_2026-09-24.json"
            ),
            source_revision_id="runtime-v1",
            evidence_unit_id="runtime-sept24",
            event_time="2026-09-24T08:00:00-05:00",
            available_to_engine_at="2026-09-24T08:00:00-05:00",
            source_tier="tier2",
            modality="growth_runtime",
            summary="Growth runtime state only.",
            metadata={
                "package": {
                    "artifact_class":
                        "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
                    "project_relative_path": (
                        "Growth Engine Runtime/Daily/"
                        "GE_Daily_State_2026-09-24.json"
                    ),
                }
            },
        )
        guard = self.historian.assess_growth_tracker_source_guard(
            relation_id=self.relation_id,
            local_date="2026-09-24",
        )
        runtime_projection = (
            guard["source_projection"]["growth_runtime"]
        )
        narrative_projection = (
            guard["source_projection"][
                "growth_tracker_narrative"
            ]
        )
        self.assertIn(
            runtime["event_id"],
            guard["indexed_event_ids"],
        )
        self.assertEqual(
            runtime_projection["indexed_events"][0]["source_class"],
            "growth_runtime",
        )
        self.assertEqual(
            narrative_projection["indexed_recovery_events"],
            [],
        )
        self.assertFalse(
            guard["metadata"][
                "runtime_artifact_promoted_to_narrative"
            ]
        )

    def test_growth_tracker_source_guard_does_not_invent_gap_on_other_dates(self):
        guard = self.historian.assess_growth_tracker_source_guard(
            relation_id=self.relation_id,
            local_date="2026-09-23",
        )
        self.assertEqual(
            guard["status"],
            "NO_MIGRATED_SOURCE_GAP_ASSERTION",
        )
        self.assertEqual(
            guard["source_projection"]["growth_tracker_narrative"]["status"],
            "UNKNOWN_NOT_ASSERTED",
        )
        self.assertFalse(
            guard["source_projection"]["distinction"][
                "absence_outside_registered_gap_proves_missing"
            ]
        )

    def test_growth_tracker_source_guard_freezes_receipt_before_later_recovery(self):
        original = self.historian.assess_growth_tracker_source_guard(
            relation_id=self.relation_id,
            local_date="2026-09-24",
        )
        recovered = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="Daily Growth Tracker 2026-09-24.md",
            source_revision_id="recovered-v1",
            evidence_unit_id="recovered-growth-tracker-sept24",
            event_time="2026-09-24T20:00:00-05:00",
            available_to_engine_at="2026-09-30T12:00:00-05:00",
            source_tier="tier2",
            modality="growth_tracker_narrative",
            summary="Later recovered source artifact.",
            metadata={
                "package": {
                    "artifact_class": "PERSONAL_GROWTH_RUNTIME",
                    "project_relative_path":
                        "Daily Growth Tracker 2026-09-24.md",
                }
            },
        )
        old_verification = (
            self.historian.verify_growth_tracker_source_guard(
                original["assessment_id"]
            )
        )
        self.assertTrue(old_verification["ok"])

        current = self.historian.assess_growth_tracker_source_guard(
            relation_id=self.relation_id,
            local_date="2026-09-24",
        )
        self.assertEqual(
            current["status"],
            "SOURCE_GAP_RECOVERY_REQUIRES_RECONCILIATION",
        )
        self.assertIn(
            recovered["event_id"],
            current["indexed_event_ids"],
        )
        self.assertTrue(
            current["metadata"]["source_gap_preserved"]
        )
        self.assertFalse(
            current["metadata"][
                "indexed_recovery_auto_rewrites_audit_gap"
            ]
        )

    def test_growth_tracker_source_guard_rejects_future_sequence(self):
        with self.assertRaisesRegex(
            ValueError,
            "through_sequence exceeds current relation horizon",
        ):
            self.historian.assess_growth_tracker_source_guard(
                relation_id=self.relation_id,
                local_date="2026-09-24",
                through_sequence=1,
            )

    def test_growth_tracker_source_guard_tamper_blocks_dedupe(self):
        guard = self.historian.assess_growth_tracker_source_guard(
            relation_id=self.relation_id,
            local_date="2026-09-24",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_growth_tracker_source_guards
                SET source_projection_json='{}'
                WHERE assessment_id=?
                """,
                (guard["assessment_id"],),
            )
        verification = (
            self.historian.verify_growth_tracker_source_guard(
                guard["assessment_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "growth_tracker_source_projection_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing source-guard readback verification failed",
        ):
            self.historian.assess_growth_tracker_source_guard(
                relation_id=self.relation_id,
                local_date="2026-09-24",
                through_sequence=guard["through_sequence"],
            )

    def test_mode_boundary_replay_freezes_decision_version_at_cutoff(self):
        event = self.add_event("01", "mode-replay")
        first = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="historian",
            decision_kind="mode_boundary_fixture",
            decision={"class": "first"},
            confidence=0.7,
            source_tier="tier1",
            model_epoch="mode-1",
            decision_schema="MSC-MODE-FIXTURE-1.0",
            prestate={"fixture": "first"},
        )
        second = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="historian",
            decision_kind="mode_boundary_fixture",
            decision={"class": "second"},
            confidence=0.8,
            source_tier="tier1",
            model_epoch="mode-2",
            decision_schema="MSC-MODE-FIXTURE-2.0",
            prestate={"fixture": "second"},
            supersedes_decision_id=first["decision_id"],
        )
        with self.store.connect() as con:
            con.execute(
                "UPDATE derived_decisions SET created_at=? WHERE decision_id=?",
                (
                    "2026-09-15T17:01:00+00:00",
                    first["decision_id"],
                ),
            )
            con.execute(
                "UPDATE derived_decisions SET created_at=? WHERE decision_id=?",
                (
                    "2026-09-15T17:03:00+00:00",
                    second["decision_id"],
                ),
            )

        boundary = self.historian.assess_mode_boundary(
            relation_id=self.relation_id,
            requested_mode="replay",
            knowledge_cutoff="2026-09-15T17:02:00+00:00",
        )
        self.assertEqual(
            boundary["status"],
            "REPLAY_FROZEN_DECISIONS",
        )
        self.assertEqual(
            boundary["requested_mode"],
            "replay",
        )
        self.assertIn(
            first["decision_id"],
            boundary["decision_ids"],
        )
        self.assertNotIn(
            second["decision_id"],
            boundary["decision_ids"],
        )
        self.assertTrue(
            boundary["metadata"]["replay_read_only"]
        )
        self.assertFalse(
            boundary["metadata"]["replay_reinference_performed"]
        )
        self.assertTrue(boundary["verification"]["ok"])

    def test_mode_boundary_replay_default_horizons_freeze_later_changes(self):
        event = self.add_event("01", "mode-default")
        first = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="historian",
            decision_kind="mode_boundary_default",
            decision={"class": "original"},
            confidence=0.7,
            source_tier="tier1",
            model_epoch="mode-default-1",
            decision_schema="MSC-MODE-DEFAULT-1.0",
            prestate={"fixture": "original"},
        )
        with patch(
            "services.relational.msc_relational_historian.now",
            return_value="2026-10-01T12:00:00+00:00",
        ):
            boundary = self.historian.assess_mode_boundary(
                relation_id=self.relation_id,
                requested_mode="replay",
            )
        self.assertEqual(
            boundary["knowledge_cutoff"],
            "2026-10-01T12:00:00+00:00",
        )
        self.assertEqual(
            boundary["through_sequence"],
            event["ingest_sequence"],
        )

        second = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="historian",
            decision_kind="mode_boundary_default",
            decision={"class": "later"},
            confidence=0.9,
            source_tier="tier1",
            model_epoch="mode-default-2",
            decision_schema="MSC-MODE-DEFAULT-2.0",
            prestate={"fixture": "later"},
            supersedes_decision_id=first["decision_id"],
        )
        with self.store.connect() as con:
            con.execute(
                "UPDATE derived_decisions SET created_at=? WHERE decision_id=?",
                (
                    "2026-10-01T12:05:00+00:00",
                    second["decision_id"],
                ),
            )
        verification = self.historian.verify_mode_boundary(
            boundary["boundary_id"]
        )
        self.assertTrue(verification["ok"])

    def test_mode_boundary_reanalysis_records_requirements_without_executing(self):
        event = self.add_event("01", "mode-reanalysis")
        prior = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="temporal",
            decision_kind="mode_boundary_reanalysis",
            decision={"class": "prior"},
            confidence=0.6,
            source_tier="tier2",
            model_epoch="reanalyze-1",
            decision_schema="MSC-REANALYZE-1.0",
            prestate={"fixture": "prior"},
        )
        before = self.store.decision_records(
            self.relation_id,
        )
        boundary = self.historian.assess_mode_boundary(
            relation_id=self.relation_id,
            requested_mode="reanalysis",
            prior_decision_id=prior["decision_id"],
        )
        after = self.store.decision_records(
            self.relation_id,
        )
        self.assertEqual(len(before), len(after))
        self.assertEqual(
            boundary["status"],
            "REANALYSIS_EXPLICIT_VERSIONING_REQUIRED",
        )
        self.assertEqual(
            boundary["metadata"]["reanalysis_validation_owner"],
            "temporal",
        )
        self.assertTrue(
            boundary["metadata"]["reanalysis_validation_required"]
        )
        self.assertTrue(
            boundary["metadata"]["reanalysis_new_version_required"]
        )
        self.assertFalse(
            boundary["metadata"]["reanalysis_executed_by_boundary"]
        )
        self.assertTrue(boundary["verification"]["ok"])

    def test_mode_boundary_reanalysis_receipt_survives_later_supersession(self):
        event = self.add_event("01", "mode-reanalysis-later")
        prior = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="temporal",
            decision_kind="mode_boundary_later",
            decision={"class": "prior"},
            confidence=0.6,
            source_tier="tier2",
            model_epoch="reanalyze-later-1",
            decision_schema="MSC-REANALYZE-LATER-1.0",
            prestate={"fixture": "prior"},
        )
        boundary = self.historian.assess_mode_boundary(
            relation_id=self.relation_id,
            requested_mode="reanalysis",
            prior_decision_id=prior["decision_id"],
        )
        result = self.store.reanalyze_decision(
            relation_id=self.relation_id,
            prior_decision_id=prior["decision_id"],
            decision={"class": "new"},
            confidence=0.9,
            model_epoch="reanalyze-later-2",
            decision_schema="MSC-REANALYZE-LATER-2.0",
            rationale="Explicit fixture reanalysis.",
            validation={
                "validation_id": "mode-boundary-validation",
                "status": "approved",
                "owner_engine": "temporal",
                "validated_by": "owner-test",
            },
        )
        self.assertEqual(result["mode"], "reanalysis")
        verification = self.historian.verify_mode_boundary(
            boundary["boundary_id"]
        )
        self.assertTrue(verification["ok"])

    def test_mode_boundary_rejects_implicit_reinference_mode(self):
        with self.assertRaisesRegex(
            ValueError,
            "reinference is not an executable mode",
        ):
            self.historian.assess_mode_boundary(
                relation_id=self.relation_id,
                requested_mode="reinference",
            )

    def test_mode_boundary_rejects_cross_mode_parameters(self):
        event = self.add_event("01", "mode-cross-params")
        prior = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="historian",
            decision_kind="mode_cross_params",
            decision={"class": "prior"},
            confidence=0.6,
            source_tier="tier2",
            model_epoch="cross-1",
            decision_schema="MSC-CROSS-1.0",
            prestate={"fixture": "prior"},
        )
        with self.assertRaisesRegex(
            ValueError,
            "replay does not accept prior_decision_id",
        ):
            self.historian.assess_mode_boundary(
                relation_id=self.relation_id,
                requested_mode="replay",
                prior_decision_id=prior["decision_id"],
            )
        with self.assertRaisesRegex(
            ValueError,
            "reanalysis mode does not accept replay horizons",
        ):
            self.historian.assess_mode_boundary(
                relation_id=self.relation_id,
                requested_mode="reanalysis",
                prior_decision_id=prior["decision_id"],
                knowledge_cutoff="2026-09-15T17:00:00+00:00",
            )

    def test_mode_boundary_tamper_blocks_dedupe(self):
        self.add_event("01", "mode-tamper")
        boundary = self.historian.assess_mode_boundary(
            relation_id=self.relation_id,
            requested_mode="replay",
            knowledge_cutoff="2026-10-01T12:00:00+00:00",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_historian_mode_boundaries
                SET boundary_fingerprint='tampered'
                WHERE boundary_id=?
                """,
                (boundary["boundary_id"],),
            )
        verification = self.historian.verify_mode_boundary(
            boundary["boundary_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "mode_boundary_fingerprint_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing mode-boundary readback verification failed",
        ):
            self.historian.assess_mode_boundary(
                relation_id=self.relation_id,
                requested_mode="replay",
                through_sequence=boundary["through_sequence"],
                knowledge_cutoff=boundary["knowledge_cutoff"],
            )

    def test_multiple_turns_in_one_episode_do_not_become_independent_anchors(self):
        self.add_event("01", "burst-1", domain="affection")
        self.add_event("02", "burst-1", domain="affection")
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="burst-1",
            context_regime="normal",
            domains=["affection"],
            control_role="case",
            independence_key="burst-1",
        )
        result = self.historian.query_patterns(
            self.relation_id,
            context_regime="normal",
            domain="affection",
        )
        self.assertEqual(result["summary"]["episode_count"], 1)
        self.assertEqual(result["summary"]["independent_anchor_count"], 1)
        self.assertEqual(result["episodes"][0]["event_count"], 2)
        self.assertTrue(
            result["independence"]["multiple_turns_in_burst_are_not_longitudinal_anchors"]
        )

    def test_shared_independence_key_caps_correlated_episodes(self):
        self.add_event("01", "episode-a")
        self.add_event("02", "episode-b")
        for episode in ("episode-a", "episode-b"):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime="travel",
                control_role="case",
                independence_key="same-source-burst",
            )
        result = self.historian.query_patterns(self.relation_id)
        self.assertEqual(result["summary"]["episode_count"], 2)
        self.assertEqual(result["summary"]["independent_anchor_count"], 1)
        self.assertEqual(
            result["independence"]["groups"]["same-source-burst"],
            ["episode-a", "episode-b"],
        )

    def test_controls_contradictions_and_sampling_bias_are_explicit(self):
        roles = [
            ("case-1", "case", "telegram"),
            ("control-1", "negative_control", "telegram"),
            ("contradiction-1", "contradictory", "telegram"),
            ("neutral-1", "neutral_control", "sms"),
        ]
        for index, (episode, role, channel) in enumerate(roles, start=1):
            self.add_event(f"0{index}", episode, channel=channel)
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime="normal",
                control_role=role,
            )
        result = self.historian.query_patterns(self.relation_id)
        self.assertEqual(result["summary"]["negative_or_neutral_control_count"], 2)
        self.assertEqual(result["summary"]["contradictory_example_count"], 1)
        self.assertFalse(result["sampling_bias"]["channel_concentration_warning"])
        self.assertTrue(result["sampling_bias"]["absence_is_not_inactivity"])

    def test_annotation_is_versioned_not_overwritten(self):
        self.add_event("01", "episode-a")
        first = self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="episode-a",
            context_regime="unknown",
            control_role="unknown",
        )
        second = self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="episode-a",
            context_regime="normal",
            control_role="case",
            note="owner corrected classification",
        )
        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT version,active FROM relational_episode_annotations
                WHERE relation_id=? AND episode_id=?
                ORDER BY version
                """,
                (self.relation_id, "episode-a"),
            ).fetchall()
        self.assertEqual([(row["version"], row["active"]) for row in rows], [(1, 0), (2, 1)])

    def test_historian_is_not_hidden_state_or_evidence_authority(self):
        self.add_event("01", "episode-a")
        result = self.historian.query_patterns(self.relation_id)
        self.assertFalse(result["authority"]["creates_evidence"])
        self.assertFalse(result["authority"]["hidden_state_oracle"])
        self.assertFalse(result["authority"]["same_event_post_state_allowed"])
        self.assertFalse(result["authority"]["historical_prior_is_current_fact"])

    def test_late_evidence_addendum_versions_without_rewriting_frozen_history(self):
        self.freeze_date(source_horizon_sequence=0)
        first_event = self.add_event(
            "01",
            "late-episode-a",
            available_to_engine_at="2026-09-16T08:00:00-05:00",
            runtime_eligible=False,
            event_origin="migrated_legacy_derivation",
        )
        with self.store.connect() as con:
            frozen_before = dict(
                con.execute(
                    """
                    SELECT * FROM relational_formal_eod_freezes
                    WHERE relation_id=? AND close_date=?
                    """,
                    (self.relation_id, "2026-09-15"),
                ).fetchone()
            )

        first = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=first_event["event_id"],
            note="recovered after formal close",
        )
        second_event = self.add_event(
            "02",
            "late-episode-b",
            available_to_engine_at="2026-09-17T09:00:00-05:00",
            runtime_eligible=False,
            event_origin="migrated_legacy_derivation",
        )
        second = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=second_event["event_id"],
        )

        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)
        self.assertEqual(
            second["evidence_event_ids"],
            [first_event["event_id"], second_event["event_id"]],
        )
        self.assertEqual(
            second["prior_addendum_id"],
            first["addendum_id"],
        )
        self.assertTrue(second["verification"]["ok"])
        self.assertFalse(
            second["verification"]["authority"][
                "formal_history_rewritten"
            ]
        )
        self.assertFalse(
            second["metadata"]["historical_reconstruction_performed"]
        )

        versions = self.historian.list_late_evidence_addenda(
            self.relation_id,
            close_date="2026-09-15",
        )
        self.assertEqual(
            [(item["version"], item["active"]) for item in versions],
            [(2, True), (1, False)],
        )
        with self.store.connect() as con:
            frozen_after = dict(
                con.execute(
                    """
                    SELECT * FROM relational_formal_eod_freezes
                    WHERE relation_id=? AND close_date=?
                    """,
                    (self.relation_id, "2026-09-15"),
                ).fetchone()
            )
            runtime_flags = [
                row["runtime_eligible"]
                for row in con.execute(
                    """
                    SELECT runtime_eligible FROM evidence_events
                    WHERE event_id IN (?,?)
                    ORDER BY ingest_sequence
                    """,
                    (
                        first_event["event_id"],
                        second_event["event_id"],
                    ),
                ).fetchall()
            ]
        self.assertEqual(frozen_before, frozen_after)
        self.assertEqual(runtime_flags, [0, 0])

    def test_late_evidence_addendum_is_idempotent_for_same_event(self):
        self.freeze_date(source_horizon_sequence=0)
        event = self.add_event(
            "01",
            "late-episode",
            available_to_engine_at="2026-09-16T08:00:00-05:00",
            runtime_eligible=False,
            event_origin="migrated_legacy_derivation",
        )
        first = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=event["event_id"],
        )
        repeated = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=event["event_id"],
        )
        self.assertEqual(repeated["addendum_id"], first["addendum_id"])
        self.assertTrue(repeated["deduplicated"])
        self.assertEqual(
            len(
                self.historian.list_late_evidence_addenda(
                    self.relation_id,
                    close_date="2026-09-15",
                )
            ),
            1,
        )

    def test_late_evidence_addendum_rejects_evidence_already_in_frozen_horizon(self):
        event = self.add_event("01", "already-known")
        self.freeze_date(
            source_horizon_sequence=int(event["ingest_sequence"])
        )
        with self.assertRaisesRegex(
            ValueError,
            "already inside the frozen source horizon",
        ):
            self.historian.record_late_evidence_addendum(
                relation_id=self.relation_id,
                close_date="2026-09-15",
                evidence_event_id=event["event_id"],
            )

    def test_late_evidence_addendum_hash_tamper_is_detected(self):
        self.freeze_date(source_horizon_sequence=0)
        event = self.add_event(
            "01",
            "late-episode",
            available_to_engine_at="2026-09-16T08:00:00-05:00",
            runtime_eligible=False,
            event_origin="migrated_legacy_derivation",
        )
        addendum = self.historian.record_late_evidence_addendum(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            evidence_event_id=event["event_id"],
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_late_evidence_addenda
                SET addendum_sha256='tampered'
                WHERE addendum_id=?
                """,
                (addendum["addendum_id"],),
            )
        verification = self.historian.verify_late_evidence_addendum(
            addendum["addendum_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "addendum_hash_mismatch",
            verification["errors"],
        )


if __name__ == "__main__":
    unittest.main()
