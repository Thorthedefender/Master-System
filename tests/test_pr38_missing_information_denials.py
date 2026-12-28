import unittest
from test_pr37_missing_information import receipt
from services.fabric.msc_missing_information import information_steps

class MissingInformationDenials(unittest.TestCase):
    def test_invalid_counts_and_claim_keys_held(self):
        for kwargs in ({"identity":-1},{"relationship":False},{"unsupported":[{}]},{"observations":[]}):
            with self.assertRaisesRegex(ValueError,"invalid_missing_information_projection"):
                receipt(**kwargs)

    def test_mutated_checklist_is_held(self):
        r=receipt(["world_evidence_stale"],{"value":1})
        for changed in ({**r,"checklist":[{**r["checklist"][0],"request":"unreviewed free text"}]},
                        {**r,"scope_expansion_allowed":True},
                        {**r,"prerequisites_unresolved":False}):
            with self.assertRaisesRegex(ValueError,"invalid_missing_information_receipt"):
                information_steps(changed)

    def test_valid_steps_remain_conditional(self):
        r=receipt(["memory_evidence_missing"],{"value":1})
        steps=information_steps(r)
        self.assertEqual(steps[0],r["checklist"][0]["request"])
        self.assertIn("Keep the result conditional",steps[-1])
        self.assertFalse(r["source_lookup_dispatched"])
