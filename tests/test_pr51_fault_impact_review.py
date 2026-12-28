"""Manual fault priority display only; no incident actions or runtime."""
import unittest
from services.system.msc_local_fault_router import route_local_fault

class FaultImpactReviewTests(unittest.TestCase):
    def report(self, **kw):
        data = dict(subsystem='RUNTIME', fault_kind='RUNTIME_EXCEPTION', reproduction='REPRODUCED')
        data.update(kw)
        return route_local_fault(data)

    def test_unmeasured_high_impact_requires_urgent_manual_review(self):
        result = self.report(declared_impact='HIGH')
        review = result['impact_review']
        self.assertEqual(review['review_priority'], 'urgent_review')
        self.assertEqual(review['measurement_status'], 'unverified')
        self.assertFalse(review['impact_verified'])
        self.assertFalse(result['repair_executed'])
        self.assertTrue(result['owner_review_required'])
        self.assertEqual(self.report(fault_kind='UNKNOWN', declared_impact='HIGH')['impact_review']['review_priority'], 'urgent_review')

    def test_legacy_and_unknown_impact_never_imply_low(self):
        for kw in ({}, {'declared_impact':'UNKNOWN'}):
            review = self.report(**kw)['impact_review']
            self.assertEqual(review['declared_impact'], 'UNKNOWN')
            self.assertEqual(review['review_priority'], 'review_required')
            self.assertFalse(review['impact_verified'])

    def test_low_report_cannot_downgrade_integrity_or_unknown_fault(self):
        for fault, priority in [('SOURCE_INTEGRITY_MISMATCH','urgent_review'),('UNKNOWN','manual_triage')]:
            review = self.report(fault_kind=fault, declared_impact='LOW')['impact_review']
            self.assertEqual(review['review_priority'], priority)
            self.assertFalse(review['impact_verified'])

    def test_impact_field_strict_and_private_text_not_echoed(self):
        for bad in (None, True, ['HIGH'], 'private marker', 'A'*81):
            with self.subTest(bad=bad), self.assertRaises(ValueError) as caught:
                self.report(declared_impact=bad)
            self.assertNotIn('private marker', str(caught.exception))
        with self.assertRaises(ValueError):
            self.report(declared_impact='HIGH', impact_verified=True)

    def test_all_declared_states_leave_authority_and_routing_unchanged(self):
        baseline = self.report()
        for impact in ('LOW', 'MODERATE', 'HIGH', 'UNKNOWN'):
            result = self.report(declared_impact=impact)
            self.assertEqual(result['status'], baseline['status'])
            self.assertEqual(result['suggested_next_gate'], baseline['suggested_next_gate'])
            self.assertEqual(result['authority'], baseline['authority'])
            self.assertFalse(result['impact_review']['authorizes_action'])
