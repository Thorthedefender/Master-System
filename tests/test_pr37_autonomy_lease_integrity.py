"""PR37-160: native claim identity and lifetime need independent evidence."""
import json
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric.msc_goal_normalization import digest
from tests import test_pr37_autonomy_review_leases as fixtures

class LeaseIntegrityTests(unittest.TestCase):
    setUp=fixtures.LeaseTests.setUp
    claim=fixtures.LeaseTests.claim
    release=fixtures.LeaseTests.release

    def change_lease(self,receipt,**updates):
        raw={**receipt,**updates}
        raw.pop("lease_sha256")
        raw["lease_sha256"]=digest(raw)
        self.con.execute("UPDATE cognitive_autonomy_review_leases SET receipt_json=? WHERE task_id=?",
                         (json.dumps(raw,sort_keys=True),raw["task_id"]))
        return raw

    def test_resealed_holder_and_token_cannot_authenticate(self):
        r=self.claim()
        self.change_lease(r["lease"],holder="different-reviewer",token_sha256=digest("a"*64))
        with self.assertRaises((PermissionError,ValueError)):
            leases.current_lease(self.con,r["task"]["task_id"],1,"different-reviewer","a"*64,self.now,environ=self.e)

    def test_resealed_lease_cannot_extend_actual_short_window(self):
        r=self.claim(seconds=1)
        self.change_lease(r["lease"],expires_at=(self.now+timedelta(seconds=30)).isoformat())
        with self.assertRaises((PermissionError,ValueError)):
            leases.current_lease(self.con,r["task"]["task_id"],1,"review-one",r["token"],
                                 self.now+timedelta(seconds=2),environ=self.e)

    def test_historical_claim_is_preserved_and_prior_attempt_binds_it(self):
        from services.fabric import msc_autonomy_attempts as attempts
        from tests.test_pr37_autonomy_attempts import AttemptTests
        r=self.claim(seconds=1)
        start=AttemptTests.start(self,r)
        AttemptTests.ack(self,r,start)
        queued=self.release(r)
        self.claim(queued)
        self.assertEqual(leases.historical(self.con,r["task"]["task_id"],1),r["lease"])
        self.assertEqual(attempts.load(self.con,start["attempt_id"])["start"],start)
        start["lease_sha256"]="a"*64
        start=attempts.seal({k:v for k,v in start.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_attempts SET receipt_json=?",(json.dumps(start),))
        with self.assertRaisesRegex(ValueError,"original_lease_binding_invalid"):
            attempts.load(self.con,start["attempt_id"])

    def test_missing_history_blocks_claim_and_fence(self):
        r=self.claim()
        self.con.execute("DELETE FROM cognitive_autonomy_review_lease_history")
        with self.assertRaisesRegex(ValueError,"history_binding_invalid"):
            self.release(r)

    def test_legacy_migration_does_not_invent_independent_evidence(self):
        r=self.claim()
        self.con.commit()
        self.con.execute("DROP TABLE cognitive_autonomy_review_lease_history")
        self.con.executescript(leases.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_review_leases").fetchone()[0],1)
        with self.assertRaisesRegex(ValueError,"history_binding_invalid"):
            self.release(r)

    def test_history_failure_rolls_back_reservation(self):
        import sqlite3
        from services.fabric import msc_autonomy_tasks as tasks
        self.con.execute("""CREATE TRIGGER reject_history BEFORE INSERT ON cognitive_autonomy_review_lease_history
            BEGIN SELECT RAISE(ABORT,'fixture'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.claim()
        self.assertEqual(tasks.load(self.con,self.task["task_id"]),self.task)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_review_leases").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_conflict_locks").fetchone()[0],0)
