"""Synthetic CAP-285 revision-receipt regression fixtures."""
import copy
import unittest

from services.relational.msc_derived_revision_receipts import (
    append_revision, verify_revision_chain,
)


class DerivedRevisionReceiptTests(unittest.TestCase):
    def append(self, history=(), **overrides):
        args = dict(source_sha256="a" * 64, artifact_sha256="b" * 64,
                    context_manifest_sha256="c" * 64,
                    recorded_at="2026-01-01T10:00:00Z")
        args.update(overrides)
        return append_revision(history, **args)

    def test_append_keeps_source_and_prior_receipt_immutable(self):
        first = self.append()
        before = copy.deepcopy(first)
        second = self.append(first, artifact_sha256="d" * 64,
                             context_manifest_sha256="e" * 64)
        self.assertEqual(first, before)
        self.assertEqual(second[0], first[0])
        self.assertIsNot(second[0], first[0])
        self.assertEqual(second[1]["version"], 2)
        self.assertEqual(second[1]["source_sha256"], first[0]["source_sha256"])
        self.assertEqual(second[1]["predecessor_sha256"], first[0]["receipt_sha256"])
        self.assertTrue(verify_revision_chain(second))

    def test_new_context_can_be_versioned_without_artifact_change(self):
        result = self.append(self.append(), context_manifest_sha256="e" * 64)
        self.assertEqual(len(result), 2)

    def test_reject_source_change_duplicate_and_backward_time(self):
        first = self.append()
        for args in ({"source_sha256": "f" * 64, "artifact_sha256": "d" * 64},
                     {},
                     {"recorded_at": "2026-01-01T09:00:00Z", "artifact_sha256": "d" * 64}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.append(first, **args)

    def test_reject_tampered_reordered_or_truncated_prefix(self):
        first = self.append()
        chain = self.append(first, artifact_sha256="d" * 64)
        tampered = copy.deepcopy(chain)
        tampered[0]["artifact_sha256"] = "f" * 64
        for invalid in (tampered, list(reversed(chain)), chain[1:]):
            with self.assertRaises(ValueError):
                verify_revision_chain(invalid)

    def test_require_valid_digests_and_aware_time(self):
        for args in ({"source_sha256": "invalid"},
                     {"context_manifest_sha256": "C" * 64},
                     {"recorded_at": "2026-01-01T10:00:00"}):
            with self.assertRaises(ValueError):
                self.append(**args)

    def test_deterministic_and_non_authoritative(self):
        first = self.append()
        equivalent = self.append(recorded_at="2026-01-01T05:00:00-05:00")
        self.assertEqual(first, equivalent)
        self.assertEqual(first[0]["authority"], "derived_only")
        for key in ("formal_reply_authority", "source_mutation_allowed",
                    "state_mutation_allowed"):
            self.assertFalse(first[0][key])


if __name__ == "__main__":
    unittest.main()
