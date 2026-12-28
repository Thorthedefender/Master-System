import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_target_language_word_of_day import (
    SCHEMA,
    TargetLanguageWordOfDayEngine,
)
from services.relational.msc_relational_runtime import (
    RelationalRuntimeController,
)


class TargetLanguageWordOfDayTests(unittest.TestCase):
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
        self.engine = TargetLanguageWordOfDayEngine(self.store)
        self.local_date = "2026-09-18"

    def tearDown(self):
        self.temp.cleanup()

    @property
    def relation_id(self):
        return self.relation["relation_id"]

    def candidate(
        self,
        *,
        candidate_id="lv-one",
        language="Latvian",
        word="māja",
        gloss="house",
        ordinal=1,
        **overrides,
    ):
        item = {
            "candidate_id": candidate_id,
            "language": language,
            "word": word,
            "gloss": gloss,
            "pronunciation": None,
            "example": None,
            "notes": None,
            "source_ref": f"fixture:{candidate_id}",
            "source_tier": "tier2",
            "ordinal": ordinal,
        }
        item.update(overrides)
        return item

    def plan(self, candidates=None, **overrides):
        item = {
            "source_available": True,
            "primary_language": "Latvian",
            "secondary_language": "German",
            "candidates": (
                candidates
                if candidates is not None
                else [
                    self.candidate(),
                    self.candidate(
                        candidate_id="de-one",
                        language="German",
                        word="Haus",
                        gloss="house",
                        ordinal=2,
                    ),
                ]
            ),
            "source_ref": "fixture:language-plan",
            "source_tier": "tier2",
            "source_horizon": "2026-09-18T07:00:00-05:00",
        }
        item.update(overrides)
        return item

    def review(self, *, day=None, active_word=None, **overrides):
        item = {
            "source_available": True,
            "local_date": day or self.local_date,
            "active_word": active_word,
            "source_ref": "fixture:review",
            "source_tier": "tier2",
            "source_horizon": "2026-09-18T06:55:00-05:00",
        }
        item.update(overrides)
        return item

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation_id,
            "local_date": self.local_date,
            "run_context": "MORNING",
            "state_horizon": "2026-09-18T07:05:00-05:00",
            "language_plan": self.plan(),
            "prior_review_state": {"source_available": False},
            "note": "CAP-180 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_latvian_is_selected_before_german(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "ACTIVE")
        self.assertEqual(
            item["result_state"],
            "TARGET_LANGUAGE_WORD_OF_DAY_SELECTED",
        )
        self.assertEqual(item["selected_language"], "LATVIAN")
        self.assertEqual(item["selected_word"], "māja")

    def test_german_is_secondary_fallback(self):
        item = self.evaluate(
            language_plan=self.plan(
                candidates=[
                    self.candidate(
                        candidate_id="de-only",
                        language="German",
                        word="lernen",
                        gloss="to learn",
                    )
                ]
            )
        )
        self.assertEqual(item["status"], "ACTIVE")
        self.assertEqual(item["selected_language"], "GERMAN")
        self.assertEqual(item["selected_word"], "lernen")

    def test_english_only_plan_is_explicitly_misscoped(self):
        item = self.evaluate(
            language_plan=self.plan(
                candidates=[
                    self.candidate(
                        candidate_id="en-only",
                        language="English",
                        word="serendipity",
                        gloss="unexpected fortunate discovery",
                    )
                ]
            )
        )
        self.assertEqual(item["status"], "MISSCOPED")
        self.assertEqual(
            item["result_state"],
            "WORD_OF_DAY_MISSCOPED_ENGLISH_ONLY",
        )
        self.assertIsNone(item["selected_word"])
        self.assertFalse(item["result"]["english_vocabulary_selected"])

    def test_english_candidate_never_beats_target_language(self):
        item = self.evaluate(
            language_plan=self.plan(
                candidates=[
                    self.candidate(
                        candidate_id="en-first",
                        language="English",
                        word="abrogate",
                        ordinal=1,
                    ),
                    self.candidate(
                        candidate_id="de-second",
                        language="German",
                        word="Freund",
                        gloss="friend",
                        ordinal=2,
                    ),
                ]
            )
        )
        self.assertEqual(item["selected_language"], "GERMAN")
        self.assertEqual(item["selected_word"], "Freund")

    def test_primary_secondary_plan_scope_is_enforced(self):
        item = self.evaluate(
            language_plan=self.plan(
                primary_language="German",
                secondary_language="Latvian",
            )
        )
        self.assertEqual(item["status"], "MISSCOPED")
        self.assertEqual(
            item["result_state"],
            "TARGET_LANGUAGE_PLAN_MISSCOPED",
        )

    def test_missing_language_plan_is_unknown_no_data(self):
        item = self.evaluate(
            language_plan={"source_available": False}
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_TARGET_LANGUAGE_PLAN",
        )

    def test_empty_target_candidate_set_is_unknown(self):
        item = self.evaluate(
            language_plan=self.plan(candidates=[])
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_TARGET_LANGUAGE_WORD_CANDIDATE",
        )

    def test_same_day_review_holds_existing_latvian_word(self):
        active = self.candidate(
            candidate_id="held-lv",
            language="Latvian",
            word="draugs",
            gloss="friend",
        )
        item = self.evaluate(
            prior_review_state=self.review(active_word=active)
        )
        self.assertEqual(item["status"], "ACTIVE")
        self.assertEqual(
            item["result_state"],
            "TARGET_LANGUAGE_WORD_OF_DAY_HELD",
        )
        self.assertEqual(item["selection_source"], "PRIOR_REVIEW_STATE")
        self.assertEqual(item["selected_word"], "draugs")

    def test_same_day_review_may_hold_german_word(self):
        active = self.candidate(
            candidate_id="held-de",
            language="German",
            word="Zeit",
            gloss="time",
        )
        item = self.evaluate(
            prior_review_state=self.review(active_word=active)
        )
        self.assertEqual(item["selected_language"], "GERMAN")
        self.assertEqual(item["selected_word"], "Zeit")

    def test_same_day_english_review_word_is_rejected(self):
        active = self.candidate(
            candidate_id="held-en",
            language="English",
            word="obdurate",
        )
        item = self.evaluate(
            prior_review_state=self.review(active_word=active)
        )
        self.assertEqual(item["status"], "MISSCOPED")
        self.assertEqual(
            item["result_state"],
            "PRIOR_REVIEW_WORD_MISSCOPED",
        )

    def test_prior_day_review_does_not_force_hold(self):
        active = self.candidate(
            candidate_id="prior-lv",
            language="Latvian",
            word="vakars",
            gloss="evening",
        )
        item = self.evaluate(
            prior_review_state=self.review(
                day="2026-09-17",
                active_word=active,
            )
        )
        self.assertEqual(
            item["result_state"],
            "TARGET_LANGUAGE_WORD_OF_DAY_SELECTED",
        )
        self.assertEqual(item["selection_source"], "LANGUAGE_PLAN")
        self.assertEqual(item["selected_word"], "māja")
        self.assertFalse(
            item["result"]["prior_day_review_forces_same_word"]
        )

    def test_source_supplied_word_fields_are_preserved_without_invention(self):
        item = self.evaluate(
            language_plan=self.plan(
                candidates=[
                    self.candidate(
                        pronunciation="maa-ya",
                        example="Šī ir māja.",
                        notes="source note",
                    )
                ]
            )
        )
        selected = item["result"]["selected_word_payload"]
        self.assertEqual(selected["word"], "māja")
        self.assertEqual(selected["gloss"], "house")
        self.assertEqual(selected["pronunciation"], "maa-ya")
        self.assertEqual(selected["example"], "Šī ir māja.")
        self.assertEqual(selected["notes"], "source note")
        self.assertFalse(item["result"]["source_word_invented"])
        self.assertFalse(item["result"]["source_gloss_invented"])
        self.assertFalse(item["result"]["source_pronunciation_invented"])

    def test_missing_optional_word_fields_remain_none(self):
        item = self.evaluate(
            language_plan=self.plan(
                candidates=[
                    self.candidate(
                        gloss=None,
                        pronunciation=None,
                        example=None,
                    )
                ]
            )
        )
        selected = item["result"]["selected_word_payload"]
        self.assertIsNone(selected["gloss"])
        self.assertIsNone(selected["pronunciation"])
        self.assertIsNone(selected["example"])

    def test_retention_credit_is_not_awarded_here(self):
        item = self.evaluate()
        self.assertFalse(item["retention_credit_awarded"])
        self.assertFalse(item["result"]["retention_credit_awarded"])

    def test_weekly_state_machine_is_not_applied_here(self):
        item = self.evaluate()
        self.assertFalse(item["weekly_state_machine_applied"])
        self.assertFalse(item["result"]["weekly_state_machine_applied"])

    def test_relationship_and_counterpart_state_are_untouched(self):
        item = self.evaluate()
        self.assertFalse(item["relationship_state_mutated"])
        self.assertFalse(item["counterpart_state_mutated"])
        self.assertFalse(item["result"]["calibration_mutated"])
        self.assertFalse(item["result"]["gates_mutated"])
        self.assertFalse(item["result"]["consent_mutated"])

    def test_candidate_source_provenance_is_preserved(self):
        item = self.evaluate()
        selected = item["result"]["selected_word_payload"]
        self.assertEqual(selected["source_ref"], "fixture:lv-one")
        self.assertEqual(selected["source_tier"], "tier2")

    def test_language_aliases_normalize_without_changing_priority(self):
        item = self.evaluate(
            language_plan=self.plan(
                primary_language="lv",
                secondary_language="de",
                candidates=[
                    self.candidate(
                        candidate_id="lv-alias",
                        language="lav",
                        word="rīts",
                        gloss="morning",
                    ),
                    self.candidate(
                        candidate_id="de-alias",
                        language="deu",
                        word="Morgen",
                        gloss="morning",
                        ordinal=2,
                    ),
                ],
            )
        )
        self.assertEqual(item["selected_language"], "LATVIAN")
        self.assertEqual(item["selected_word"], "rīts")

    def test_same_state_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_date_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            local_date="2026-09-19",
            state_horizon="2026-09-19T07:05:00-05:00",
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_plan_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            language_plan=self.plan(
                candidates=[
                    self.candidate(
                        candidate_id="lv-two",
                        word="ūdens",
                        gloss="water",
                    )
                ]
            )
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(second["selected_word"], "ūdens")

    def test_latest_and_list_are_local_date_scoped(self):
        first = self.evaluate()
        second = self.evaluate(
            local_date="2026-09-19",
            state_horizon="2026-09-19T07:05:00-05:00",
            language_plan=self.plan(
                candidates=[
                    self.candidate(
                        candidate_id="lv-next",
                        word="diena",
                        gloss="day",
                    )
                ]
            ),
        )
        self.assertEqual(
            self.engine.latest_evaluation(
                self.relation_id,
                local_date=self.local_date,
            )["evaluation_id"],
            first["evaluation_id"],
        )
        self.assertEqual(
            self.engine.latest_evaluation(
                self.relation_id,
                local_date="2026-09-19",
            )["evaluation_id"],
            second["evaluation_id"],
        )
        self.assertEqual(
            len(
                self.engine.list_evaluations(
                    self.relation_id,
                    local_date=self.local_date,
                )
            ),
            1,
        )

    def test_readback_verification_detects_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE target_language_word_of_day_evaluations
                SET selected_word='tampered'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("selected_word_mismatch", verification["errors"])

    def test_invalid_run_context_rejected(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="INTRADAY")

    def test_invalid_date_rejected(self):
        with self.assertRaisesRegex(ValueError, "local_date"):
            self.evaluate(local_date="09/18/2026")

    def test_duplicate_candidate_ids_rejected(self):
        candidate = self.candidate()
        with self.assertRaisesRegex(ValueError, "candidate_id"):
            self.evaluate(
                language_plan=self.plan(
                    candidates=[candidate, dict(candidate)]
                )
            )

    def test_invalid_source_tier_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                language_plan=self.plan(source_tier="tier9")
            )

    def runtime_with_current_date(self):
        runtime = RelationalRuntimeController(self.store)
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
                    self.local_date,
                    None,
                    None,
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    "TEST",
                    "2026-09-18T07:05:00+00:00",
                ),
            )
        return runtime

    def test_runtime_feature_reads_current_day_receipt(self):
        item = self.evaluate()
        runtime = self.runtime_with_current_date()
        status, output = runtime._feature_status(
            "TARGET_LANGUAGE_WORD_OF_DAY",
            self.store.state(self.relation_id, limit=100),
            {},
        )
        self.assertEqual(status, "PASS")
        self.assertEqual(output["evaluation_id"], item["evaluation_id"])
        self.assertEqual(output["selected_language"], "LATVIAN")
        self.assertEqual(output["selected_word"], "māja")
        self.assertFalse(output["english_vocabulary_selected"])
        self.assertFalse(output["retention_credit_awarded"])

    def test_runtime_feature_missing_receipt_stays_unknown(self):
        runtime = self.runtime_with_current_date()
        status, output = runtime._feature_status(
            "TARGET_LANGUAGE_WORD_OF_DAY",
            self.store.state(self.relation_id, limit=100),
            {},
        )
        self.assertEqual(status, "UNKNOWN")
        self.assertIn("receipt unavailable", output["reason"])
        self.assertFalse(output["english_vocabulary_selected"])


if __name__ == "__main__":
    unittest.main()
