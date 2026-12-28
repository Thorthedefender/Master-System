import sqlite3
import unittest
from unittest.mock import patch
from services.fabric import msc_autonomy_resource_admission as r
from services.fabric import msc_autonomy_review_leases as l
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_conflict_locks as c
from tests import test_pr37_autonomy_attempts as fixtures
from tests.test_pr37_autonomy_review_leases import RESOURCE_SAMPLE

class ResourceTests(unittest.TestCase):
    setUp=fixtures.AttemptTests.setUp
    claim=fixtures.AttemptTests.claim
    start=fixtures.AttemptTests.start
    ack=fixtures.AttemptTests.ack
    release=fixtures.AttemptTests.release
    transition=fixtures.AttemptTests.transition
    def claim_sample(self,sample):
        p=self.task
        return l.claim(self.con,p["task_id"],p["revision"],p["task_sha256"],"review-one",30,self.now,environ=self.e,resource_sample=sample)
    def test_each_pressure_denies_before_mutation(self):
        for key,value in (("disk_free_bytes",0),("memory_available_bytes",0),("cpu_load_milli",4000)):
            with self.assertRaises(PermissionError):self.claim_sample({**RESOURCE_SAMPLE,key:value})
            self.assertEqual(t.load(self.con,self.task["task_id"]),self.task)
            self.assertIsNone(c.load(self.con,self.task["task_id"]))
    def test_exact_reserve_boundaries(self):
        sample={"cpu_capacity_milli":500,"cpu_load_milli":250,
                "memory_available_bytes":r.MIN_MEMORY+r.MEMORY_PER_REVIEW,
                "disk_free_bytes":r.MIN_DISK+r.DISK_PER_REVIEW}
        self.assertEqual(r.evaluate(sample,0),[])
        self.assertEqual(set(r.evaluate(sample,1)),{"cpu_reserve","memory_reserve","disk_reserve"})
        self.assertIn("reservation_capacity",r.evaluate(RESOURCE_SAMPLE,2))
    def test_invalid_samples_are_not_admission(self):
        for sample in ({}, {**RESOURCE_SAMPLE,"cpu_capacity_milli":True},{**RESOURCE_SAMPLE,"disk_free_bytes":-1}):
            with self.assertRaises(ValueError):self.claim_sample(sample)
    def test_default_claim_uses_native_measurement(self):
        p=self.task
        with patch.object(r,"measure",return_value={**RESOURCE_SAMPLE,"disk_free_bytes":0}) as measure:
            with self.assertRaises(PermissionError):
                l.claim(self.con,p["task_id"],p["revision"],p["task_sha256"],"review-one",30,self.now,environ=self.e)
            measure.assert_called_once_with(self.con)
    def test_native_measurement_failure_fences_claim(self):
        p=self.task
        with patch.object(r,"measure",side_effect=PermissionError("autonomy_resource_measurement_unavailable")):
            with self.assertRaises(PermissionError):
                l.claim(self.con,p["task_id"],p["revision"],p["task_sha256"],"review-one",30,self.now,environ=self.e)
    def test_persisted_lease_pin_and_release_capacity(self):
        claim=self.claim();receipt=r.require_pinned(claim["lease"])
        self.assertEqual(receipt["sample"],RESOURCE_SAMPLE)
        self.assertEqual(r.inspect(self.con,self.now,sample=RESOURCE_SAMPLE)["active_reservations"],1)
        self.release(claim)
        self.assertEqual(r.inspect(self.con,self.now,sample=RESOURCE_SAMPLE)["active_reservations"],0)
    def test_uncertain_work_still_consumes_capacity(self):
        claim=self.claim();p=self.start(claim);self.ack(claim,p,"dispatch_uncertain")
        self.assertEqual(r.inspect(self.con,self.now,sample=RESOURCE_SAMPLE)["active_reservations"],1)
    def test_missing_resource_pin_denies_new_attempt(self):
        claim=self.claim();lease=claim["lease"]
        with self.assertRaises(PermissionError):r.require_pinned({k:v for k,v in lease.items() if k!="resource_admission"})
    def test_restart_preserves_admission_receipt(self):
        claim=self.claim();self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(r.require_pinned(l.load(peer,self.task["task_id"])),claim["lease"]["resource_admission"])

    def test_new_attempt_remeasures_and_denies_pressure(self):
        from services.fabric import msc_autonomy_attempts as attempts
        l=self.claim()
        args=(self.con,l["task"]["task_id"],l["lease"]["generation"],"review-one",l["token"],self.now)
        with patch.object(r,"measure",return_value={**RESOURCE_SAMPLE,"disk_free_bytes":0}):
            with self.assertRaises(PermissionError):
                attempts.start(*args,environ=self.e,recheck_resources=True)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_attempts").fetchone()[0],0)
        with patch.object(r,"measure",return_value=RESOURCE_SAMPLE):
            self.assertEqual(attempts.start(*args,environ=self.e,recheck_resources=True)["phase"],"STARTED")

    def test_released_reservation_cannot_be_reused_for_resource_recheck(self):
        claim=self.claim()
        self.release(claim)
        with self.assertRaisesRegex(PermissionError,"reservation_changed"):
            r.require_start_capacity(self.con,claim["task"],claim["lease"],self.now,sample=RESOURCE_SAMPLE)

    def test_corrupt_retained_conflict_evidence_denies_capacity(self):
        self.claim()
        self.con.execute("UPDATE cognitive_autonomy_conflict_locks SET receipt_json='{}'")
        with self.assertRaises(ValueError):r.occupied(self.con)
