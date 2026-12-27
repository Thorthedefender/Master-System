"""Actual fixed disposable witnesses and conservative review-only outcomes."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch
from services.backups import msc_fixture_rollback_readiness as review

class FixtureRollbackReadinessTests(unittest.TestCase):
    def test_actual_three_fixture_lanes_pass_but_rollback_write_always_unverified(self):
        r=review.run_review()
        self.assertEqual(r['status'],'local_review_complete')
        self.assertEqual([lane['status'] for lane in r['lanes']],['local_fixture_passed']*3+['unverified'])
        self.assertEqual(r['rollback_readiness'],'held')
        self.assertIn('rollback_write_compatibility',r['remaining_blockers'])
        for key in ('actual_runtime_restart_verified','rollback_write_verified','actual_host_verified','operation_authorized','promotion_supported'):
            self.assertIs(r[key],False)

    def test_positive_label_without_fixture_postconditions_cannot_pass(self):
        actual=review.migration.measure()
        with patch.object(review.migration,'measure',return_value={**actual,'old_source_preserved':False}):
            r=review.run_review()
        self.assertEqual(r['status'],'local_review_held')
        self.assertIn('historical_migration',r['remaining_blockers'])
        self.assertEqual(r['lanes'][1]['status'],'local_fixture_passed')
        self.assertEqual(r['rollback_readiness'],'held')

    def test_swapped_wrong_evidence_source_and_false_integrity_are_held(self):
        s=review.startup.measure()
        s['samples'][0]['existing']['fixture_integrity_observed']=False
        with patch.object(review.migration,'measure',return_value=review.restore.run_fixture_drill()),patch.object(review.startup,'measure',return_value=s):
            r=review.run_review()
        self.assertEqual([l['status'] for l in r['lanes'][:2]],['held','held'])
        f=review.restore.run_fixture_drill()
        with patch.object(review.restore,'run_fixture_drill',return_value={**f,'destination_integrity':'held'}):
            self.assertEqual(review.run_review()['lanes'][2]['status'],'held')

    def test_exception_redacted_and_independent_lanes_retained(self):
        with patch.object(review.migration,'measure',side_effect=ValueError('private-marker')):
            r=review.run_review()
        self.assertNotIn('private-marker',json.dumps(r))
        self.assertEqual(r['lanes'][0]['reason'],'fixture_observation_unavailable')
        self.assertEqual(r['lanes'][1]['status'],'local_fixture_passed')
        self.assertEqual(r['lanes'][2]['status'],'local_fixture_passed')

    def test_manual_cli_no_paths_or_operations(self):
        with patch.object(review,'run_review') as run,contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                review.main(['--target','anything'])
            run.assert_not_called()
        with contextlib.redirect_stdout(io.StringIO()) as sink:
            self.assertEqual(review.main([]),2)
        self.assertEqual(json.loads(sink.getvalue())['rollback_readiness'],'held')
