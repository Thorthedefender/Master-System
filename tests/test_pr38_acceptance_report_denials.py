import hashlib
from unittest.mock import patch
import unittest
from test_pr37_reasoning_acceptance import corpus
from services.fabric import msc_reasoning_acceptance as a
from services.fabric.msc_context_budget import canonical

class AcceptanceReportDenials(unittest.TestCase):
    def test_current_fixture_fail_cannot_be_hidden_by_saved_reports(self):
        c=corpus();digest=hashlib.sha256(canonical(c)).hexdigest()
        r={'schema':a.SCHEMA,'corpus_sha256':digest,'coverage_complete':True,'repeats':a.REPEATS,
           'rows':[{'id':v['id'],'category':v['category'],'expected_hold':v['expected_hold'],'outcome':'hold' if v['expected_hold'] else 'review','median_ms':1,'max_ms':2} for v in c['cases']]}
        with patch.object(a,'evaluate',return_value={'coverage_complete':True,'all_passed':False,'corpus_sha256':digest}):
            result=a.compare(c,r,r)
        self.assertFalse(result['synthetic_gate_passed'])
        self.assertFalse(result['current_fixture_checks_passed'])
        self.assertFalse(result['deployment_authorized'])
        self.assertFalse(result['grants_authority'])
