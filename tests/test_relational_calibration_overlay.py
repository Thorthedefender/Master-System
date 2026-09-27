import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_overlay import (
    RelationalCalibrationOverlay,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class RelationalCalibrationOverlayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
        )
        self.relation_id = relation["relation_id"]
        self.overlay = RelationalCalibrationOverlay(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def test_operational_wall_and_calibration_overlay_remain_separate(self):
        item = self.overlay.set_overlay(
            relation_id=self.relation_id,
            node_key="REL",
            coordinate_key="openness",
            operational_center=4,
            calibration_center=5,
            calibration_tolerance=5,
            sensor_status="EARLY_CALIBRATION",
            measurement_architecture="MSC-MUAC-0.3_R6",
            source_kind="retrospective_calibration",
            source_ref="fixture-calibration",
            scale_min=0,
            scale_max=10,
        )
        self.assertEqual(item["operational_center"], 4)
        self.assertEqual(item["calibration_center"], 5)
        self.assertEqual(item["interval"]["lower"], 0)
        self.assertEqual(item["interval"]["upper"], 10)

        state = self.overlay.state(self.relation_id)
        self.assertFalse(
            state["laws"]["operational_wall_equals_calibration_overlay"]
        )
        self.assertFalse(
            state["laws"]["local_nonproof_equals_aggregate_absence"]
        )

    def test_evidence_hard_coordinates_cannot_be_widened(self):
        for node, coordinate in (
            ("R", "selection"),
            ("REL", "formal_selection"),
            ("E", "rel"),
        ):
            with self.assertRaisesRegex(ValueError, "evidence-hard"):
                self.overlay.set_overlay(
                    relation_id=self.relation_id,
                    node_key=node,
                    coordinate_key=coordinate,
                    operational_center=0,
                    calibration_center=0,
                    calibration_tolerance=5,
                    sensor_status="EARLY_CALIBRATION",
                    measurement_architecture="MSC-MUAC-0.3_R6",
                    source_kind="fixture",
                    source_ref=f"{node}:{coordinate}",
                )

    def test_duplicate_anchor_cannot_narrow_tolerance(self):
        overlay = self.overlay.set_overlay(
            relation_id=self.relation_id,
            node_key="REL",
            coordinate_key="openness",
            operational_center=4,
            calibration_center=5,
            calibration_tolerance=5,
            sensor_status="EARLY_CALIBRATION",
            measurement_architecture="MSC-MUAC-0.3_R6",
            source_kind="fixture",
            source_ref="calibration-seed",
            scale_min=0,
            scale_max=10,
        )
        first = self.overlay.record_residual(
            relation_id=self.relation_id,
            overlay_id=overlay["overlay_id"],
            independence_key="independent-episode-1",
            anchor_type="cross_day_recurrence",
            informative_anchor=True,
            observed_event_class="same-domain recurrence",
            event_implied_direction="supports center",
            operational_wall_delta=0,
            residual=0,
            proposed_tolerance=4,
            apply_update=True,
            sensor_status="PARTIALLY_CALIBRATED",
            reason="Independent cross-day recurrence.",
        )
        self.assertTrue(first["applied"])
        self.assertEqual(
            first["overlay_after"]["calibration_tolerance"],
            4,
        )

        current = first["overlay_after"]
        with self.assertRaisesRegex(ValueError, "independent anchor"):
            self.overlay.record_residual(
                relation_id=self.relation_id,
                overlay_id=current["overlay_id"],
                independence_key="independent-episode-1",
                anchor_type="cross_day_recurrence",
                informative_anchor=True,
                observed_event_class="duplicate copy",
                event_implied_direction="same",
                operational_wall_delta=0,
                residual=0,
                proposed_tolerance=3,
                apply_update=True,
                reason="Duplicate evidence must not tighten sensor.",
            )

    def test_noninformative_anchor_can_record_residual_without_moving_overlay(self):
        overlay = self.overlay.set_overlay(
            relation_id=self.relation_id,
            node_key="DC",
            coordinate_key="openness",
            operational_center=4,
            calibration_center=5,
            calibration_tolerance=5,
            sensor_status="TAPED",
            measurement_architecture="MSC-MUAC-0.3_R6",
            source_kind="fixture",
            source_ref="dc-calibration",
            scale_min=0,
            scale_max=10,
        )
        residual = self.overlay.record_residual(
            relation_id=self.relation_id,
            overlay_id=overlay["overlay_id"],
            independence_key="copy-1",
            anchor_type="corroborating_copy",
            informative_anchor=False,
            observed_event_class="corroborating screenshot",
            event_implied_direction="same",
            operational_wall_delta=0,
            residual=0.2,
            proposed_center=5.2,
            apply_update=True,
            reason="Corroboration is useful provenance but not an independent anchor.",
        )
        self.assertFalse(residual["applied"])
        self.assertEqual(
            residual["overlay_after"]["calibration_center"],
            5,
        )
        self.assertFalse(residual["operational_wall_mutated"])

    def test_same_day_settlement_cannot_install_structural_floor(self):
        candidate = self.overlay.create_floor_candidate(
            relation_id=self.relation_id,
            node_key="R",
            coordinate_key="openness",
            current_floor=6,
            proposed_floor=8,
            independence_keys=["branch-care", "branch-work", "branch-play"],
            support_evaluation={
                "multi_observation": True,
                "single_day_only": True,
                "settlement_density": "UP",
            },
            source_ref="formal-eod-fixture",
        )
        self.assertEqual(candidate["status"], "WATCH")
        with self.assertRaisesRegex(ValueError, "not structurally eligible"):
            self.overlay.promote_floor(
                candidate["floor_candidate_id"],
                owner_confirmed=True,
            )

    def test_multi_observation_floor_candidate_requires_owner_promotion(self):
        candidate = self.overlay.create_floor_candidate(
            relation_id=self.relation_id,
            node_key="Aff",
            coordinate_key="value",
            current_floor=80,
            proposed_floor=82,
            independence_keys=[
                "cross-day-1",
                "cross-context-2",
                "heterogeneous-load-3",
            ],
            support_evaluation={
                "multi_observation": True,
                "single_day_only": False,
                "cross_day": True,
                "heterogeneous_load": True,
            },
            source_ref="multi-day-settlement",
        )
        self.assertEqual(candidate["status"], "CANDIDATE")
        with self.assertRaisesRegex(ValueError, "owner confirmation"):
            self.overlay.promote_floor(
                candidate["floor_candidate_id"],
                owner_confirmed=False,
            )
        promoted = self.overlay.promote_floor(
            candidate["floor_candidate_id"],
            owner_confirmed=True,
        )
        self.assertEqual(promoted["status"], "PROMOTED")
        self.assertTrue(promoted["owner_confirmed"])


if __name__ == "__main__":
    unittest.main()
