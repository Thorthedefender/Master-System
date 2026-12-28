"""PR37-431: defensive no-follow file-handle input admission on local fixtures."""
from pathlib import Path
import hashlib
import io
import os
import tarfile
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from services.backups import msc_backup_review_cli as cli


class BackupRootHandleTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.file=self.root/"fixture.dat"
        self.file.write_bytes(b"synthetic data")

    def test_regular_selected_absolute_and_relative_inputs_preserved(self):
        self.assertEqual(cli._bounded_file(self.file,100),b"synthetic data")
        relative=self.file.relative_to(Path.cwd())
        self.assertEqual(cli._bounded_file(relative,100),b"synthetic data")
        self.assertEqual(self.file.read_bytes(),b"synthetic data")
        with self.assertRaisesRegex(cli.ReviewError,"ambiguous_input_path"):
            cli._bounded_file(self.root/".."/self.root.name/"fixture.dat",100)

    def test_final_parent_symlink_and_hardlink_held(self):
        link=self.root/"alias"
        link.symlink_to(self.file)
        with self.assertRaisesRegex(cli.ReviewError,"input_handle_unavailable"):
            cli._bounded_file(link,100)
        actual=self.root/"actual"
        actual.mkdir()
        child=actual/"child"
        child.write_bytes(b"separate synthetic fixture")
        aliased=self.root/"aliased"
        aliased.symlink_to(actual,target_is_directory=True)
        with self.assertRaisesRegex(cli.ReviewError,"input_handle_unavailable"):
            cli._bounded_file(aliased/"child",100)
        hard=self.root/"hard"
        os.link(self.file,hard)
        with self.assertRaisesRegex(cli.ReviewError,"input_not_regular_file"):
            cli._bounded_file(hard,100)
        self.assertEqual(child.read_bytes(),b"separate synthetic fixture")
        self.assertEqual(self.file.read_bytes(),b"synthetic data")

    def test_nonregular_and_unavailable_handle_policy_held(self):
        pipe=self.root/"fixture-pipe"
        os.mkfifo(pipe)
        with self.assertRaisesRegex(cli.ReviewError,"input_not_regular_file"):
            cli._bounded_file(pipe,100)
        with patch.object(os,"supports_dir_fd",set()):
            with self.assertRaisesRegex(cli.ReviewError,"secure_input_open_unavailable"):
                cli._bounded_file(self.file,100)

    def test_opened_file_change_held_without_raw_path(self):
        real=os.fstat
        count=0
        def drift(fd):
            nonlocal count
            st=real(fd)
            count+=1
            vals={key:getattr(st,key) for key in ("st_mode","st_nlink","st_size","st_dev","st_ino","st_mtime_ns","st_ctime_ns")}
            if count==2:
                vals["st_mtime_ns"]+=1
            return SimpleNamespace(**vals)
        with patch.object(os,"fstat",drift):
            with self.assertRaisesRegex(cli.ReviewError,"input_changed_during_read"):
                cli._bounded_file(self.file,100)
        self.assertEqual(self.file.read_bytes(),b"synthetic data")

    def test_ambiguous_archive_member_names_held_without_disk_extraction(self):
        for name in ("fixture/other/relative\\name","fixture/other/control\nname"):
            buffer=io.BytesIO()
            with tarfile.open(fileobj=buffer,mode="w:gz") as bundle:
                entry=tarfile.TarInfo(name)
                entry.size=1
                bundle.addfile(entry,io.BytesIO(b"x"))
                entry=tarfile.TarInfo("fixture/master/master.db")
                entry.size=1
                bundle.addfile(entry,io.BytesIO(b"x"))
            raw=buffer.getvalue()
            with patch.object(tarfile.TarFile,"extractfile") as read:
                with self.assertRaisesRegex(cli.ReviewError,"ambiguous_archive_member"):
                    cli._review_archive(raw,hashlib.sha256(raw).hexdigest(),"fixture","server")
                read.assert_not_called()
