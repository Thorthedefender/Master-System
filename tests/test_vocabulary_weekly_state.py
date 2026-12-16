import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_runtime import (
    RelationalRuntimeController,
)
from services.relational.msc_vocabulary_weekly_state import (
    SCHEMA,
    VocabularyWeeklyStateEngine,
)


class VocabularyWeeklyStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = RelationalCalibrationStore(root / "relational.sqlite3")
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-counterpart",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.engine = VocabularyWeeklyStateEngine(self.store)
        self.local_date = "2026-09-14"

    def tearDown(self):
        self.temp.cleanup()

    @property
    def relation_id(self):
        return self.relation["relation_id"]

    def assignment(
        self,
        *,
        word_id="word-lv-1",
        language="Latvian",
        word="māja",
        assignment_date=None,
        **overrides,
    ):
        item = {
            "source_available": True,
            "word_id": word_id,
            "language": language,
            "word": word,
            "gloss": "house",
            "assignment_date": assignment_date or self.local_date,
            "word_of_day_evaluation_id": "target-language-word-fixture",
            "source_ref": "fixture:word-assignment",
            "source_tier": "tier2",
        }
        item.update(overrides)
        return item

    def retention(self, *, word_id="word-lv-1", status="CREDITED"):
        return {
            "source_available": True,
            "items": [
                {
                    "word_id": word_id,
                    "status": status,
                    "retention_credit_evaluation_id":
                        "language-retention-fixture",
                }
            ],
            "source_ref": "fixture:retention",
            "source_tier": "tier2",
        }

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation_id,
            "local_date": self.local_date,
            "run_context": "MORNING",
            "state_horizon": "2026-09-14T08:00:00-05:00",
            "word_assignment": {"source_available": False},
            "retention_updates": {"source_available": False},
            "note": "CAP-250 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def install_word(self, **overrides):
        return self.evaluate(word_assignment=self.assignment(**overrides))

    def test_empty_week_is_explicit_not_yet_assigned(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["daily_state"], "NOT_YET_ASSIGNED")
        self.assertEqual(item["weekly_word_count"], 0)
        self.assertEqual(item["result"]["accumulated_weekly_words"], [])

    def test_new_assignment_is_new_today(self):
        item = self.install_word()
        self.assertEqual(item["status"], "ACTIVE")
        self.assertEqual(item["daily_state"], "NEW_TODAY")
        self.assertEqual(item["weekly_word_count"], 1)
        word = item["result"]["accumulated_weekly_words"][0]
        self.assertEqual(word["word_id"], "word-lv-1")
        self.assertEqual(word["word_state"], "NEW_TODAY")
        self.assertEqual(word["language"], "LATVIAN")

    def test_repeated_same_day_invocation_preserves_word_state(self):
        first = self.install_word()
        second = self.evaluate(
            state_horizon="2026-09-14T09:00:00-05:00"
        )
        self.assertEqual(first["weekly_word_count"], 1)
        self.assertEqual(second["weekly_word_count"], 1)
        self.assertEqual(second["daily_state"], "NEW_TODAY")
        self.assertEqual(
            second["result"]["accumulated_weekly_words"][0]["word_id"],
            "word-lv-1",
        )

    def test_equivalent_empty_invocation_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_next_day_rolls_new_today_to_active_review(self):
        self.install_word()
        item = self.evaluate(
            local_date="2026-09-15",
            state_horizon="2026-09-15T08:00:00-05:00",
        )
        self.assertEqual(item["daily_state"], "ACTIVE_REVIEW")
        self.assertEqual(
            item["result"]["accumulated_weekly_words"][0]["word_state"],
            "ACTIVE_REVIEW",
        )

    def test_explicit_retention_credit_promotes_learned_retained(self):
        self.install_word()
        item = self.evaluate(
            run_context="REVIEW",
            retention_updates=self.retention(),
            state_horizon="2026-09-14T10:00:00-05:00",
        )
        self.assertEqual(item["daily_state"], "LEARNED/RETAINED")
        word = item["result"]["accumulated_weekly_words"][0]
        self.assertEqual(word["word_state"], "LEARNED/RETAINED")
        self.assertEqual(
            word["retention_credit_evaluation_id"],
            "language-retention-fixture",
        )

    def test_no_credit_does_not_demote_or_promote(self):
        self.install_word()
        item = self.evaluate(
            run_context="REVIEW",
            retention_updates=self.retention(status="NO_CREDIT"),
            state_horizon="2026-09-14T10:00:00-05:00",
        )
        self.assertEqual(item["daily_state"], "NEW_TODAY")
        self.assertEqual(
            item["result"]["accumulated_weekly_words"][0]["word_state"],
            "NEW_TODAY",
        )

    def test_learned_state_is_not_demoted_by_reassignment(self):
        self.install_word()
        self.evaluate(
            run_context="REVIEW",
            retention_updates=self.retention(),
            state_horizon="2026-09-14T10:00:00-05:00",
        )
        item = self.install_word(
            source_ref="fixture:word-repeated",
        )
        self.assertEqual(item["daily_state"], "LEARNED/RETAINED")

    def test_multiple_same_week_words_accumulate(self):
        self.install_word()
        second = self.evaluate(
            local_date="2026-09-15",
            state_horizon="2026-09-15T08:00:00-05:00",
            word_assignment=self.assignment(
                word_id="word-de-1",
                language="German",
                word="Haus",
                assignment_date="2026-09-15",
            ),
        )
        self.assertEqual(second["weekly_word_count"], 2)
        states = {
            word["word_id"]: word["word_state"]
            for word in second["result"]["accumulated_weekly_words"]
        }
        self.assertEqual(states["word-lv-1"], "ACTIVE_REVIEW")
        self.assertEqual(states["word-de-1"], "NEW_TODAY")

    def test_new_iso_week_does_not_carry_previous_week_state(self):
        self.install_word()
        next_week = self.evaluate(
            local_date="2026-09-21",
            state_horizon="2026-09-21T08:00:00-05:00",
        )
        self.assertEqual(next_week["week_key"], "2026-W39")
        self.assertEqual(next_week["daily_state"], "NOT_YET_ASSIGNED")
        self.assertEqual(next_week["weekly_word_count"], 0)
        prior = self.engine.current_week_state(
            self.relation_id,
            week_key="2026-W38",
        )
        self.assertEqual(prior["weekly_word_count"], 1)

    def test_english_assignment_is_misscoped_and_not_persisted(self):
        item = self.evaluate(
            word_assignment=self.assignment(
                language="English",
                word="house",
            )
        )
        self.assertEqual(item["status"], "MISSCOPED")
        self.assertEqual(item["weekly_word_count"], 0)
        self.assertTrue(item["result"]["assignment_misscoped"])

    def test_out_of_week_assignment_is_misscoped(self):
        item = self.evaluate(
            word_assignment=self.assignment(
                assignment_date="2026-09-07",
            )
        )
        self.assertEqual(item["status"], "MISSCOPED")
        self.assertTrue(item["result"]["assignment_outside_week"])
        self.assertEqual(item["weekly_word_count"], 0)

    def test_unmatched_retention_update_is_partial_without_fabrication(self):
        item = self.evaluate(
            run_context="REVIEW",
            retention_updates=self.retention(word_id="missing-word"),
        )
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["weekly_word_count"], 0)
        self.assertEqual(
            item["result"]["unmatched_retention_word_ids"],
            ["missing-word"],
        )
        self.assertFalse(item["result"]["missing_assignment_fabricated"])

    def test_duplicate_retention_word_ids_are_rejected(self):
        update = self.retention()
        update["items"].append(dict(update["items"][0]))
        with self.assertRaisesRegex(ValueError, "word_id"):
            self.evaluate(retention_updates=update)

    def test_source_provenance_is_preserved(self):
        item = self.install_word(
            source_ref="fixture:source-specific",
            source_tier="tier1",
        )
        word = item["result"]["accumulated_weekly_words"][0]
        self.assertEqual(word["source_ref"], "fixture:source-specific")
        self.assertEqual(word["source_tier"], "tier1")

    def test_no_invention_and_authority_firewalls_are_explicit(self):
        item = self.install_word()
        result = item["result"]
        self.assertFalse(result["unrelated_replacement_generated"])
        self.assertFalse(result["missing_assignment_fabricated"])
        self.assertFalse(result["retention_inferred_from_exposure"])
        self.assertFalse(result["retention_inferred_from_missing_observation"])
        self.assertFalse(result["word_selection_recomputed"])
        self.assertFalse(result["retention_credit_recomputed"])
        self.assertFalse(result["relationship_state_mutated"])
        self.assertFalse(result["counterpart_state_mutated"])
        self.assertFalse(result["raw_evidence_mutated"])
        self.assertFalse(result["calibration_mutated"])
        self.assertFalse(result["gates_mutated"])
        self.assertFalse(result["consent_mutated"])

    def test_latest_and_list_are_week_scoped(self):
        first = self.install_word()
        second = self.evaluate(
            local_date="2026-09-21",
            state_horizon="2026-09-21T08:00:00-05:00",
        )
        self.assertEqual(
            self.engine.latest_evaluation(
                self.relation_id,
                week_key="2026-W38",
            )["week_key"],
            first["week_key"],
        )
        self.assertEqual(
            self.engine.latest_evaluation(
                self.relation_id,
                week_key="2026-W39",
            )["evaluation_id"],
            second["evaluation_id"],
        )
        self.assertGreaterEqual(
            len(
                self.engine.list_evaluations(
                    self.relation_id,
                    week_key="2026-W38",
                )
            ),
            1,
        )

    def test_readback_verification_detects_tamper(self):
        item = self.install_word()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE vocabulary_weekly_state_evaluations
                SET weekly_word_count=99
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("weekly_word_count_mismatch", verification["errors"])

    def test_invalid_run_context_rejected(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="INTRADAY")

    def test_invalid_date_rejected(self):
        with self.assertRaisesRegex(ValueError, "local_date"):
            self.evaluate(local_date="09/14/2026")

    def test_invalid_source_tier_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                word_assignment=self.assignment(source_tier="tier9")
            )

    def runtime_with_current_date(self, local_date=None):
        runtime = RelationalRuntimeController(self.store)
        date_value = local_date or self.local_date
        with self.store.connect() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO relational_runtime_heads(
                    relation_id,local_date,prior_formal_eod_close_id,
                    formal_eod_close_id,latest_event_sequence,
                    latest_snapshot_id,latest_forecast_id,
                    latest_boot_receipt_id,latest_writeback_receipt_id,
                    latest_run_id,status,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    self.relation_id,
                    date_value,
                    None,
                    None,
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    "TEST",
                    "2026-09-14T08:00:00+00:00",
                ),
            )
        return runtime

    def test_runtime_feature_emits_explicit_empty_week_state(self):
        runtime = self.runtime_with_current_date()
        status, output = runtime._feature_status(
            "VOCABULARY_WEEKLY_STATE",
            self.store.state(self.relation_id, limit=100),
            {},
        )
        self.assertEqual(status, "NO_OP")
        self.assertEqual(output["daily_state"], "NOT_YET_ASSIGNED")
        self.assertEqual(output["weekly_word_count"], 0)

    def test_runtime_feature_preserves_existing_weekly_word(self):
        self.install_word()
        runtime = self.runtime_with_current_date()
        status, output = runtime._feature_status(
            "VOCABULARY_WEEKLY_STATE",
            self.store.state(self.relation_id, limit=100),
            {},
        )
        self.assertEqual(status, "PASS")
        self.assertEqual(output["daily_state"], "NEW_TODAY")
        self.assertEqual(output["weekly_word_count"], 1)
        self.assertEqual(
            output["accumulated_weekly_words"][0]["word_id"],
            "word-lv-1",
        )
        self.assertFalse(output["unrelated_replacement_generated"])

    def test_runtime_next_day_applies_deterministic_review_rollover(self):
        self.install_word()
        runtime = self.runtime_with_current_date("2026-09-15")
        status, output = runtime._feature_status(
            "VOCABULARY_WEEKLY_STATE",
            self.store.state(self.relation_id, limit=100),
            {},
        )
        self.assertEqual(status, "PASS")
        self.assertEqual(output["daily_state"], "ACTIVE_REVIEW")


if __name__ == "__main__":
    unittest.main()
