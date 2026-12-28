import unittest
from services.fabric.msc_constraint_verification import check,parse

class ConstraintVerificationTests(unittest.TestCase):
    def test_candidate_self_certification_cannot_override_limit(self):
        r=check(['hard:{"fact":"cost","op":"lte","value":100}'],{"cost":101,"constraints_satisfied":True})
        self.assertEqual(r["checks"][0]["status"],"violated")
        self.assertTrue(r["review_hold"])

    def test_exact_boundary(self):
        r=check(['hard:{"fact":"cost","op":"lte","value":100}'],{"cost":100})
        self.assertFalse(r["review_hold"])
        self.assertFalse(r["plan_constraint_satisfaction_verified"])

    def test_missing_and_incompatible_hold(self):
        for facts in ({},{"cost":"99"},{"cost":True}):
            self.assertTrue(check(['hard:{"fact":"cost","op":"lte","value":100}'],facts)["review_hold"])

    def test_free_text_not_certified(self):
        self.assertTrue(check(["Do not bypass owner approval"],{})["review_hold"])

    def test_self_attestation_and_duplicate_fields_rejected(self):
        for text in ('hard:{"fact":"constraints_satisfied","op":"eq","value":true}',
                     'hard:{"fact":"cost","fact":"other","op":"eq","value":true}'):
            self.assertIsNone(parse(text))
            self.assertTrue(check([text],{"constraints_satisfied":True})["review_hold"])

    def test_every_constraint_checked(self):
        r=check(['hard:{"fact":"cost","op":"lte","value":100}','hard:{"fact":"count","op":"gte","value":2}'],{"cost":100,"count":1})
        self.assertEqual([x["status"] for x in r["checks"]],["satisfied_in_projection","violated"])
        self.assertTrue(r["review_hold"])
