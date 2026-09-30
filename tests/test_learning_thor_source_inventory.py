import copy
import unittest

from services.migrations.msc_learning_thor_source_inventory import (
    DEFAULT_LOCK_PATH,
    EXPECTED_FILE_COUNT,
    EXPECTED_IMAGE_COUNT,
    EXPECTED_NON_IMAGE_COUNT,
    EXPECTED_UNIQUE_NON_IMAGE_HASHES,
    inventory_identity_sha256,
    load_source_inventory_lock,
    validate_source_inventory_lock,
)


class LearningThorSourceInventoryLockTests(unittest.TestCase):
    def test_sweep02_lock_is_current_569_file_baseline(self):
        payload = load_source_inventory_lock()
        result = validate_source_inventory_lock(payload)

        self.assertTrue(result["ok"])
        self.assertEqual(result["file_count"], EXPECTED_FILE_COUNT)
        self.assertEqual(result["image_count"], EXPECTED_IMAGE_COUNT)
        self.assertEqual(
            result["non_image_count"],
            EXPECTED_NON_IMAGE_COUNT,
        )
        self.assertEqual(
            result["unique_non_image_sha256_count"],
            EXPECTED_UNIQUE_NON_IMAGE_HASHES,
        )
        self.assertEqual(
            result["identity_sha256"],
            payload["identity_lock"]["digest"],
        )
        self.assertFalse(result["content_hash_scope_complete"])
        self.assertFalse(
            result[
                "older_package_manifest_is_current_completeness_boundary"
            ]
        )
        self.assertEqual(
            payload["source_surface"]["library_path"],
            "/Learning Thor",
        )
        self.assertEqual(
            payload["source_surface"]["duplicate_path_count"],
            0,
        )
        self.assertEqual(
            len({row["path"] for row in payload["records"]}),
            EXPECTED_FILE_COUNT,
        )
        self.assertEqual(
            len({row["file_id"] for row in payload["records"]}),
            EXPECTED_FILE_COUNT,
        )

    def test_identity_digest_detects_metadata_drift(self):
        payload = load_source_inventory_lock()
        changed = copy.deepcopy(payload)
        changed["records"][0]["size_bytes"] += 1

        self.assertNotEqual(
            inventory_identity_sha256(changed["records"]),
            payload["identity_lock"]["digest"],
        )
        with self.assertRaisesRegex(ValueError, "identity digest mismatch"):
            validate_source_inventory_lock(changed)

    def test_duplicate_path_fails_closed(self):
        payload = load_source_inventory_lock()
        changed = copy.deepcopy(payload)
        changed["records"][1]["path"] = changed["records"][0]["path"]
        changed["identity_lock"]["digest"] = inventory_identity_sha256(
            changed["records"]
        )

        with self.assertRaisesRegex(ValueError, "duplicate source inventory path"):
            validate_source_inventory_lock(changed)

    def test_unverified_screenshot_hashes_cannot_be_promoted(self):
        payload = load_source_inventory_lock()
        changed = copy.deepcopy(payload)
        changed["byte_hash_evidence"][
            "screenshot_content_hashes_independently_recomputed_in_transaction_317"
        ] = True

        with self.assertRaisesRegex(
            ValueError,
            "must not claim uncomputed screenshot hashes",
        ):
            validate_source_inventory_lock(changed)

    def test_older_package_manifest_cannot_be_restored_as_completeness_boundary(self):
        payload = load_source_inventory_lock()
        changed = copy.deepcopy(payload)
        changed["completeness_boundary"][
            "older_package_manifest_is_current_completeness_boundary"
        ] = True

        with self.assertRaisesRegex(
            ValueError,
            "cannot be the current Sweep 02 completeness boundary",
        ):
            validate_source_inventory_lock(changed)

    def test_lock_path_is_repository_source_audit_artifact(self):
        self.assertTrue(DEFAULT_LOCK_PATH.is_file())
        self.assertEqual(
            DEFAULT_LOCK_PATH.name,
            "LT_FORENSIC_SWEEP_02_SOURCE_INVENTORY_LOCK.json",
        )


if __name__ == "__main__":
    unittest.main()
