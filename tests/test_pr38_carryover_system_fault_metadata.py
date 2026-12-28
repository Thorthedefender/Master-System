import unittest
from services.system.msc_master_degraded_policy import peer_health_hold,proxy_write_held

class FaultMetadataTests(unittest.TestCase):
    def sample(self):
        return {"components":[{"id":"msc-ingest-node","configured":True,"reachability":"reachable",
            "health":"healthy","evidence":"native_health_http","freshness":"current",
            "evidence_age_seconds":1,"freshness_ttl_seconds":30,"source_revision":"fixture:1",
            "last_observation_at":"2027-01-01T00:00:00+00:00"}]}
    def test_invalid_clock_metadata_holds_even_otherwise_current(self):
        for stamp in ("fixture","2027-01-01T00:00:00","x"*129):
            sample=self.sample();sample["components"][0]["last_observation_at"]=stamp
            self.assertIsNotNone(peer_health_hold("msc-ingest-node",sample))
            self.assertTrue(proxy_write_held("POST","ingest",sample))
            self.assertFalse(proxy_write_held("GET","ingest",sample))
        self.assertIsNone(peer_health_hold("msc-ingest-node",self.sample()))
    def test_unclassified_methods_do_not_open_mutation_gate(self):
        for method in ("PATCH","PUT","unknown",None,[]):
            self.assertTrue(proxy_write_held(method,"ingest",self.sample()))
        self.assertFalse(proxy_write_held("GET","ingest",self.sample()))
        self.assertTrue(proxy_write_held("POST","unclassified",self.sample()))
