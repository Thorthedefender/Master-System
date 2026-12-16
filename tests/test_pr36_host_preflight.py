"""Read-only preflight and isolated restore drill fixtures."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ops.maintenance import msc_pr36_host_preflight as pre


class HostPreflightTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.backup=self.root/"backup.sqlite3"
        with sqlite3.connect(self.backup) as c:
            c.execute("CREATE TABLE fixture(id INTEGER PRIMARY KEY,value TEXT)")
            c.execute("INSERT INTO fixture VALUES(1,'synthetic')")
        self.sha=hashlib.sha256(self.backup.read_bytes()).hexdigest()

    def test_backup_checksum_integrity_and_restore_to_new_target(self):
        self.assertTrue(pre.verify_backup(self.backup,self.sha)["ok"])
        target=self.root/"restore.sqlite3"
        result=pre.restore_drill(self.backup,self.sha,target)
        self.assertTrue(result["isolated_target_verified"])
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(),self.sha)
        with self.assertRaises(ValueError):
            pre.restore_drill(self.backup,self.sha,target)
        with self.assertRaises(ValueError):
            pre.restore_drill(self.backup,self.sha,self.backup)
        self.assertEqual(hashlib.sha256(self.backup.read_bytes()).hexdigest(),self.sha)

    def test_bad_hash_and_sidecar_block_restore(self):
        self.assertFalse(pre.verify_backup(self.backup,"0"*64)["ok"])
        Path(str(self.backup)+"-wal").write_bytes(b"fixture")
        self.assertFalse(pre.verify_backup(self.backup,self.sha)["ok"])
        with self.assertRaises(ValueError):
            pre.restore_drill(self.backup,self.sha,self.root/"unused.sqlite3")

    def test_image_identity_and_rollback_write_gate(self):
        image="sha256:"+"a"*64
        with patch.object(pre,"inspect_image",return_value={"ok":True}),patch(
            "services.fabric.msc_technical_run_coordinator._memory_available",return_value=1024**3):
            result=pre.preflight({"databases":[{"role":"fixture","database":str(self.backup),
                "backup":str(self.backup),"backup_sha256":self.sha}],
                "images":[{"role":"fixture","candidate_id":image,"rollback_id":image}],
                "disk_path":str(self.root),"minimum_disk_bytes":128*1024**2,"minimum_memory_bytes":128*1024**2})
        self.assertFalse(result["deployment_permitted"])
        self.assertFalse(result["rollback_write_compatibility_verified"])
        self.assertFalse(pre.inspect_image("latest")["ok"])


if __name__=="__main__":
    unittest.main()
