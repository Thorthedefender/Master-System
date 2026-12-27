"""PR37-466 actual streaming archive staging profile and bounded EOF handling."""
import gzip
import hashlib
import io
import tarfile
import unittest
from unittest.mock import patch

from services.backups import msc_archive_staging_profile as profile
from services.backups import msc_backup_review_cli as cli


def raw_archive():
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode="w") as bundle:
        entry=tarfile.TarInfo("fixture/master/master.db")
        entry.size=1
        bundle.addfile(entry,io.BytesIO(b"x"))
    return buffer.getvalue()


def review(raw,opener=cli._stream_archive):
    return cli._review_archive(raw,hashlib.sha256(raw).hexdigest(),"fixture","server",_open_bundle=opener)


class ArchiveStagingProfileTests(unittest.TestCase):
    def test_actual_before_after_staging_resources_and_complete_projection(self):
        report=profile.measure(4)
        self.assertEqual(report["status"],"measured")
        self.assertTrue(report["source_and_directory_preserved"])
        self.assertTrue(report["complete_review_projection_parity"])
        self.assertTrue(report["staging_allocation_reduced"])
        self.assertEqual(report["baseline"]["result_sha256"],report["candidate"]["result_sha256"])
        self.assertLess(report["candidate"]["traced_staging_peak_bytes"],report["baseline"]["traced_staging_peak_bytes"])
        self.assertEqual(report["candidate"]["observed_process_disk_write_bytes"],0)
        self.assertFalse(report["disk_extraction_supported"])

    def test_trailing_expanded_data_accounted_even_after_tar_end(self):
        raw=raw_archive()
        archive=gzip.compress(raw+b"\0"*4096)
        with patch.object(cli,"MAX_TAR_BYTES",len(raw)+256):
            for opener in (profile._prior_buffered,cli._stream_archive):
                with self.assertRaisesRegex(cli.ReviewError,"expanded_archive_too_large"):
                    review(archive,opener)

    def test_gzip_footer_is_validated_before_success(self):
        raw=bytearray(gzip.compress(raw_archive()))
        raw[-8]^=1  # deliberate corruption in a disposable gzip checksum only
        archive=bytes(raw)
        with self.assertRaises((gzip.BadGzipFile,EOFError)):
            review(archive)

    def test_small_valid_archive_exact_review_and_policy_parity(self):
        archive=gzip.compress(raw_archive())
        self.assertEqual(review(archive),review(archive,profile._prior_buffered))

    def test_unknown_write_metric_not_reported_as_zero_and_budget_rejected(self):
        with patch.object(profile,"_write_bytes",return_value=None):
            report=profile.measure(1)
        self.assertEqual(report["status"],"held")
        self.assertIsNone(report["baseline"]["observed_process_disk_write_bytes"])
        self.assertFalse(report["process_write_observations_available"])
        with patch.object(profile.tempfile,"TemporaryDirectory") as temp:
            with self.assertRaises(ValueError):
                profile.measure(33)
            temp.assert_not_called()
