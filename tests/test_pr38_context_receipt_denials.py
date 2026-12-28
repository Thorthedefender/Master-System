import unittest
from copy import deepcopy
from test_pr37_long_context_preservation import fixture
from services.fabric.msc_long_context_preservation import check

class ContextReceiptDenials(unittest.TestCase):
    def test_boolean_optional_count_denied(self):
        c=fixture()
        # Choose a count of zero or one to test Python equality with Boolean.
        selected=c['context_budget']['selected']
        lane=next(k for k,v in selected.items() if v in (0,1))
        selected[lane]=bool(selected[lane])
        c['context_manifest']['context_budget']=deepcopy(c['context_budget'])
        with self.assertRaises(ValueError):
            check(c)
    def test_manifest_nested_type_mismatch_denied(self):
        c=fixture()
        b=deepcopy(c['context_budget'])
        lane=next(k for k,v in b['selected'].items() if v in (0,1))
        b['selected'][lane]=bool(b['selected'][lane])
        c['context_manifest']['context_budget']=b
        with self.assertRaises(ValueError):
            check(c)
    def test_incorrect_mandatory_container_denied(self):
        c=fixture()
        c['constraints']=None
        with self.assertRaises(ValueError):
            check(c)
