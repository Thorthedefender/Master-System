import unittest
from services.fabric.msc_rule_revision_replay import compute,verify,digest
from test_pr37_rule_revision_replay import snapshot

class ReplaySnapshotDenials(unittest.TestCase):
    def test_snapshot_with_extra_or_missing_field_held(self):
        for modify in (lambda s:s.update(extra="unreviewed"),lambda s:s.pop("seed")):
            s=snapshot()
            modify(s)
            s["snapshot_sha256"]=digest({k:v for k,v in s.items() if k!="snapshot_sha256"})
            with self.assertRaisesRegex(ValueError,"rule_replay_snapshot_invalid"):
                compute(s)

    def test_invalid_snapshot_is_held_before_seed_or_cache_access(self):
        for logical in ({},{"rule_replay_snapshot":[]},{"rule_replay_snapshot":{"engine":"invalid"}}):
            with self.assertRaisesRegex(ValueError,"rule_replay_snapshot_invalid"):
                verify(logical,{"a":True})

    def test_snapshot_explains_no_authority(self):
        s=snapshot()
        r=verify({**compute(s),"rule_replay_snapshot":s},{"a":True})
        self.assertFalse(r["external_truth_verified"])
        self.assertFalse(r["grants_authority"])
