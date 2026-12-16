import sys
import sqlite3
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_block_recovery import install_block_receipts, block_inventory, probe_dependency


class BlockRecoveryTests(unittest.TestCase):
    def test_policy_and_technical_receipts_and_age(self):
        with sqlite3.connect(":memory:") as c:
            c.executescript("""
                CREATE TABLE jobs(id TEXT PRIMARY KEY,status TEXT);
                CREATE TABLE artifacts(id TEXT PRIMARY KEY,job_id TEXT,status TEXT,disposition TEXT);
                CREATE TABLE artifact_workflow(artifact_id TEXT PRIMARY KEY,stage TEXT,work_state TEXT);
                INSERT INTO jobs VALUES('j','STAGED');
                INSERT INTO artifacts VALUES('legacy','j','STAGED','QUARANTINE');
            """)
            install_block_receipts(c)
            c.execute("INSERT INTO artifacts VALUES('a','j','STAGED','QUARANTINE')")
            c.execute("INSERT INTO artifacts VALUES('b','j','APPROVED','APPROVED_FOR_DOWNSTREAM_IMPORT')")
            c.execute("INSERT INTO artifact_workflow VALUES('b','projection_blocked','blocked')")
            report=block_inventory(c,"j",now=datetime.now(timezone.utc)+timedelta(days=2))
            self.assertEqual(report["total"],3)
            self.assertEqual(report["overdue_known_count"],2)
            self.assertEqual(report["unknown_age_count"],1)
            self.assertTrue(all(not x["retry_eligible"] for x in report["items"]))
            self.assertEqual(report["items"][0]["code"],"policy_quarantine")
            self.assertEqual(report["items"][1]["code"],"native_projection_failed")
            c.execute("UPDATE artifacts SET status='REJECTED' WHERE id='a'")
            self.assertEqual(block_inventory(c,"j")["total"],2)

    def test_read_only_dependency_outcomes(self):
        self.assertEqual(probe_dependency("")["status"],"not_configured")
        with patch("msc_ingest_block_recovery.build_opener") as opener:
            opener.return_value.open.side_effect=HTTPError("http://fixture",403,"forbidden",{},None)
            self.assertEqual(probe_dependency("http://fixture")["status"],"unauthorized")
            opener.return_value.open.side_effect=URLError("offline")
            self.assertEqual(probe_dependency("http://fixture")["status"],"unavailable")


if __name__=="__main__":
    unittest.main()
