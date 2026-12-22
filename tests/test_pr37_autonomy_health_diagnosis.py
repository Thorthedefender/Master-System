import sqlite3
import unittest
from datetime import timedelta
from unittest.mock import patch
from services.fabric import msc_autonomy_health_diagnosis as h
from services.fabric import msc_autonomy_pause as p
from tests.test_pr37_autonomy_tasks import TaskTests
from tests.test_pr37_autonomy_review_leases import RESOURCE_SAMPLE

class HealthDiagnosisTests(unittest.TestCase):
    def setUp(self):
        TaskTests.setUp(self)
        self.con.commit();self.con.executescript(h.DDL);self.con.execute("BEGIN IMMEDIATE")
        self.bad={**RESOURCE_SAMPLE,"disk_free_bytes":0}
    def record(self,seconds,sample=None):
        return h.record(self.con,self.now+timedelta(seconds=seconds),environ=self.e,sample=self.bad if sample is None else sample)
    def test_two_samples_and_single_active_diagnosis(self):
        self.assertEqual(self.record(0)["events"],[])
        r=self.record(30);self.assertEqual(len(r["events"]),1)
        pid=r["events"][0]["diagnosis_id"]
        self.assertEqual(self.record(60)["events"],[])
        self.assertEqual(h.inventory(self.con)["active"][0]["diagnosis_id"],pid)
    def test_hysteresis_and_recovery_without_effect_claim(self):
        self.record(0);self.record(30)
        middle={**RESOURCE_SAMPLE,"disk_free_bytes":600*1024*1024}
        self.record(60,middle);self.record(90,RESOURCE_SAMPLE)
        self.assertEqual(len(h.inventory(self.con)["active"]),1)
        r=self.record(120,RESOURCE_SAMPLE)
        self.assertEqual(r["events"][0]["event"],"RECOVERY_OBSERVED")
        self.assertFalse(r["events"][0]["external_effect_verified"])
        self.assertEqual(h.inventory(self.con)["active"],[])
        self.record(150);self.assertEqual(self.record(180)["events"],[])
    def test_rapid_repeated_probe_and_clock_regression_rejected(self):
        self.record(0)
        for sec in (-1,0,29):
            with self.assertRaises(PermissionError):self.record(sec)
    def test_gap_resets_confirmation(self):
        self.record(0)
        self.assertEqual(self.record(121)["events"],[])
        self.assertEqual(len(self.record(151)["events"]),1)
    def test_restart_retains_active_id(self):
        self.record(0);self.record(30);saved=h.inventory(self.con);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN")
            self.assertEqual(h.inventory(peer),saved)
    def test_pause_and_revocation_block_new_observations(self):
        p.pause(self.con,0,0,self.now)
        with self.assertRaises(PermissionError):self.record(0)
    def test_bad_measurement_denies_without_new_receipt(self):
        with patch.object(h.resources,"measure",side_effect=PermissionError("unavailable")):
            with self.assertRaises(PermissionError):h.record(self.con,self.now,environ=self.e)
        self.assertIsNone(h.load(self.con))
    def test_corrupt_sample_fails_closed(self):
        self.record(0)
        self.con.execute("UPDATE cognitive_autonomy_health_samples SET receipt_json='{}'")
        with self.assertRaises(ValueError):self.record(30)
    def test_three_metrics_are_bounded_and_never_execute(self):
        r={**self.bad,"memory_available_bytes":0,"cpu_load_milli":4000}
        self.record(0,r);out=self.record(30,r)
        self.assertEqual(len(out["events"]),3)
        self.assertFalse(out["execution_allowed"])
        self.assertEqual(len(h.inventory(self.con)["active"]),3)

    def test_stale_diagnosis_is_not_current_evidence(self):
        self.record(0);self.record(30)
        fresh=h.inventory(self.con,self.now+timedelta(seconds=30),environ=self.e)
        stale=h.inventory(self.con,self.now+timedelta(seconds=151),environ=self.e)
        self.assertTrue(fresh["current_sample_verified"])
        self.assertFalse(stale["current_sample_verified"])
        self.assertFalse(stale["diagnosis_actionable"])
        self.assertEqual(stale["active"],fresh["active"])

    def test_supplied_sample_is_not_native_measurement(self):
        self.record(0);self.record(30)
        current=self.now+timedelta(seconds=30)
        result=h.inventory(self.con,current,environ=self.e)
        self.assertTrue(result["current_sample_verified"])
        self.assertFalse(result["current_native_measurement"])
        self.assertEqual(result["measurement_source"],"supplied_sample")
        self.assertEqual(result["currently_confirmed_metrics"],["disk_headroom"])
        with patch.object(h.resources,"measure",return_value=self.bad):
            native=h.record(self.con,self.now+timedelta(seconds=60),environ=self.e)
        self.assertEqual(native["measurement_source"],"native_host")
        current=h.inventory(self.con,self.now+timedelta(seconds=60),environ=self.e)
        self.assertTrue(current["current_native_measurement"])
        self.assertEqual(current["currently_confirmed_metrics"],[])
        with patch.object(h.resources,"measure",return_value=self.bad):
            h.record(self.con,self.now+timedelta(seconds=90),environ=self.e)
        self.assertEqual(h.inventory(self.con,self.now+timedelta(seconds=90),environ=self.e)["currently_confirmed_metrics"],["disk_headroom"])
