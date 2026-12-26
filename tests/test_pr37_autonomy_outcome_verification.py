import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_outcome_verification as v
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_preauthorized_recovery as r
from tests.test_pr37_autonomy_preauthorized_recovery import RecoveryTests

class OutcomeTests(unittest.TestCase):
    claim=RecoveryTests.claim
    start=RecoveryTests.start
    ack=RecoveryTests.ack
    transition=RecoveryTests.transition
    prepared=RecoveryTests.prepared
    apply=RecoveryTests.apply
    def setUp(self):
        RecoveryTests.setUp(self)
        self.con.commit();self.con.executescript(v.DDL);self.con.execute("BEGIN IMMEDIATE")
    def verify(self,kind):
        return v.verify_local(self.con,"recovery-one",kind,self.now)
    def test_pending_ack_is_not_success(self):
        claim=self.claim();start=self.start(claim)
        status=v.assess_task(self.con,self.task["task_id"],self.now)
        self.assertEqual(status["status"],"attempt_pending")
        self.ack(claim,start)
        status=v.assess_task(self.con,self.task["task_id"],self.now)
        self.assertEqual(status["status"],"review_ack_is_not_outcome")
        self.assertFalse(status["task_success_verified"])
        with self.assertRaises(PermissionError):
            self.transition("SUCCEEDED","worker_completed",claim["task"])
    def test_no_transport_or_caller_effect_as_proof(self):
        with self.assertRaises(ValueError):self.verify("http_202")
        with self.assertRaises(PermissionError):self.verify("local_recovery_effect")
    def test_durable_effect_is_only_local(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        proof=self.verify("local_recovery_effect")
        self.assertTrue(proof["local_effect_verified"])
        self.assertFalse(proof["task_success_verified"])
        self.assertEqual(self.verify("local_recovery_effect"),proof)
        self.assertEqual(t.load(self.con,pin["task_id"])["state"],"HELD")
    def test_noop_requires_current_exact_hold(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        proof=self.verify("local_hold_noop")
        self.assertTrue(proof["local_noop_verified"])
        self.assertFalse(proof["verified_task_noop"])
        held=t.load(self.con,pin["task_id"])
        self.transition("CANCELLED","operator_cancelled",held)
        with self.assertRaises(PermissionError):self.verify("local_hold_noop")
        self.assertEqual(v.load(self.con,proof["proof_id"]),proof)
    def test_missing_recovery_receipt_invalidates_proof(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        proof=self.verify("local_recovery_effect")
        self.con.execute("PRAGMA defer_foreign_keys=ON")
        self.con.execute("DELETE FROM cognitive_autonomy_recovery_receipts")
        with self.assertRaises(PermissionError):v.load(self.con,proof["proof_id"])
    def test_restart_preserves_proof(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        proof=self.verify("local_recovery_effect");self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(v.load(peer,proof["proof_id"]),proof)
    def test_corruption_blocks_proof(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        proof=self.verify("local_recovery_effect")
        self.con.execute("UPDATE cognitive_autonomy_outcome_proofs SET receipt_json='{}'")
        with self.assertRaises(ValueError):v.load(self.con,proof["proof_id"])
    def test_uncertainty_stays_unverified(self):
        claim=self.claim();start=self.start(claim);self.ack(claim,start,"dispatch_uncertain")
        out=v.assess_task(self.con,self.task["task_id"],self.now)
        self.assertEqual(out["status"],"uncertain_effect")
        self.assertFalse(out["task_success_verified"])

    def test_assessment_distinguishes_current_hold_from_historical_proof(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        proof=self.verify("local_hold_noop")
        before=v.assess_task(self.con,pin["task_id"],self.now)
        self.assertEqual(before["local_proofs"][0]["proof_sha256"],proof["proof_sha256"])
        self.assertTrue(before["local_proofs"][0]["current_local_hold_verified"])
        held=t.load(self.con,pin["task_id"])
        self.transition("CANCELLED","operator_cancelled",held)
        after=v.assess_task(self.con,pin["task_id"],self.now)
        self.assertFalse(after["local_proofs"][0]["current_local_hold_verified"])
        self.assertFalse(after["task_success_verified"])

    def test_missing_native_lease_invalidates_local_proof(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        proof=self.verify("local_recovery_effect")
        self.con.execute("DELETE FROM cognitive_autonomy_review_leases WHERE task_id=?",(pin["task_id"],))
        with self.assertRaises(ValueError):v.load(self.con,proof["proof_id"])

    def test_future_proof_cannot_be_replayed_or_assessed(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        earlier=self.now;self.now+=timedelta(seconds=1)
        self.verify("local_recovery_effect")
        with self.assertRaises(PermissionError):
            v.verify_local(self.con,"recovery-one","local_recovery_effect",earlier)
        with self.assertRaises(PermissionError):v.assess_task(self.con,pin["task_id"],earlier)

    def test_corrupt_insert_rolls_back_only_proof_unit(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        self.con.execute("""CREATE TEMP TRIGGER corrupt_proof AFTER INSERT ON cognitive_autonomy_outcome_proofs
            BEGIN UPDATE cognitive_autonomy_outcome_proofs SET receipt_json='{}' WHERE proof_id=NEW.proof_id; END""")
        with self.assertRaises(ValueError):self.verify("local_recovery_effect")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_outcome_proofs").fetchone()[0],0)
        self.assertEqual(t.load(self.con,pin["task_id"])["state"],"HELD")
        self.assertTrue(self.con.in_transaction)
        self.con.execute("DROP TRIGGER corrupt_proof")
        self.assertTrue(self.verify("local_recovery_effect")["local_effect_verified"])

    def test_permanent_failure_is_not_generic_unverified_outcome(self):
        from services.fabric import msc_autonomy_retry_classification as retry
        claim=self.claim();start=self.start(claim)
        retry.record(self.con,claim["task"]["task_id"],claim["lease"]["generation"],"review-one",claim["token"],
            start["receipt_sha256"],"permission_denied",self.now,environ=self.e)
        out=v.assess_task(self.con,self.task["task_id"],self.now)
        self.assertEqual(out["status"],"permanent_failure_hold")
        self.assertTrue(out["permanent_failure_hold"])
        self.assertFalse(out["task_success_verified"])

    def test_deleted_recovery_receipt_blocks_new_outcome_assessment(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        self.con.execute("DELETE FROM cognitive_autonomy_recovery_receipts")
        with self.assertRaisesRegex(ValueError,"budget_history_gap"):
            v.assess_task(self.con,pin["task_id"],self.now)
