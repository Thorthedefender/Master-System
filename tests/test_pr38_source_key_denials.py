import unittest
from services.fabric import msc_source_withdrawal as w

class NoRead:
    def execute(self,*args):
        raise AssertionError('invalid metadata must be denied before query')

class SourceKeyDenials(unittest.TestCase):
    def test_invalid_lookup_digest_held_before_read(self):
        for raw in ('',None,'x'*64,'A'*64):
            with self.subTest(kind=type(raw)),self.assertRaises(ValueError):
                w.load(NoRead(),raw)
    def test_invalid_key_collection_held_before_read(self):
        valid=w.key('memory','fixture')
        for raw in (None,'abc',[valid,'bad'],[valid,None]):
            with self.subTest(kind=type(raw)),self.assertRaises(ValueError):
                w.require_keys(NoRead(),raw)
    def test_empty_collection_no_read(self):
        w.require_keys(NoRead(),[])
