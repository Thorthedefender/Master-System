import unittest
from services.fabric.msc_reasoning_outcome import success

def fixture():
    return {'cycle':{'contradiction_graph':{'count':0},'evidence':{'multi_goal_context':{'conflicts':[]},'missing_information':{'prerequisites_unresolved':False},'abstention':{'candidate_review_permitted':True}}}}

class OutcomeReportDenials(unittest.TestCase):
    def test_invalid_conflict_count_held(self):
        for raw in (False,None,-1,'0'):
            c=fixture();c['cycle']['contradiction_graph']['count']=raw
            with self.subTest(kind=type(raw)),self.assertRaises(ValueError):
                success(c)
    def test_invalid_review_flag_held(self):
        for with_gap in (False,True):
            c=fixture();e=c['cycle']['evidence']
            e['missing_information']['prerequisites_unresolved']=with_gap
            e['abstention']['candidate_review_permitted']='true'
            with self.assertRaises(ValueError):
                success(c)
    def test_malformed_conflicts_held(self):
        c=fixture();c['cycle']['evidence']['multi_goal_context']['conflicts']=''
        with self.assertRaises(ValueError):
            success(c)
