"""GAP-007 synthetic structured decoder checks; not screenshot pixel fixtures."""
import unittest

from services.migrations.msc_learning_thor_source_inventory import (
    _is_image, load_source_inventory_lock,
)
from services.migrations.msc_screenshot_decoder_audit import (
    PLAN_SCHEMA, REVIEW_SCHEMA, audit_screenshot_decoder_coverage,
)


class ScreenshotDecoderAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = load_source_inventory_lock()
        cls.digest = cls.lock["identity_lock"]["digest"]
        cls.ids = sorted(r["file_id"] for r in cls.lock["records"] if _is_image(r))
        cls.nonimage = next(r["file_id"] for r in cls.lock["records"] if not _is_image(r))

    def plan(self, **kw):
        return dict(schema=PLAN_SCHEMA, inventory_identity_sha256=self.digest,
                    mode="REPRESENTATIVE_AND_HIGH_VALUE",
                    representative_ids=[self.ids[0]], high_value_ids=[self.ids[1]],
                    selection_ref="synthetic-test-selection") | kw

    def case(self, **kw):
        return dict(case_id="synthetic-case", packet={"checkmarks": 1},
                    expected={"delivery.capture_state": "sent_unseen_at_capture",
                              "delivery.seen_at_capture": False}) | kw

    def review(self, file_id=None, **kw):
        return dict(file_id=file_id or self.ids[0], image_sha256_claim="a"*64,
                    review_ref="synthetic-review", reviewer_ref="synthetic-reviewer",
                    pixel_review_claim="REVIEWED_CLAIM", cases=[self.case()]) | kw

    def reviews(self, records, **kw):
        return dict(schema=REVIEW_SCHEMA, inventory_identity_sha256=self.digest,
                    records=records) | kw

    def audit(self, plan=None, reviews=None):
        return audit_screenshot_decoder_coverage(inventory_lock=self.lock,
                                                  plan=plan, reviews=reviews)

    def test_no_plan_keeps_unknown(self):
        r = self.audit()
        self.assertEqual(r["locked_image_count"], 373)
        self.assertIsNone(r["selected_image_count"])
        self.assertIsNone(r["verified_pixel_review_count"])
        self.assertFalse(r["all_selected_structured_checks_passed"])

    def test_sample_selection_missing_reviews(self):
        r = self.audit(self.plan())
        self.assertEqual(r["selected_image_count"], 2)
        self.assertEqual(r["missing_selected_review_count"], 2)

    def test_overlap_counts_unique_images(self):
        r = self.audit(self.plan(high_value_ids=[self.ids[0]]))
        self.assertEqual(r["selected_image_count"], 1)
        self.assertFalse(r["sample_representativeness_verified"])

    def test_full_scope_uses_inventory_not_claimed_selection(self):
        r = self.audit(self.plan(mode="FULL_LOCKED_IMAGE_INVENTORY",
                                 representative_ids=[], high_value_ids=[]))
        self.assertEqual(r["selected_image_count"], 373)
        self.assertEqual(r["missing_selected_review_count"], 373)

    def test_structured_pass_not_pixel_verification(self):
        r = self.audit(self.plan(), self.reviews([self.review(), self.review(self.ids[1])]))
        self.assertTrue(r["all_selected_structured_checks_passed"])
        self.assertEqual(r["structured_pass_image_count"], 2)
        self.assertFalse(r["raw_image_hashes_verified"])
        self.assertFalse(r["full_locked_pixel_coverage_verified"])
        self.assertFalse(r["historical_pixel_coverage_verified"])
        self.assertFalse(r["ocr_performed"])
        self.assertFalse(r["reviews"][0]["pixel_review_verified"])

    def test_mismatch_detected(self):
        case = self.case(expected={"delivery.seen_at_capture": True})
        r = self.audit(self.plan(), self.reviews([self.review(cases=[case])]))
        self.assertEqual(r["structured_fail_image_count"], 1)
        self.assertEqual(r["reviews"][0]["cases"][0]["mismatched_fields"],
                         ["delivery.seen_at_capture"])

    def test_invalid_decoder_input_not_pass(self):
        r = self.audit(self.plan(), self.reviews([self.review(cases=[
            self.case(packet={"checkmarks": 3})])]))
        self.assertEqual(r["reviews"][0]["cases"][0]["status"], "DECODER_REJECTED_INPUT")

    def test_telegram_reply_and_seen_regression(self):
        case = self.case(packet={"channel": "telegram_group", "formal_reply_target": "target",
                                 "seen_at": "2026-09-13T11:35:00-05:00",
                                 "seen_by": "synthetic-viewer"},
                         expected={"reply_target.established": True,
                                   "read_receipts.exact_message_seen": True,
                                   "read_receipts.receipt_count": 1,
                                   "presence_proves_view": False,
                                   "ui_metadata_moves_relational_state": False})
        r = self.audit(self.plan(), self.reviews([self.review(cases=[case])]))
        self.assertEqual(r["structured_pass_image_count"], 1)
        self.assertFalse(r["all_selected_structured_checks_passed"])

    def test_missing_pixel_review_claim_not_promoted(self):
        r = self.audit(self.plan(), self.reviews([self.review(pixel_review_claim="UNKNOWN")]))
        self.assertEqual(r["reviews"][0]["pixel_review_claim"], "UNKNOWN")
        self.assertFalse(r["reviews"][0]["pixel_review_verified"])

    def test_plan_lock_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            self.audit(self.plan(inventory_identity_sha256="b"*64))

    def test_nonimage_duplicate_and_empty_strata_rejected(self):
        for plan in (self.plan(representative_ids=[self.nonimage]),
                     self.plan(high_value_ids=[self.ids[1]]*2),
                     self.plan(representative_ids=[])):
            with self.assertRaises(ValueError):
                self.audit(plan)

    def test_unselected_and_duplicate_reviews_rejected(self):
        for rows in ([self.review(self.ids[2])], [self.review(), self.review()]):
            with self.assertRaises(ValueError):
                self.audit(self.plan(), self.reviews(rows))

    def test_review_requires_plan_and_matching_lock(self):
        with self.assertRaises(ValueError):
            self.audit(reviews=self.reviews([]))
        with self.assertRaises(ValueError):
            self.audit(self.plan(), self.reviews([], inventory_identity_sha256="b"*64))

    def test_missing_and_invalid_review_evidence_rejected(self):
        for row in (self.review(image_sha256_claim="bad"), self.review(review_ref=""),
                    self.review(cases=[]), self.review(raw_pixels=b"private")):
            with self.assertRaises(ValueError):
                self.audit(self.plan(), self.reviews([row]))

    def test_invalid_expectations_and_duplicate_case_rejected(self):
        for cases in ([self.case(expected={})], [self.case(expected={"consent": True})],
                      [self.case(expected={"read_receipts.receipt_count": True})],
                      [self.case(), self.case()]):
            with self.assertRaises(ValueError):
                self.audit(self.plan(), self.reviews([self.review(cases=cases)]))

    def test_packet_and_expected_values_not_returned(self):
        result = self.audit(self.plan(), self.reviews([self.review()]))
        case = result["reviews"][0]["cases"][0]
        self.assertEqual(set(case), {"case_id", "status", "mismatched_fields"})
        self.assertFalse(result["native_ingest_performed"])
