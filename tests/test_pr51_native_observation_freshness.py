"""Native synthetic world-store evidence freshness; no cognitive execution."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import tempfile
import unittest

from services.fabric.msc_observation_freshness import ObservationFreshness
from services.fabric.msc_world_model import WorldModelStore

class NativeObservationFreshnessTests(unittest.TestCase):
    def test_bad_clock_samples_hold_and_invalidate_prior_receipt(self):
        base=datetime(2026,1,1,tzinfo=timezone.utc)
        row={"updated_at":base.isoformat(),"value":0}
        values={"mono":1,"wall":base}
        freshness=ObservationFreshness(monotonic=lambda:values["mono"],wall=lambda:values["wall"])
        freshness.record("fixture",row)
        self.assertTrue(freshness.classify("fixture",row,"service")["current_evidence_eligible"])
        for invalid in (True,float("nan"),float("inf"),-1,"invalid",10**400):
            values["mono"]=invalid
            self.assertEqual(freshness.classify("fixture",row,"service")["status"],"clock_discontinuity")
            self.assertFalse(freshness.classify("fixture",row,"service")["current_evidence_eligible"])
        values["wall"]=base.replace(tzinfo=None)
        values["mono"]=1
        self.assertEqual(freshness.classify("fixture",row,"service")["status"],"clock_discontinuity")
        freshness.record("fixture",row)
        values["wall"]=base
        self.assertEqual(freshness.classify("fixture",row,"service")["status"],"historical_or_untracked")

    def test_backward_and_nonfinite_clock_held_without_fake_age(self):
        base=datetime(2026,1,1,tzinfo=timezone.utc)
        row={"updated_at":base.isoformat()}
        values={"mono":100,"wall":base}
        f=ObservationFreshness(monotonic=lambda:values["mono"],wall=lambda:values["wall"])
        f.record("fixture",row)
        values["mono"]=99
        self.assertIsNone(f.classify("fixture",row,"service")["age_seconds"])
        values.update(mono=101,wall=base+timedelta(seconds=12))
        self.assertEqual(f.classify("fixture",row,"service")["status"],"clock_discontinuity")

    def test_native_partial_merge_and_fresh_store_restart_are_historical(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"world.db"
            world=WorldModelStore(path)
            first=world.observe(kind="service",name="fixture",state={"one":1,"two":2})["entity"]
            self.assertTrue(world.state()["entities"][0]["freshness"]["current_evidence_eligible"])
            world.observe(kind="service",name="fixture",entity_id=first["entity_id"],state={"one":3})
            report=world.state()["entities"][0]
            self.assertEqual(report["state"],{"one":3,"two":2})
            self.assertEqual(report["freshness"]["status"],"partial_update")
            self.assertFalse(report["freshness"]["current_evidence_eligible"])
            restored=WorldModelStore(path)
            state=restored.state()["entities"][0]
            self.assertEqual(state["state"],report["state"])
            self.assertEqual(state["freshness"]["status"],"historical_or_untracked")
            self.assertFalse(state["freshness"]["current_evidence_eligible"])

    def test_native_only_local_age_expired_no_source_attestation(self):
        with tempfile.TemporaryDirectory() as tmp:
            world=WorldModelStore(Path(tmp)/"world.db")
            values={"mono":1.0,"wall":datetime.now(timezone.utc)+timedelta(seconds=1)}
            world._freshness=ObservationFreshness(monotonic=lambda:values["mono"],wall=lambda:values["wall"])
            world.observe(kind="service",name="fixture",state={"one":1})
            current=world.state()["entities"][0]["freshness"]
            self.assertEqual(current["status"],"recent_local_receipt")
            self.assertFalse(current["source_time_verified"])
            values["mono"]+=60
            values["wall"]+=timedelta(seconds=60)
            old=world.state()["entities"][0]["freshness"]
            self.assertEqual(old["status"],"expired")
            self.assertFalse(old["current_evidence_eligible"])
            self.assertTrue(old["refresh_required"])
