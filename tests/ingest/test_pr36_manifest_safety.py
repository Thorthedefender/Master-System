import json
import unittest
from services.ingest.msc_ingest_classifier import (
    classify_artifact, parse_manifest_bytes, ManifestValidationError, MAX_MANIFEST_BYTES,
)


class ManifestSafetyTests(unittest.TestCase):
    def parse(self, **fields):
        return parse_manifest_bytes(json.dumps({"schema": "MSC-INGEST-MANIFEST-1.0", **fields}).encode())

    def test_invalid_fields_report_location(self):
        cases = [
            ({"defaults": []}, "defaults", "expected_object"),
            ({"artifacts": [{"path": "x.txt", "require_review": "false"}]}, "artifacts[0].require_review", "expected_boolean"),
            ({"artifacts": [{"path": "../x.txt"}]}, "artifacts[0].path", "unsafe_path"),
            ({"artifacts": [{"path": "x.txt"}, {"path": "./x.txt"}]}, "artifacts[1].path", "duplicate_path"),
            ({"defaults": {"trusted_package_manifest": True}}, "defaults", "unsupported_or_reserved_field"),
            ({"artifacts": [{"path": "a.txt", "canonical_interaction_decode": []}]}, "artifacts[0]", "unsupported_or_reserved_field"),
        ]
        for fields, location, code in cases:
            with self.subTest(code=code), self.assertRaises(ManifestValidationError) as ctx:
                self.parse(**fields)
            self.assertEqual((ctx.exception.field, ctx.exception.code), (location, code))

    def test_json_duplicate_and_limits(self):
        with self.assertRaisesRegex(ManifestValidationError, "duplicate_key"):
            parse_manifest_bytes(b'{"schema":"MSC-INGEST-MANIFEST-1.0","schema":"x"}')
        with self.assertRaisesRegex(ManifestValidationError, "size_limit"):
            parse_manifest_bytes(b" " * (MAX_MANIFEST_BYTES + 1))

    def test_manifest_cannot_bypass_independent_protection(self):
        for path in ("people/alice/calibration.json", "people/alice/photo.png"):
            c = classify_artifact(path, hints={"domain": "growth", "person_ref": "alice",
                "destination": "growth/alice", "trusted_package_manifest": True})
            self.assertEqual(c.disposition, "REVIEW_REQUIRED")
            self.assertTrue(c.receipt()["reason_code"].startswith("protected_"))

    def test_project_scope_claim_not_authority(self):
        c = classify_artifact("knowledge.txt", hints={"project_scoped": True,
                    "related_person_refs": [], "trusted_package_manifest": True})
        self.assertEqual(c.disposition, "REVIEW_REQUIRED")
        self.assertEqual(c.receipt()["reason_code"], "untrusted_manifest_route")

    def test_review_request_always_tightens(self):
        for path, hints in (
            ("people/alice/growth.json", {}),
            ("knowledge.txt", {"project_scoped": True, "related_person_refs": []}),
            ("mystery.bin", {}),
        ):
            c = classify_artifact(path, hints={**hints, "require_review": True})
            self.assertNotEqual(c.disposition, "AUTO_STAGE")
            self.assertIn("manifest requested review", c.reason)
        self.assertEqual(classify_artifact("mystery.bin", hints={"require_review": True}).disposition, "QUARANTINE")

    def test_generic_related_people_not_authoritative(self):
        result = self.parse(defaults={"related_person_refs": ["alice"]})
        self.assertEqual(result["defaults"]["related_person_refs"], [])
        self.assertTrue(result["defaults"]["require_review"])


if __name__ == "__main__":
    unittest.main()
