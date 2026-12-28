import unittest
from unittest.mock import patch
from services.fabric import msc_private_reasoning_telemetry as t

class TelemetryClockDenials(unittest.TestCase):
    def setUp(self):
        with t._LOCK:t._SAMPLES.clear()
    def tearDown(self):
        with t._LOCK:t._SAMPLES.clear()
    def test_nonfinite_clock_never_masks_original_error(self):
        with patch.object(t.time,'monotonic',side_effect=[0,1,float('nan'),3]):
            with self.assertRaisesRegex(RuntimeError,'fixture fault'):
                with t.measure('core'):
                    t.stage_started('context')
                    raise RuntimeError('fixture fault')
            self.assertEqual(t.summary()['lanes']['core']['samples'],0)
    def test_backward_clock_sample_not_reported(self):
        with patch.object(t.time,'monotonic',side_effect=[2,3,1,4]):
            with t.measure('core'):
                t.stage_started('context')
            self.assertEqual(t.summary()['lanes']['core']['samples'],0)
    def test_invalid_start_discarded(self):
        with patch.object(t.time,'monotonic',side_effect=[float('inf'),1,2,3]):
            with t.measure('core'):
                t.stage_started('context')
            self.assertEqual(t.summary()['lanes']['core']['samples'],0)
