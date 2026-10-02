import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_vapor_field import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    VaporFieldEngine,
)


class VaporFieldEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = self.relation["relation_id"]
        self.engine = VaporFieldEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def field(
        *,
        presence="STRONG YES",
        density="HIGH",
        persistence="EPISODIC",
        coherence="DOMAIN_COHERENT",
        reach_depth="GI / DC-adjacent",
        valence="MIXED / DIAGNOSTIC",
        source_diversity="MULTI-SOURCE",
    ):
        return {
            "presence": presence,
            "density": density,
            "persistence": persistence,
            "coherence": coherence,
            "reach_depth": reach_depth,
            "valence": valence,
            "source_diversity": source_diversity,
        }

    @classmethod
    def evidence(
        cls,
        evidence_id,
        *,
        domain="GI",
        horizon="current",
        vapor_field=None,
        source_identity=None,
        source_ref=None,
        source_tier="tier1",
        observed_at=None,
        event_class=None,
        metadata=None,
    ):
        item = {
            "evidence_id": evidence_id,
            "domain_key": domain,
            "horizon_kind": horizon,
            "source_ref": source_ref or ("fixture:" + evidence_id),
            "source_tier": source_tier,
            "source_identity": source_identity or ("source:" + evidence_id),
            "observed_at": observed_at or "2026-09-17T16:18:00-05:00",
            "metadata": metadata or {},
        }
        if vapor_field is not None:
            item["vapor_field"] = vapor_field
        if event_class is not None:
            item["event_class"] = event_class
        return item

    def evaluate(self, stack, *, domain="GI", horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            domain_key=domain,
            horizon_kind=horizon,
            micro_evidence_stack=stack,
        )

    def test_explicit_seven_axis_field_resolves_without_state_mutation(self):
        stack = [
            self.evidence(
                "sept17",
                vapor_field=self.field(),
                event_class="VAPOR_BURST",
            )
        ]
        before = self.store.state(self.relation_id)
        result = self.evaluate(stack)
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["vapor_field"]["density"], "HIGH")
        self.assertEqual(
            result["vapor_field"]["coherence"],
            "DOMAIN_COHERENT",
        )
        self.assertEqual(result["result_state"], "VAPOR_FIELD_RESOLVED")
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertTrue(result["vapor_burst_present"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_high_vapor_does_not_promote_selection_or_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "high",
                    vapor_field=self.field(
                        density="SATURATED_DIAGNOSTIC",
                        persistence="CROSS_DAY",
                        coherence="MULTI_DOMAIN_COHERENT",
                    ),
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["selection_promotion_applied"])
        self.assertFalse(projection["enactment_promotion_applied"])
        self.assertFalse(projection["formal_selection_inference_applied"])
        self.assertFalse(projection["consent_inference_applied"])

    def test_vapor_burst_without_explicit_field_remains_unknown(self):
        result = self.evaluate(
            [
                self.evidence(
                    "burst-only",
                    event_class="VAPOR_BURST",
                )
            ]
        )
        self.assertTrue(result["vapor_burst_present"])
        self.assertIsNone(result["vapor_field"])
        self.assertEqual(result["result_state"], "UNKNOWN_NO_VAPOR_FIELD")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "vapor_burst_auto_generates_field"
            ]
        )

    def test_source_count_does_not_override_explicit_source_diversity_axis(self):
        field = self.field(source_diversity="QUALITATIVE_DIVERSE")
        result = self.evaluate(
            [
                self.evidence(
                    "a",
                    vapor_field=field,
                    source_identity="telegram-dm",
                    observed_at="2026-09-17T12:00:00-05:00",
                ),
                self.evidence(
                    "b",
                    source_identity="group-chat",
                    observed_at="2026-09-17T13:00:00-05:00",
                ),
                self.evidence(
                    "c",
                    source_identity="telegram-dm",
                    observed_at="2026-09-17T14:00:00-05:00",
                ),
            ]
        )
        self.assertEqual(result["observed_source_diversity_count"], 2)
        self.assertEqual(
            result["vapor_field"]["source_diversity"],
            "QUALITATIVE_DIVERSE",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "source_diversity_count_overrides_explicit_field"
            ]
        )

    def test_current_and_historical_horizons_are_separate(self):
        stack = [
            self.evidence(
                "historical",
                horizon="historical",
                vapor_field=self.field(
                    density="HIGH",
                    reach_depth="historical-deep",
                ),
                observed_at="2025-10-20T17:02:00-05:00",
            ),
            self.evidence(
                "current",
                horizon="current",
                vapor_field=self.field(
                    density="MODERATE",
                    reach_depth="current-shallower",
                ),
                observed_at="2026-09-17T16:18:00-05:00",
            ),
        ]
        current = self.evaluate(stack, horizon="current")
        historical = self.evaluate(stack, horizon="historical")

        self.assertEqual(current["vapor_field"]["density"], "MODERATE")
        self.assertEqual(
            current["vapor_field"]["reach_depth"],
            "current-shallower",
        )
        self.assertEqual(historical["vapor_field"]["density"], "HIGH")
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_measurement_backfilled"
            ]
        )

    def test_empty_stack_is_explicit_unknown(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_DOMAIN_MICRO_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["vapor_field"])

    def test_target_evidence_without_field_is_unknown_not_no_traffic(self):
        result = self.evaluate(
            [
                self.evidence(
                    "uncalibrated-traffic",
                    metadata={"traffic_observed": True, "sensor_calibrated": False},
                )
            ]
        )
        self.assertEqual(result["result_state"], "UNKNOWN_NO_VAPOR_FIELD")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_calibrated_measurement_interpreted_as_no_traffic"
            ]
        )
        self.assertTrue(
            result["metadata"][
                "no_calibrated_measurement_does_not_prove_no_traffic"
            ]
        )

    def test_cross_domain_evidence_does_not_enter_target_field(self):
        stack = [
            self.evidence(
                "gi",
                domain="GI",
                vapor_field=self.field(density="HIGH"),
            ),
            self.evidence(
                "ch",
                domain="CH",
                vapor_field=self.field(
                    density="LOW",
                    reach_depth="CH-adjacent",
                ),
            ),
        ]
        gi = self.evaluate(stack, domain="GI")
        ch = self.evaluate(stack, domain="CH")

        self.assertEqual(gi["vapor_field"]["density"], "HIGH")
        self.assertEqual(ch["vapor_field"]["density"], "LOW")
        self.assertEqual(gi["target_evidence_count"], 1)
        self.assertEqual(ch["target_evidence_count"], 1)

    def test_invalid_density_rejects(self):
        bad = self.field(density="HUGE")
        with self.assertRaisesRegex(ValueError, "invalid VaporDensity"):
            self.evaluate([self.evidence("bad-density", vapor_field=bad)])

    def test_invalid_persistence_rejects(self):
        bad = self.field(persistence="FOREVER")
        with self.assertRaisesRegex(ValueError, "invalid VaporPersistence"):
            self.evaluate([self.evidence("bad-persistence", vapor_field=bad)])

    def test_invalid_coherence_rejects(self):
        bad = self.field(coherence="PERFECT")
        with self.assertRaisesRegex(ValueError, "invalid VaporCoherence"):
            self.evaluate([self.evidence("bad-coherence", vapor_field=bad)])

    def test_incomplete_field_rejects(self):
        bad = self.field()
        del bad["valence"]
        with self.assertRaisesRegex(ValueError, "missing axes"):
            self.evaluate([self.evidence("missing-axis", vapor_field=bad)])

    def test_exact_duplicate_evidence_id_deduplicates(self):
        item = self.evidence("dup", vapor_field=self.field())
        result = self.evaluate([item, dict(item)])

        self.assertEqual(len(result["micro_evidence_stack"]), 1)
        self.assertEqual(result["target_evidence_count"], 1)

    def test_conflicting_duplicate_evidence_id_rejects(self):
        first = self.evidence("dup-conflict", vapor_field=self.field())
        second = dict(first)
        second["source_ref"] = "fixture:other"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate evidence_id"):
            self.evaluate([first, second])

    def test_latest_explicit_same_domain_same_horizon_field_wins(self):
        early = self.evidence(
            "early",
            vapor_field=self.field(density="LOW"),
            observed_at="2026-09-17T10:00:00-05:00",
        )
        later = self.evidence(
            "later",
            vapor_field=self.field(
                density="HIGH",
                persistence="EPISODIC",
            ),
            observed_at="2026-09-17T16:18:00-05:00",
        )
        result = self.evaluate([later, early])

        self.assertEqual(result["selected_evidence_id"], "later")
        self.assertEqual(result["vapor_field"]["density"], "HIGH")

    def test_reordered_request_deduplicates_deterministically(self):
        early = self.evidence(
            "a",
            vapor_field=self.field(density="LOW"),
            observed_at="2026-09-17T10:00:00-05:00",
        )
        later = self.evidence(
            "b",
            vapor_field=self.field(density="HIGH"),
            observed_at="2026-09-17T16:18:00-05:00",
        )
        first = self.evaluate([later, early])
        second = self.evaluate([early, later])

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["selected_evidence_id"], "b")

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        stack = [self.evidence("tamper", vapor_field=self.field())]
        kwargs = {
            "relation_id": self.relation_id,
            "domain_key": "GI",
            "horizon_kind": "current",
            "micro_evidence_stack": stack,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE vapor_field_evaluations
                SET vapor_field_json='{"density":"LOW"}'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("vapor_field_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_field_creates_new_receipt_preserving_prior(self):
        early = self.evidence(
            "early",
            vapor_field=self.field(density="LOW"),
            observed_at="2026-09-17T10:00:00-05:00",
        )
        first = self.evaluate([early])
        later = self.evidence(
            "later",
            vapor_field=self.field(
                density="HIGH",
                persistence="CROSS_DAY",
            ),
            observed_at="2026-09-18T10:00:00-05:00",
        )
        second = self.evaluate([early, later])

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["vapor_field"]["density"], "LOW")
        self.assertEqual(second["vapor_field"]["density"], "HIGH")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-006")
        self.assertIn("AUTH-009", AUTHORITY_LAWS)
        self.assertIn("AUTH-019", AUTHORITY_LAWS)
        self.assertIn("AUTH-040", AUTHORITY_LAWS)
        result = self.evaluate(
            [
                self.evidence(
                    "authority",
                    vapor_field=self.field(),
                    event_class="VAPOR_BURST",
                )
            ]
        )
        self.assertFalse(
            result["metadata"]["vapor_burst_does_not_promote_selection"] is False
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_consent"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_frontier"]
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                domain_key="",
                horizon_kind="current",
                micro_evidence_stack=[],
            )


if __name__ == "__main__":
    unittest.main()
