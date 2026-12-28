import tempfile
import unittest
from pathlib import Path
from services.fabric.msc_world_model import WorldModelStore
from services.fabric.msc_temporal_context import TemporalHold

class TemporalIntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.store=WorldModelStore(Path(tmp.name)/"world.db")
        self.old={"effective_at":"2020-01-01T00:00:00Z","observed_at":"2020-01-02T00:00:00Z"}
        self.new={"effective_at":"2020-02-01T00:00:00Z","observed_at":"2020-02-02T00:00:00Z"}
        self.store.observe(kind="service",name="fixture",entity_id="fixture",state={"value":"old"},
                           expected_revision=self.store.state()["snapshot"]["revision"],temporal=self.old)
    def test_corrupt_historical_projection_holds_current_and_new_write(self):
        with self.store._connect() as c:
            c.execute("UPDATE world_temporal_observations SET projection_json='{}' WHERE entity_id='fixture'")
        state=self.store.state()
        self.assertEqual(state["entities"][0]["temporal"]["status"],"temporal_integrity_hold")
        rev=state["snapshot"]["revision"]
        with self.assertRaises(TemporalHold):
            self.store.observe(kind="service",name="fixture",entity_id="fixture",state={"value":"new"},
                               expected_revision=rev,temporal=self.new)
        self.assertEqual(self.store.state()["snapshot"]["revision"],rev)
        with self.assertRaises(TemporalHold):
            self.store.temporal_as_of(entity_id="fixture",effective_as_of="2020-03-01T00:00:00Z",known_revision=rev)
    def test_declared_time_corruption_held_before_new_revision(self):
        with self.store._connect() as c:
            c.execute("UPDATE world_temporal_observations SET observed_at='malformed' WHERE entity_id='fixture'")
        state=self.store.state()
        self.assertEqual(state["entities"][0]["temporal"]["status"],"temporal_integrity_hold")
        rev=state["snapshot"]["revision"]
        with self.assertRaises(TemporalHold):
            self.store.observe(kind="service",name="fixture",entity_id="fixture",state={"value":"new"},
                               expected_revision=rev,temporal=self.new)
        self.assertEqual(self.store.state()["snapshot"]["revision"],rev)
