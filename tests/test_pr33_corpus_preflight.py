import hashlib
import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_pr33_corpus_preflight import inspect_staged_corpus


class CorpusPreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "stage"
        self.root.mkdir()
        (self.root / "a.txt").write_bytes(b"abc")
        self.inventory = {"records": [{"path": "/Learning Thor/a.txt", "size_bytes": 3}]}
        self.hashes = {"a.txt": hashlib.sha256(b"abc").hexdigest()}

    def check(self, hashes=None):
        return inspect_staged_corpus(self.root, self.inventory, hashes)

    def test_exact_hash_match_is_not_acceptance(self):
        result = self.check(self.hashes)
        self.assertTrue(result["all_supplied_hashes_match_exact_inventory"])
        self.assertFalse(result["acceptance_granted"])
        self.assertFalse(result["independent_hash_manifest_authority_verified"])

    def test_metadata_alone_does_not_pass(self):
        result = self.check()
        self.assertEqual(result["counts"], {"INDEPENDENT_HASH_MISSING": 1})
        self.assertFalse(result["all_supplied_hashes_match_exact_inventory"])

    def test_same_length_replacement_fails(self):
        (self.root / "a.txt").write_bytes(b"xyz")
        self.assertEqual(self.check(self.hashes)["counts"], {"HASH_MISMATCH": 1})

    def test_size_and_missing_fail(self):
        (self.root / "a.txt").write_bytes(b"long")
        self.assertEqual(self.check(self.hashes)["counts"], {"SIZE_MISMATCH": 1})
        (self.root / "a.txt").unlink()
        self.assertEqual(self.check(self.hashes)["counts"], {"MISSING_OR_NONREGULAR": 1})

    def test_extra_file_blocks(self):
        (self.root / "new.txt").write_text("new")
        result = self.check(self.hashes)
        self.assertEqual(result["unexpected_file_count"], 1)
        self.assertFalse(result["all_supplied_hashes_match_exact_inventory"])

    def test_untracked_empty_directory_blocks_exact_staging(self):
        (self.root / "untracked-empty").mkdir()
        result = self.check(self.hashes)
        self.assertEqual(result["unexpected_file_count"], 0)
        self.assertEqual(result["unexpected_directory_count"], 1)
        self.assertFalse(result["all_supplied_hashes_match_exact_inventory"])

    def test_declared_parent_directories_are_allowed(self):
        (self.root / "a.txt").unlink()
        (self.root / "nested").mkdir()
        (self.root / "nested" / "a.txt").write_bytes(b"abc")
        self.inventory["records"][0]["path"] = "/Learning Thor/nested/a.txt"
        hashes = {"nested/a.txt": self.hashes["a.txt"]}
        result = self.check(hashes)
        self.assertEqual(result["unexpected_directory_count"], 0)
        self.assertTrue(result["all_supplied_hashes_match_exact_inventory"])

    def test_malformed_inventory_record_is_rejected(self):
        self.inventory["records"][0] = None
        with self.assertRaises(ValueError):
            self.check(self.hashes)

    def test_symlink_blocks(self):
        outside = Path(self.tmp.name) / "other.txt"
        outside.write_bytes(b"abc")
        (self.root / "a.txt").unlink()
        (self.root / "a.txt").symlink_to(outside)
        result = self.check(self.hashes)
        self.assertEqual(result["counts"], {"UNSAFE_SYMLINK": 1})
        self.assertFalse(result["all_supplied_hashes_match_exact_inventory"])

    def test_bad_manifest_rejected(self):
        with self.assertRaises(ValueError):
            self.check({"extra.txt": "a" * 64})
        self.inventory["records"][0]["path"] = "/Learning Thor/../a.txt"
        with self.assertRaises(ValueError):
            self.check(self.hashes)

    def test_duplicate_path_rejected(self):
        self.inventory["records"] *= 2
        with self.assertRaises(ValueError):
            self.check(self.hashes)


if __name__ == "__main__":
    unittest.main()
