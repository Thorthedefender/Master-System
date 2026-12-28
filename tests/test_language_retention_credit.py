import tempfile
import unittest
from pathlib import Path

from services.relational.msc_language_retention_credit import (
    LanguageRetentionCreditEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_runtime import (
    RelationalRuntimeController,
)


class LanguageRetentionCreditTests(unittest.TestCase):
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
        self.engine = LanguageRetentionCreditEngine(self.store)
        self.local_date = "2026-09-18"

    def tearDown(self):
        self.temp.cleanup()

    @property
    def relation_id(self):
        return self.relation["relation_id"]

    def word(
        self,
        *,
        word_id="word-lv-1",
        language="Latvian",
        word="māja",
        introduced_on="2026-09-17",
        **overrides,
    ):
        item = {
            "word_id": word_id,
            "language": language,
            "word": word,
            "gloss": "house",
            "introduced_on": introduced_on,
            "word_of_day_evaluation_id": "target-language-word-fixture",
            "source_ref": f"fixture:{word_id}",
            "source_tier": "tier2",
        }
        item.update(overrides)
        return item

    def performance(
        self,
        *,
        performance_id="perf-1",
        word_id="word-lv-1",
        language="Latvian",
        retention_demonstrated=True,
        **overrides,
    ):
        item = {
            "performance_id": performance_id,
            "word_id": word_id,
            "language": language,
            "retention_demonstrated": retention_demonstrated,
            "demonstration_basis": "source explicitly records correct unaided recall/use",
            "observed_at": "2026-09-18T08:00:00-05:00",
            "source_ref": f"fixture:{performance_id}",
            "source_tier": "tier2",
            "word_of_day_evaluation_id": "target-language-word-fixture",
        }
        item.update(overrides)
        return item

    def source(self, items, *, ref):
        return {
            "source_available": True,
            "items": items,
            "source_ref": ref,
            "source_tier": "tier2",
            "source_horizon": "2026-09-18T08:05:00-05:00",
        }

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation_id,
            "local_date": self.local_date,
            "run_context": "REVIEW",
            "state_horizon": "2026-09-18T08:05:00-05:00",
            "prior_words": self.source(
                [self.word()],
                ref="fixture:prior-words",
            ),
            "demonstrated_performance": self.source(
                [self.performance()],
                ref="fixture:performance",
            ),
            "note": "CAP-181 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_explicit_demonstrated_retention_awards_credit(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "CREDITED")
        self.assertEqual(
            item["result_state"],
            "LANGUAGE_RETENTION_CREDIT_CONFIRMED",
        )
        self.assertEqual(item["credited_word_count"], 1)
        self.assertEqual(item["assessed_word_count"], 1)
        self.assertTrue(item["result"]["word_results"][0]["credited"])

    def test_explicit_not_demonstrated_awards_no_credit(self):
        item = self.evaluate(
            demonstrated_performance=self.source(
                [
                    self.performance(
                        retention_demonstrated=False,
                    )
                ],
                ref="fixture:not-retained",
            )
        )
        self.assertEqual(item["status"], "NO_CREDIT")
        self.assertEqual(
            item["result_state"],
            "LANGUAGE_RETENTION_NOT_DEMONSTRATED",
        )
        self.assertEqual(item["credited_word_count"], 0)

    def test_unresolved_demonstration_awards_no_credit(self):
        item = self.evaluate(
            demonstrated_performance=self.source(
                [
                    self.performance(
                        retention_demonstrated=None,
                    )
                ],
                ref="fixture:unresolved",
            )
        )
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(
            item["result_state"],
            "LANGUAGE_RETENTION_UNRESOLVED",
        )
        self.assertEqual(item["credited_word_count"], 0)
        self.assertEqual(
            item["result"]["word_results"][0]["credit_state"],
            "UNRESOLVED",
        )

    def test_mixed_true_false_evidence_is_not_auto_credited(self):
        item = self.evaluate(
            demonstrated_performance=self.source(
                [
                    self.performance(performance_id="perf-true"),
                    self.performance(
                        performance_id="perf-false",
                        retention_demonstrated=False,
                    ),
                ],
                ref="fixture:mixed",
            )
        )
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["credited_word_count"], 0)
        self.assertEqual(
            item["result"]["word_results"][0]["credit_state"],
            "MIXED_OR_UNRESOLVED",
        )

    def test_exposure_without_performance_never_awards_credit(self):
        item = self.evaluate(
            demonstrated_performance={
                "source_available": False,
                "source_ref": "fixture:no-performance",
                "source_horizon": "2026-09-18T08:05:00-05:00",
            }
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_DEMONSTRATED_PERFORMANCE",
        )
        self.assertEqual(item["credited_word_count"], 0)
        self.assertFalse(item["result"]["exposure_alone_awards_credit"])
        self.assertFalse(item["result"]["display_alone_awards_credit"])
        self.assertFalse(
            item["result"]["plan_membership_alone_awards_credit"]
        )

    def test_unmatched_performance_never_awards_credit(self):
        item = self.evaluate(
            demonstrated_performance=self.source(
                [
                    self.performance(
                        word_id="different-word",
                    )
                ],
                ref="fixture:unmatched",
            )
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_MATCHED_DEMONSTRATED_PERFORMANCE",
        )
        self.assertEqual(item["credited_word_count"], 0)

    def test_missing_observation_is_not_credit(self):
        item = self.evaluate(
            demonstrated_performance=self.source(
                [],
                ref="fixture:empty-performance",
            )
        )
        self.assertEqual(item["credited_word_count"], 0)
        self.assertFalse(
            item["result"]["missing_observation_awards_credit"]
        )

    def test_two_words_can_produce_partial_credit(self):
        words = [
            self.word(),
            self.word(
                word_id="word-de-1",
                language="German",
                word="Haus",
            ),
        ]
        performance = [
            self.performance(),
            self.performance(
                performance_id="perf-de",
                word_id="word-de-1",
                language="German",
                retention_demonstrated=False,
            ),
        ]
        item = self.evaluate(
            prior_words=self.source(words, ref="fixture:two-words"),
            demonstrated_performance=self.source(
                performance,
                ref="fixture:two-performance",
            ),
        )
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(
            item["result_state"],
            "LANGUAGE_RETENTION_PARTIAL_CREDIT",
        )
        self.assertEqual(item["credited_word_count"], 1)
        self.assertEqual(item["assessed_word_count"], 2)

    def test_all_target_words_demonstrated_can_all_receive_credit(self):
        words = [
            self.word(),
            self.word(
                word_id="word-de-1",
                language="German",
                word="Haus",
            ),
        ]
        performance = [
            self.performance(),
            self.performance(
                performance_id="perf-de",
                word_id="word-de-1",
                language="German",
            ),
        ]
        item = self.evaluate(
            prior_words=self.source(words, ref="fixture:two-words"),
            demonstrated_performance=self.source(
                performance,
                ref="fixture:two-performance",
            ),
        )
        self.assertEqual(item["status"], "CREDITED")
        self.assertEqual(item["credited_word_count"], 2)

    def test_english_prior_word_is_misscoped(self):
        item = self.evaluate(
            prior_words=self.source(
                [
                    self.word(
                        language="English",
                        word="serendipity",
                    )
                ],
                ref="fixture:english-word",
            )
        )
        self.assertEqual(item["status"], "MISSCOPED")
        self.assertEqual(
            item["result_state"],
            "LANGUAGE_RETENTION_MISSCOPED_WORD_SET",
        )
        self.assertFalse(
            item["result"]["english_vocabulary_credit_awarded"]
        )

    def test_english_performance_is_misscoped(self):
        item = self.evaluate(
            demonstrated_performance=self.source(
                [
                    self.performance(
                        language="English",
                    )
                ],
                ref="fixture:english-performance",
            )
        )
        self.assertEqual(item["status"], "MISSCOPED")
        self.assertEqual(
            item["result_state"],
            "LANGUAGE_RETENTION_MISSCOPED_PERFORMANCE",
        )

    def test_no_prior_word_source_is_unknown(self):
        item = self.evaluate(
            prior_words={
                "source_available": False,
                "source_ref": "fixture:no-prior",
                "source_horizon": "2026-09-18T08:05:00-05:00",
            }
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_PRIOR_LANGUAGE_WORD_SOURCE",
        )

    def test_empty_prior_word_set_is_explicit_no_op(self):
        item = self.evaluate(
            prior_words=self.source([], ref="fixture:no-words")
        )
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(
            item["result_state"],
            "LANGUAGE_RETENTION_NO_PRIOR_WORDS",
        )

    def test_numeric_retention_score_is_never_invented(self):
        item = self.evaluate()
        self.assertIsNone(item["numeric_retention_score"])
        self.assertIsNone(item["result"]["numeric_retention_score"])
        self.assertFalse(
            item["result"]["numeric_retention_score_invented"]
        )

    def test_cap_180_word_of_day_is_not_recomputed(self):
        item = self.evaluate()
        self.assertEqual(
            item["result"]["word_results"][0]["word"],
            "māja",
        )
        self.assertEqual(
            item["metadata"]["word_of_day_owner"],
            "CAP-180 / transaction 190",
        )

    def test_cap_250_weekly_state_machine_is_not_applied(self):
        item = self.evaluate()
        self.assertFalse(item["result"]["weekly_state_machine_applied"])
        self.assertEqual(
            item["metadata"]["weekly_state_machine_owner"],
            "CAP-250 / transaction 198",
        )

    def test_authority_firewalls_hold(self):
        item = self.evaluate()
        self.assertFalse(item["relationship_state_mutated"])
        self.assertFalse(item["counterpart_state_mutated"])
        self.assertFalse(item["raw_evidence_mutated"])
        for key in (
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "automatic_behavior_executed",
        ):
            self.assertFalse(item["result"][key])

    def test_prior_word_provenance_is_preserved(self):
        item = self.evaluate()
        word = item["prior_words"]["items"][0]
        self.assertEqual(word["source_ref"], "fixture:word-lv-1")
        self.assertEqual(word["source_tier"], "tier2")
        self.assertEqual(
            word["word_of_day_evaluation_id"],
            "target-language-word-fixture",
        )

    def test_performance_provenance_is_preserved(self):
        item = self.evaluate()
        performance = item["demonstrated_performance"]["items"][0]
        self.assertEqual(performance["source_ref"], "fixture:perf-1")
        self.assertEqual(performance["source_tier"], "tier2")
        self.assertEqual(
            performance["demonstration_basis"],
            "source explicitly records correct unaided recall/use",
        )

    def test_language_aliases_normalize_to_target_scope(self):
        item = self.evaluate(
            prior_words=self.source(
                [
                    self.word(language="lv"),
                    self.word(
                        word_id="word-de-1",
                        language="de",
                        word="Haus",
                    ),
                ],
                ref="fixture:aliases",
            ),
            demonstrated_performance=self.source(
                [
                    self.performance(language="lav"),
                    self.performance(
                        performance_id="perf-de",
                        word_id="word-de-1",
                        language="deu",
                    ),
                ],
                ref="fixture:alias-performance",
            ),
        )
        self.assertEqual(item["status"], "CREDITED")
        languages = {
            row["language"]
            for row in item["result"]["word_results"]
        }
        self.assertEqual(languages, {"LATVIAN", "GERMAN"})

    def test_same_state_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_performance_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            demonstrated_performance=self.source(
                [
                    self.performance(
                        performance_id="perf-2",
                        retention_demonstrated=False,
                    )
                ],
                ref="fixture:performance-2",
            )
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_date_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            local_date="2026-09-19",
            state_horizon="2026-09-19T08:05:00-05:00",
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_latest_and_list_are_date_scoped(self):
        first = self.evaluate()
        second = self.evaluate(
            local_date="2026-09-19",
            state_horizon="2026-09-19T08:05:00-05:00",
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
                UPDATE language_retention_credit_evaluations
                SET credited_word_count=99
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "credited_word_count_mismatch",
            verification["errors"],
        )

    def test_duplicate_prior_word_ids_rejected(self):
        word = self.word()
        with self.assertRaisesRegex(ValueError, "word_id"):
            self.evaluate(
                prior_words=self.source(
                    [word, dict(word)],
                    ref="fixture:duplicate-words",
                )
            )

    def test_invalid_source_tier_rejected(self):
        bad = self.word(source_tier="tier9")
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                prior_words=self.source(
                    [bad],
                    ref="fixture:bad-tier",
                )
            )

    def test_duplicate_performance_ids_rejected(self):
        perf = self.performance()
        with self.assertRaisesRegex(ValueError, "performance_id"):
            self.evaluate(
                demonstrated_performance=self.source(
                    [perf, dict(perf)],
                    ref="fixture:duplicate-performance",
                )
            )

    def test_word_identity_language_conflict_preserves_contradiction(self):
        item = self.evaluate(
            demonstrated_performance=self.source(
                [
                    self.performance(
                        language="German",
                    )
                ],
                ref="fixture:identity-conflict",
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertEqual(
            item["result_state"],
            "LANGUAGE_RETENTION_IDENTITY_CONTRADICTION",
        )
        self.assertEqual(item["credited_word_count"], 0)

    def test_invalid_date_rejected(self):
        with self.assertRaisesRegex(ValueError, "local_date"):
            self.evaluate(local_date="09/18/2026")

    def test_invalid_run_context_rejected(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="MORNING")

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
                    "2026-09-18T08:05:00+00:00",
                ),
            )
        return runtime

    def test_runtime_feature_reads_current_day_receipt(self):
        item = self.evaluate()
        runtime = self.runtime_with_current_date()
        status, output = runtime._feature_status(
            "LANGUAGE_RETENTION_CREDIT",
            self.store.state(self.relation_id, limit=100),
            {},
        )
        self.assertEqual(status, "PASS")
        self.assertEqual(output["evaluation_id"], item["evaluation_id"])
        self.assertEqual(output["credited_word_count"], 1)
        self.assertFalse(output["numeric_retention_score_invented"])

    def test_runtime_feature_missing_receipt_stays_unknown(self):
        runtime = self.runtime_with_current_date()
        status, output = runtime._feature_status(
            "LANGUAGE_RETENTION_CREDIT",
            self.store.state(self.relation_id, limit=100),
            {},
        )
        self.assertEqual(status, "UNKNOWN")
        self.assertIn("receipt unavailable", output["reason"])
        self.assertFalse(output["credit_from_missing_observation"])


if __name__ == "__main__":
    unittest.main()
