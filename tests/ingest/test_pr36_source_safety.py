import stat
import unittest
import zipfile
from services.ingest.msc_ingest_classifier import classify_artifact, apply_format_guard
from services.ingest.msc_ingest_source_safety import inspect_zip_members


class SourceSafetyTests(unittest.TestCase):
    def test_unknown_format_cannot_auto_stage(self):
        path = "people/alice/knowledge.custom_unknown"
        c, evidence = apply_format_guard(classify_artifact(path), path, b"opaque bytes")
        self.assertEqual(c.disposition, "REVIEW_REQUIRED")
        self.assertEqual(c.proposed_route, "review/format")
        self.assertEqual(c.receipt()["reason_code"], "unknown_format")
        self.assertEqual(evidence["condition"], "unknown_format")

    def test_mismatch_and_valid_signature(self):
        path = "people/alice/knowledge.txt"
        c, evidence = apply_format_guard(classify_artifact(path), path, b"%PDF-1.7")
        self.assertEqual(c.disposition, "REVIEW_REQUIRED")
        self.assertEqual(c.receipt()["reason_code"], "mime_signature_mismatch")
        self.assertEqual(evidence["signature_family"], "pdf")
        path = "people/alice/photo.png"
        c, evidence = apply_format_guard(classify_artifact(path), path, b"\x89PNG\r\n\x1a\n")
        self.assertEqual(c.disposition, "REVIEW_REQUIRED")
        self.assertEqual(evidence["condition"], "signature_consistent")
        self.assertFalse(evidence["full_content_validated"])

    def test_protected_reason_and_unknown_quarantine_retained(self):
        path = "calibration.bin"
        c, evidence = apply_format_guard(classify_artifact(path), path, b"opaque")
        self.assertEqual(c.receipt()["reason_code"], "protected_calibration")
        self.assertEqual(c.proposed_route, "calibration/candidates")
        c, evidence = apply_format_guard(classify_artifact("mystery.bin"), "mystery.bin", b"opaque")
        self.assertEqual(c.disposition, "QUARANTINE")
        self.assertEqual(evidence["condition"], "unknown_format")

    def test_zip_checks_all_entries(self):
        def entry(name, size=0, mode=0):
            info = zipfile.ZipInfo(name)
            info.file_size = size
            info.external_attr = mode << 16
            return info
        def inspect(infos):
            return inspect_zip_members(infos, max_members=6, max_file_bytes=8, max_unpacked_bytes=10)
        self.assertFalse(inspect([entry("folder/", mode=stat.S_IFDIR),
                                  entry("folder/file.txt", 3)])["blockers"])
        bad = inspect([entry("ok.txt", 6), entry("../escape/", mode=stat.S_IFDIR),
                       entry("C:\\escape.txt"), entry("link", 2, stat.S_IFLNK),
                       entry("ok.txt/child", 9), entry("ok.txt")])
        self.assertEqual(bad["unsafe_path_members"], 2)
        self.assertEqual(bad["symlink_members"], 1)
        self.assertEqual(bad["oversized_members"], 1)
        self.assertGreaterEqual(bad["path_collisions"], 2)
        self.assertTrue(any("unpacked size" in x for x in bad["blockers"]))
        self.assertTrue(inspect([entry(str(i)) for i in range(7)])["blockers"])


if __name__ == "__main__":
    unittest.main()
