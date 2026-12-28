"""PR37-385 independent bounded backup manifest review; synthetic bytes only."""
import hashlib
import json
import unittest
from unittest.mock import patch

from services.backups import msc_backup_manifest_review as review


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


class BackupByteReviewTests(unittest.TestCase):
    def setUp(self):
        self.stores = {"registration": b"synthetic-private-payload", "staff": b"synthetic-staff"}
        self.required = tuple(self.stores)
        self.value = {"schema": review.SCHEMA,
                      "stores": {name: {"sha256": sha(data), "byte_length": len(data)}
                                 for name, data in self.stores.items()}}
        self.manifest = encode(self.value)

    def verify(self, manifest=None, **kwargs):
        if manifest is None:
            manifest = self.manifest
        args = {"expected_manifest_sha256": sha(manifest), "required_stores": self.required,
                "stores": self.stores}
        args.update(kwargs)
        return review.review_backup_bytes(manifest, **args)

    def held(self, result, reason):
        self.assertEqual(result["reason"], reason)
        self.assertFalse(result["bytes_verified"])
        self.assertFalse(result["restore_authorized"])
        self.assertFalse(result["restore_performed"])
        self.assertFalse(result["live_host_verified"])
        self.assertNotIn("synthetic-private", str(result))

    def test_exact_complete_bytes(self):
        result = self.verify()
        self.assertEqual(result["status"], "verified_supplied_bytes")
        self.assertEqual(result["checked_store_count"], 2)
        self.assertTrue(result["bytes_verified"])
        for key in ("restore_authorized", "restore_performed", "live_host_verified", "authenticity_verified"):
            self.assertFalse(result[key])

    def test_changed_byte_same_length(self):
        self.held(self.verify(stores={**self.stores, "staff": b"X" + self.stores["staff"][1:]}),
                  "store_integrity_mismatch")

    def test_manifest_omission_even_when_rehashed(self):
        del self.value["stores"]["staff"]
        self.held(self.verify(encode(self.value)), "manifest_inventory_mismatch")

    def test_supplied_missing_and_extra(self):
        for stores in ({"staff": self.stores["staff"]}, {**self.stores, "other": b"x"}):
            with self.subTest(stores=tuple(stores)):
                self.held(self.verify(stores=stores), "supplied_inventory_mismatch")

    def test_independent_pin_mismatch(self):
        self.held(self.verify(expected_manifest_sha256="0" * 64), "manifest_pin_mismatch")

    def test_noncanonical_duplicate_and_nonfinite(self):
        self.held(self.verify(self.manifest + b" "), "noncanonical_manifest")
        self.held(self.verify(b'{"schema":"x","schema":"y","stores":{}}'), "invalid_manifest_encoding")
        self.value["stores"]["staff"]["byte_length"] = float("nan")
        self.held(self.verify(encode(self.value)), "invalid_manifest_encoding")

    def test_bad_metadata(self):
        self.value["stores"]["staff"]["byte_length"] = True
        self.held(self.verify(encode(self.value)), "invalid_store_metadata")
        self.value["stores"]["staff"]["byte_length"] = -1
        self.held(self.verify(encode(self.value)), "invalid_store_metadata")

    def test_bad_required_inventory(self):
        for inventory in ((), ("staff", "staff"), ("../staff",), ["staff"], (123,)):
            self.held(self.verify(required_stores=inventory), "invalid_required_inventory")

    def test_invalid_supplied_type(self):
        self.held(self.verify(stores={**self.stores, "staff": bytearray(self.stores["staff"])}),
                  "invalid_store_bytes")

    def test_total_review_budget(self):
        with patch.object(review, "MAX_TOTAL_BYTES", max(map(len, self.stores.values()))):
            self.held(self.verify(), "review_byte_budget_exceeded")


if __name__ == "__main__":
    unittest.main()
