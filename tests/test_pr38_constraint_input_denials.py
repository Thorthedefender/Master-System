import unittest
from services.fabric.msc_constraint_verification import check,parse

class ConstraintInputDenials(unittest.TestCase):
    def test_non_string_constraint_is_not_certified(self):
        for value in (None,{},True):
            self.assertIsNone(parse(value))
            with self.assertRaisesRegex(ValueError,"invalid_constraint_projection"):
                check([value],{})

    def test_malformed_projection_not_a_clear_review(self):
        for facts in (None,[],False):
            with self.assertRaisesRegex(ValueError,"invalid_constraint_projection"):
                check([],facts)

    def test_oversize_constraint_never_becomes_verified(self):
        spec='hard:{"fact":"value","op":"eq","value":"'+("a"*40000)+'"}'
        self.assertIsNone(parse(spec))
        self.assertTrue(check([spec],{"value":"a"*40000})["review_hold"])
