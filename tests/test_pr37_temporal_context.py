import tempfile
import unittest
from pathlib import Path
from services.fabric.msc_world_model import WorldModelStore
from services.fabric.msc_temporal_context import TemporalHold,validate_times

OLD={"effective_at":"2020-01-01T00:00:00Z","observed_at":"2020-01-02T00:00:00Z"}
NEW={"effective_at":"2020-02-01T00:00:00Z","observed_at":"2020-02-02T00:00:00Z"}

class TemporalContextTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=WorldModelStore(Path(tmp.name)/"world.sqlite3")

    def revision(self):
        return self.store.state()["snapshot"]["revision"]

    def observe(self,timing,state):
        return self.store.observe(kind="service",name="fixture",entity_id="fixture",state=state,
                                  expected_revision=self.revision(),temporal=timing)

    def test_as_of_effective_time_and_known_revision(self):
        self.observe(OLD,{"value":"old","removed":True})
        old_revision=self.revision()
        self.observe(NEW,{"value":"new"})
        new_revision=self.revision()
        self.assertEqual(self.store.state()["entities"][0]["state"],{"value":"new"})
        result=self.store.temporal_as_of(entity_id="fixture",effective_as_of="2020-01-15T00:00:00Z",known_revision=new_revision)
        self.assertEqual(result["entity"]["state"]["value"],"old")
        self.assertEqual(result["superseded_at"],"2020-02-01T00:00:00.000000+00:00")
        self.assertFalse(result["current_context_eligible"])
        earlier=self.store.temporal_as_of(entity_id="fixture",effective_as_of="2020-03-01T00:00:00Z",known_revision=old_revision)
        self.assertEqual(earlier["entity"]["state"]["value"],"old")
        self.assertIsNone(earlier["superseded_at"])
        later=self.store.temporal_as_of(entity_id="fixture",effective_as_of="2020-03-01T00:00:00Z",known_revision=new_revision)
        self.assertEqual(later["entity"]["state"],{"value":"new"})

    def test_late_conflicting_and_unversioned_updates_hold(self):
        self.observe(NEW,{"value":"new"})
        rev=self.revision()
        for timing in (OLD,NEW,None):
            with self.assertRaises(TemporalHold):
                self.observe(timing,{"value":"wrong"})
            self.assertEqual(self.revision(),rev)
            self.assertEqual(self.store.state()["entities"][0]["state"],{"value":"new"})

    def test_future_naive_and_invalid_order_rejected(self):
        for timing in ({"effective_at":"2020-01-01","observed_at":OLD["observed_at"]},
                       {"effective_at":NEW["effective_at"],"observed_at":OLD["observed_at"]},
                       {"effective_at":OLD["effective_at"],"observed_at":"2999-01-01T00:00:00Z"}):
            with self.assertRaises(TemporalHold):
                self.observe(timing,{})
        self.assertEqual(self.store.state()["entities"],[])

    def test_untracked_native_projection_change_is_held(self):
        self.observe(OLD,{"value":"old"})
        with self.store._connect() as con:
            con.execute("UPDATE world_entities SET state_json='{}' WHERE entity_id='fixture'")
        entity=self.store.state()["entities"][0]
        self.assertEqual(entity["temporal"]["status"],"temporal_integrity_hold")
        self.assertFalse(entity["freshness"]["current_evidence_eligible"])
        with self.assertRaises(TemporalHold):
            self.observe(NEW,{"value":"new"})

    def test_legacy_not_misrepresented_as_effective_time(self):
        self.store.observe(kind="service",name="legacy",state={"value":1})
        entity=self.store.state()["entities"][0]
        self.assertEqual(entity["temporal"]["status"],"legacy_time_unknown")
        self.assertIsNone(entity["temporal"]["effective_at"])
        self.assertFalse(entity["temporal"]["source_time_verified"])

    def test_fresh_receipt_cannot_refresh_old_declared_observation(self):
        self.observe(OLD,{"value":"historical"})
        entity=self.store.state()["entities"][0]
        self.assertEqual(entity["temporal"]["status"],"declared_observation_expired")
        self.assertFalse(entity["freshness"]["current_evidence_eligible"])

    def test_recent_declared_observation_can_be_current(self):
        from datetime import datetime, timezone, timedelta
        now=datetime.now(timezone.utc)
        timing={"effective_at":(now-timedelta(days=1)).isoformat(),
                "observed_at":(now-timedelta(seconds=1)).isoformat()}
        self.observe(timing,{"value":"current"})
        entity=self.store.state()["entities"][0]
        self.assertEqual(entity["temporal"]["status"],"declared_current")
        self.assertTrue(entity["freshness"]["current_evidence_eligible"])

    def test_explicit_reference_cannot_alias_existing_name(self):
        self.observe(OLD,{"value":"old"})
        rev=self.revision()
        with self.assertRaises(TemporalHold):
            self.store.observe(kind="service",name="fixture",entity_id="other",state={"value":"wrong"},
                               expected_revision=rev,temporal=NEW)
        self.assertEqual(self.revision(),rev)
