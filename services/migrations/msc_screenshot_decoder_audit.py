"""GAP-007: scoped screenshot review tracking and native decoder regression.

The inventory lock is metadata, and the native decoder consumes structured
observations, not pixels. This helper never retrieves or decodes images.
"""
from __future__ import annotations

import re
from typing import Any

from services.migrations.msc_learning_thor_source_inventory import (
    _is_image, validate_source_inventory_lock,
)
from services.relational.msc_interaction_decoder import decode_packet

SCHEMA = "MSC-SCREENSHOT-DECODER-AUDIT-1.0"
PLAN_SCHEMA = "MSC-SCREENSHOT-REVIEW-PLAN-1.0"
REVIEW_SCHEMA = "MSC-SCREENSHOT-REVIEW-CLAIMS-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
# Stable technical fields only; no inferred intent, semantic meaning or state.
_FIELDS = {
    "delivery.state": str,
    "delivery.capture_state": str,
    "delivery.seen_at_capture": bool,
    "delivery.no_response_inference_allowed_at_capture": bool,
    "read_receipts.exact_message_seen": bool,
    "read_receipts.receipt_count": int,
    "reply_target.established": bool,
    "reply_target.target_resolution": str,
    "ui_metadata_moves_relational_state": bool,
    "presence_proves_view": bool,
    "missing_response_proves_disengagement": bool,
}


def _text(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or len(value) > 500 or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("GAP-007 invalid " + field)
    return value


def _ids(value: Any, images: set[str]) -> set[str]:
    if not isinstance(value, list):
        raise ValueError("GAP-007 selection must be a list")
    ids = [_text(item, "file ID") for item in value]
    if len(set(ids)) != len(ids) or not set(ids) <= images:
        raise ValueError("GAP-007 duplicate or unknown image identity")
    return set(ids)


def _plan(value: Any, digest: str, images: set[str]) -> tuple[str, set[str]]:
    if not isinstance(value, dict) or set(value) != {
        "schema", "inventory_identity_sha256", "mode",
        "representative_ids", "high_value_ids", "selection_ref"
    } or value["schema"] != PLAN_SCHEMA or value["inventory_identity_sha256"] != digest:
        raise ValueError("GAP-007 invalid or mismatched plan")
    _text(value["selection_ref"], "selection reference")
    representative = _ids(value["representative_ids"], images)
    high_value = _ids(value["high_value_ids"], images)
    mode = value["mode"]
    if mode == "REPRESENTATIVE_AND_HIGH_VALUE":
        if not representative or not high_value:
            raise ValueError("GAP-007 both sample strata are required")
        return mode, representative | high_value
    if mode == "FULL_LOCKED_IMAGE_INVENTORY":
        return mode, set(images)
    raise ValueError("GAP-007 invalid plan mode")


def _regression(case: Any) -> dict[str, Any]:
    if not isinstance(case, dict) or set(case) != {"case_id", "packet", "expected"}:
        raise ValueError("GAP-007 invalid regression case")
    case_id = _text(case["case_id"], "case ID")
    packet, expected = case["packet"], case["expected"]
    if not isinstance(packet, dict) or not isinstance(expected, dict) or not expected:
        raise ValueError("GAP-007 requires packet and nonempty expected fields")
    for field, value in expected.items():
        if field not in _FIELDS or type(value) is not _FIELDS[field]:
            raise ValueError("GAP-007 unsupported expectation")
    try:
        result = decode_packet(packet)
    except (ValueError, TypeError, OverflowError, KeyError, AttributeError):
        return {"case_id": case_id, "status": "DECODER_REJECTED_INPUT", "mismatched_fields": []}
    missing = object()
    differences = []
    for field, wanted in sorted(expected.items()):
        actual = result
        for part in field.split("."):
            actual = actual.get(part, missing) if isinstance(actual, dict) else missing
        if type(actual) is not type(wanted) or actual != wanted:
            differences.append(field)
    return {"case_id": case_id,
            "status": "STRUCTURED_CHECK_FAILED" if differences else "STRUCTURED_CHECK_PASSED",
            "mismatched_fields": differences}


def _review(value: Any, selected: set[str]) -> tuple[str, dict[str, Any]]:
    if not isinstance(value, dict) or set(value) != {
        "file_id", "image_sha256_claim", "review_ref", "reviewer_ref",
        "pixel_review_claim", "cases"
    }:
        raise ValueError("GAP-007 invalid review envelope")
    file_id = _text(value["file_id"], "file ID")
    if file_id not in selected:
        raise ValueError("GAP-007 review outside selection")
    digest = value["image_sha256_claim"]
    if not isinstance(digest, str) or not _SHA.fullmatch(digest):
        raise ValueError("GAP-007 invalid image digest claim")
    review_ref = _text(value["review_ref"], "review reference")
    reviewer_ref = _text(value["reviewer_ref"], "reviewer reference")
    claim = value["pixel_review_claim"]
    if claim not in ("REVIEWED_CLAIM", "NOT_REVIEWED", "UNKNOWN"):
        raise ValueError("GAP-007 invalid pixel review claim")
    if not isinstance(value["cases"], list) or not value["cases"]:
        raise ValueError("GAP-007 review requires regression cases")
    results = [_regression(case) for case in value["cases"]]
    if len({r["case_id"] for r in results}) != len(results):
        raise ValueError("GAP-007 duplicate case ID")
    passed = all(r["status"] == "STRUCTURED_CHECK_PASSED" for r in results)
    return file_id, {"file_id": file_id, "image_sha256_claim": digest,
                     "review_ref": review_ref, "reviewer_ref": reviewer_ref,
                     "pixel_review_claim": claim, "cases": results,
                     "status": "STRUCTURED_CHECKS_PASSED" if passed else "STRUCTURED_CHECKS_FAILED",
                     "raw_image_hash_verified": False, "pixel_review_verified": False}


def audit_screenshot_decoder_coverage(*, inventory_lock: dict,
                                      plan: dict | None = None,
                                      reviews: dict | None = None) -> dict[str, Any]:
    """Run bounded structured regression; never certify a source pixel audit."""
    validated = validate_source_inventory_lock(inventory_lock)
    digest = validated["identity_sha256"]
    images = {r["file_id"].strip() for r in inventory_lock["records"] if _is_image(r)}
    mode, selected = _plan(plan, digest, images) if plan is not None else (None, set())
    supplied = {}
    if reviews is not None:
        if (plan is None or not isinstance(reviews, dict)
                or set(reviews) != {"schema", "inventory_identity_sha256", "records"}
                or reviews["schema"] != REVIEW_SCHEMA
                or reviews["inventory_identity_sha256"] != digest
                or not isinstance(reviews["records"], list)):
            raise ValueError("GAP-007 invalid or mismatched reviews")
        for review in reviews["records"]:
            key, row = _review(review, selected)
            if key in supplied:
                raise ValueError("GAP-007 duplicate image review")
            supplied[key] = row
    rows = [supplied.get(key, {"file_id": key, "status": "MISSING_REVIEW",
                              "raw_image_hash_verified": False, "pixel_review_verified": False})
            for key in sorted(selected)]
    return {
        "schema": SCHEMA,
        "gap_status": "OPEN_SCREENSHOT_PIXEL_COVERAGE_LIMITATION",
        "inventory_identity_sha256": digest,
        "locked_image_count": len(images),
        "plan_mode": mode,
        "selected_image_count": len(selected) if plan is not None else None,
        "supplied_review_count": len(supplied),
        "missing_selected_review_count": len(selected - supplied.keys()) if plan is not None else None,
        "structured_pass_image_count": sum(r["status"] == "STRUCTURED_CHECKS_PASSED" for r in rows),
        "structured_fail_image_count": sum(r["status"] == "STRUCTURED_CHECKS_FAILED" for r in rows),
        "all_selected_structured_checks_passed": bool(selected) and all(
            r["status"] == "STRUCTURED_CHECKS_PASSED" for r in rows),
        "reviews": rows,
        "sample_representativeness_verified": False,
        "raw_image_hashes_verified": False,
        "verified_pixel_review_count": None,
        "full_locked_pixel_coverage_verified": False,
        "historical_pixel_coverage_verified": False,
        "historical_pixel_coverage_percentage": None,
        "ocr_performed": False,
        "native_ingest_performed": False,
    }
