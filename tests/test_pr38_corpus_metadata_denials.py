import unittest
from unittest.mock import patch
from test_pr37_reasoning_regression_corpus import fixture
from services.fabric import msc_reasoning_regression_corpus as c

class CorpusMetadataDenials(unittest.TestCase):
    def test_malformed_revision_rejected_before_case(self):
        data=fixture()
        data['revision']='private unstructured marker'
        with patch.object(c,'run_case',side_effect=AssertionError('unexpected case')) as run:
            with self.assertRaises(ValueError):
                c.evaluate(data)
            run.assert_not_called()
    def test_late_duplicate_preflight_denial(self):
        data=fixture()
        data['cases'].append(data['cases'][0])
        with patch.object(c,'run_case') as run:
            with self.assertRaises(ValueError):
                c.evaluate(data)
            run.assert_not_called()
    def test_late_invalid_category_preflight_denial(self):
        data=fixture()
        data['cases'][-1]['category']='unknown'
        with patch.object(c,'run_case') as run:
            with self.assertRaises(ValueError):
                c.evaluate(data)
            run.assert_not_called()
