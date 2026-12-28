"""Composite fault tests; no actual network or production grants."""
import unittest
from unittest.mock import Mock, patch
from services.system.msc_master_degraded_policy import proxy_write_held, peer_health_hold
from services.system.msc_master_write_arbitration import WriterArbiter, WriteConflict
from services.system.msc_project_principal import bind_authorized_scope


def healthy():
    return {"id":"msc-ingest-node","configured":True,"reachability":"reachable",
            "health":"healthy","evidence":"native_health_http","freshness":"current",
            "evidence_age_seconds":1,"freshness_ttl_seconds":30,
            "source_revision":"fixture:1","last_observation_at":"2027-01-01T00:00:00+00:00"}


class SystemInvariantFaults(unittest.TestCase):
    def test_missing_duplicate_conflicting_and_malformed_evidence_holds(self):
        for rows in ([],[healthy(),healthy()],[healthy(),{**healthy(),"health":"unhealthy"}],
                     [None],[{**healthy(),"configured":1}],[{**healthy(),"health":"unknown"}]):
            with self.subTest(rows=rows):
                self.assertTrue(proxy_write_held("POST","ingest",{"components":rows}))
                self.assertTrue(proxy_write_held("DELETE","ingest",{"components":rows}))
                self.assertFalse(proxy_write_held("GET","ingest",{"components":rows}))

    def test_stale_synthetic_and_clock_conflict_never_open_write(self):
        for changes in ({"freshness":"stale"},{"freshness":"pending"},{"evidence":"synthetic_fixture"},
                        {"evidence":"injected_probe"},{"evidence_age_seconds":30},
                        {"evidence_age_seconds":-1},{"evidence_age_seconds":float("nan")},
                        {"freshness_ttl_seconds":31},{"source_revision":None}):
            self.assertIsNotNone(peer_health_hold("msc-ingest-node",{"components":[{**healthy(),**changes}]}))
        self.assertFalse(proxy_write_held("POST","ingest",{"components":[healthy()]}))

    def test_simultaneous_stale_and_denied_grant_no_effect(self):
        scope=Mock()
        scope.require.side_effect=PermissionError("denied")
        effect=Mock()
        evidence={"components":[{**healthy(),"freshness":"stale"}]}
        self.assertTrue(proxy_write_held("POST","ingest",evidence))
        with self.assertRaises(PermissionError):
            with bind_authorized_scope(scope,"write"):
                if not proxy_write_held("POST","ingest",evidence):
                    effect()
        effect.assert_not_called()

    def test_stale_writer_revision_cannot_apply_after_failed_step(self):
        arbiter=WriterArbiter()
        effect=Mock()
        old=arbiter.revision("fixture")
        with self.assertRaises(RuntimeError):
            with arbiter.claim("fixture","run",expected_revision=old):
                raise RuntimeError("fixture failure")
        with self.assertRaises(WriteConflict):
            with arbiter.claim("fixture","next",expected_revision=old):
                effect()
        effect.assert_not_called()

    def test_readiness_reports_absent_required_peers(self):
        from services.system.msc_master_readiness import BootReadiness
        gate=BootReadiness("server_integrated",".")
        with patch("services.system.msc_master_readiness.component_inventory",return_value={"components":[]}):
            report=gate.report()
        self.assertFalse(report["required_dependencies_healthy"])
        self.assertEqual({row["id"] for row in report["dependency_concerns"]},
                         {"msc-ingest-node","msc-receipt-sandbox"})
