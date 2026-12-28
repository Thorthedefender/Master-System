"""GAP-018 synthetic metadata; no real source text or live command dispatch."""
import hashlib
import unittest

from services.migrations.msc_historical_command_miss_assessment import (
    MANIFEST_SCHEMA, PHRASE_DIGEST_SCOPE, assess_historical_command_misses,
)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def historical(**overrides):
    return dict(project_id="p", source_ref="local-history", source_sha256="a"*64,
                phrase_sha256=digest("synthetic alias"), contract_ref="synthetic-contract",
                lifecycle="ACTIVE_SOURCE") | overrides


def observation(key="o", **overrides):
    return dict(observation_id=key, observed_at="2026-10-19T10:00:00-05:00",
                phrase_sha256=digest("synthetic alias"), outcome="UNRECOGNIZED",
                observation_ref="local-observation", observation_sha256="b"*64,
                historical_evidence=None) | overrides


def manifest(*rows, **overrides):
    return dict(schema=MANIFEST_SCHEMA, project_id="p", destination_build="build",
                phrase_digest_scope=PHRASE_DIGEST_SCOPE, observations=list(rows)) | overrides


def assess(*rows):
    return assess_historical_command_misses(manifest=manifest(*rows))


class HistoricalCommandMissTests(unittest.TestCase):
    def test_missing_manifest_unknown_not_empty(self):
        report = assess_historical_command_misses()
        self.assertIsNone(report["supplied_observation_count"])
        self.assertIsNone(report["historical_command_total"])

    def test_empty_manifest_does_not_close_gap(self):
        report = assess()
        self.assertEqual(report["supplied_observation_count"], 0)
        self.assertFalse(report["all_historical_commands_recovered"])
        self.assertIsNone(report["historical_command_coverage_percent"])

    def test_repeated_misses_without_source_do_not_authorize_alias(self):
        report = assess(observation("a"), observation("b"))
        self.assertEqual(report["manual_review_candidate_count"], 0)
        self.assertEqual({r["status"] for r in report["observations"]},
                         {"OPEN_NO_HISTORICAL_SOURCE_CLAIM"})

    def test_matching_active_claim_is_review_only(self):
        report = assess(observation(historical_evidence=historical()))
        row = report["observations"][0]
        self.assertEqual(report["manual_review_candidate_count"], 1)
        self.assertTrue(row["exact_phrase_digest_claims_match"])
        self.assertFalse(row["alias_authorized"])
        self.assertFalse(row["historical_equivalence_verified"])
        for flag in ("source_bytes_verified", "historical_contract_verified",
                     "native_recognition_verified", "alias_registration_performed",
                     "command_execution_performed", "source_state_mutated"):
            self.assertFalse(report[flag])
        self.assertTrue(report["owner_review_required"])

    def test_case_and_punctuation_not_silently_normalized(self):
        for variant in ("Synthetic alias", "synthetic alias!", " synthetic alias"):
            with self.subTest(variant=variant):
                row = assess(observation(historical_evidence=historical(
                    phrase_sha256=digest(variant))))["observations"][0]
                self.assertEqual(row["status"], "OPEN_HISTORICAL_PHRASE_DIGEST_MISMATCH")

    def test_retired_or_superseded_source_stays_inactive(self):
        for lifecycle in ("ABANDONED", "SUPERSEDED"):
            report = assess(observation(historical_evidence=historical(lifecycle=lifecycle)))
            self.assertEqual(report["observations"][0]["status"],
                             "RETAIN_HISTORICAL_INACTIVE_DO_NOT_RESTORE")
            self.assertEqual(report["manual_review_candidate_count"], 0)

    def test_unknown_lifecycle_and_missing_contract_remain_open(self):
        report = assess(observation("a", historical_evidence=historical(lifecycle="UNKNOWN")),
                        observation("b", historical_evidence=historical(contract_ref=None)))
        self.assertEqual([r["status"] for r in report["observations"]],
                         ["OPEN_HISTORICAL_LIFECYCLE_UNKNOWN",
                          "OPEN_MISSING_HISTORICAL_CONTRACT_REFERENCE"])

    def test_ambiguous_guard_and_recognized_not_alias_candidates(self):
        outcomes = ("AMBIGUOUS", "GUARD_REJECTED", "RECOGNIZED")
        report = assess(*(observation(str(i), outcome=outcome,
                                      historical_evidence=historical())
                          for i, outcome in enumerate(outcomes)))
        self.assertEqual([r["status"] for r in report["observations"]],
                         ["CONTEXT_REVIEW_REQUIRED_NOT_ALIAS_CANDIDATE",
                          "PRESERVE_NATIVE_GUARD_REJECTION", "NO_RECOGNITION_MISS_REPORTED"])
        self.assertEqual(report["manual_review_candidate_count"], 0)

    def test_cross_project_claim_rejected(self):
        with self.assertRaisesRegex(ValueError, "project scope"):
            assess(observation(historical_evidence=historical(project_id="other")))

    def test_duplicate_observation_id_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            assess(observation(), observation())

    def test_bad_hash_naive_time_and_outcome_rejected(self):
        for row in (observation(phrase_sha256="bad"),
                    observation(observed_at="2026-10-19T10:00:00"),
                    observation(outcome="AUTO_EXECUTE"),
                    observation(historical_evidence=historical(source_sha256="bad"))):
            with self.subTest(row=row), self.assertRaises(ValueError):
                assess(row)

    def test_raw_phrase_or_payload_not_accepted(self):
        for row in (observation(raw_phrase="private"),
                    observation(historical_evidence=historical(raw_text="private"))):
            with self.assertRaises(ValueError):
                assess(row)

    def test_wrong_digest_scope_rejected(self):
        with self.assertRaisesRegex(ValueError, "digest scope"):
            assess_historical_command_misses(manifest=manifest(
                observation(), phrase_digest_scope="NORMALIZED"))

    def test_reports_build_bound_manifest_identity_without_raw_text(self):
        one = manifest(observation())
        two = one | {"destination_build": "other-build"}
        a = assess_historical_command_misses(manifest=one)
        b = assess_historical_command_misses(manifest=two)
        self.assertNotEqual(a["manifest_sha256"], b["manifest_sha256"])
        self.assertEqual(a["destination_build"], "build")
        self.assertNotIn("synthetic alias", str(a))
        self.assertTrue(a["native_authorization_guards_unchanged"])


if __name__ == "__main__":
    unittest.main()
