import hashlib
import io
import json
import unittest

from scripts import pr51_subsystem_acceptance_review as review


CANDIDATE = "a" * 64


def record(subsystem="calendar", category="synthetic", candidate=CANDIDATE):
    return {
        "subsystem": subsystem, "category": category, "candidate_sha256": candidate,
        "receipt_sha256": hashlib.sha256((subsystem + ":" + category).encode()).hexdigest(),
    }


def document(*rows):
    return {"candidate_sha256": CANDIDATE, "receipts": list(rows)}


class SubsystemAcceptanceReviewTest(unittest.TestCase):
    def test_empty_review_explicitly_holds_every_subsystem_and_category(self):
        result = review.build_matrix(document())
        self.assertEqual(len(result["items"]), len(review.SUBSYSTEMS))
        self.assertEqual(result["missing_count"], review.MAX_RECORDS)
        self.assertEqual(result["verified_count"], 0)
        for row in result["items"]:
            self.assertEqual(row["status"], "blocked_missing_evidence")
            self.assertEqual({x["category"] for x in row["evidence"]}, set(review.CATEGORIES))
            self.assertTrue(all(x["status"] == "missing" for x in row["evidence"]))

    def test_synthetic_receipt_is_not_native_permission_or_live_evidence(self):
        source = document(record())
        result = review.build_matrix(source)
        row = next(x for x in result["items"] if x["subsystem"] == "calendar")
        by_category = {x["category"]: x for x in row["evidence"]}
        self.assertEqual(by_category["synthetic"]["status"], "declared_unverified")
        self.assertEqual(by_category["synthetic"]["receipt_sha256"], source["receipts"][0]["receipt_sha256"])
        for category in ("native_call", "permission", "fault", "migration", "live_host", "owner_review"):
            self.assertEqual(by_category[category]["status"], "missing")
        self.assertFalse(result["release_authorized"])

    def test_complete_declarations_remain_unverified_and_cannot_authorize(self):
        source = document(*(record(s, c) for s in review.SUBSYSTEMS for c in review.CATEGORIES))
        result = review.build_matrix(source)
        self.assertEqual(result["declared_count"], review.MAX_RECORDS)
        self.assertEqual(result["missing_count"], 0)
        self.assertTrue(all(x["status"] == "review_pending" for x in result["items"]))
        self.assertEqual(result["verified_count"], 0)
        self.assertEqual(result["status"], "blocked_pending_independent_review")
        self.assertFalse(result["release_authorized"])
        self.assertFalse(result["owner_acceptance_verified"])
        self.assertFalse(result["host_acceptance_verified"])

    def test_duplicate_slot_or_cross_category_digest_reuse_denied(self):
        first = record()
        same = {**record(category="native_call"), "receipt_sha256": first["receipt_sha256"]}
        for rows in ((first, first), (first, same)):
            with self.subTest(rows=rows):
                with self.assertRaisesRegex(review.ReviewError, "duplicate_receipt_declaration"):
                    review.build_matrix(document(*rows))

    def test_foreign_candidate_and_unknown_fields_held(self):
        for row in (record(candidate="b" * 64), record(subsystem="unknown"),
                    record(category="release"), {**record(), "verified": True},
                    {**record(), "receipt_sha256": True}, {**record(), "subsystem": []}):
            with self.subTest(row=row):
                with self.assertRaisesRegex(review.ReviewError, "invalid_receipt_declaration"):
                    review.build_matrix(document(row))

    def test_detached_result_and_deterministic_order(self):
        a, b = record(), record("storage", "migration")
        doc = document(a, b)
        result = review.build_matrix(doc)
        self.assertEqual(result, review.build_matrix(document(b, a)))
        doc["receipts"][0]["receipt_sha256"] = "f" * 64
        self.assertNotEqual(result, review.build_matrix(doc))

    def test_cli_invalid_json_duplicate_key_and_size_are_static(self):
        for raw in (b'{"candidate_sha256":"PRIVATE_MARKER","candidate_sha256":"other"}',
                    b'{"PRIVATE_MARKER":', b" " * (review.MAX_INPUT_BYTES + 1)):
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(review.main(io.BytesIO(raw), out, err), 2)
            self.assertEqual(out.getvalue(), "")
            self.assertNotIn("PRIVATE_MARKER", err.getvalue())
            self.assertIn(err.getvalue().strip(), {"invalid_review_json", "review_input_too_large"})

    def test_cli_valid_manual_review_report(self):
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(review.main(io.BytesIO(json.dumps(document(record())).encode()), out, err), 0)
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(json.loads(out.getvalue()), review.build_matrix(document(record())))

    def test_invalid_top_level_and_overlong_inventory_denied(self):
        for doc in (None, {}, {"candidate_sha256": CANDIDATE, "receipts": "private"},
                    document(*([record()] * (review.MAX_RECORDS + 1)))):
            with self.subTest(doc=type(doc)):
                with self.assertRaisesRegex(review.ReviewError, "invalid_review_document"):
                    review.build_matrix(doc)
