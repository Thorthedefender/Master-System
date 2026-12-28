import unittest
from test_pr37_rule_precedence import rule
from services.fabric.msc_rule_precedence import ordered_rules,receipt

class PrecedenceDenials(unittest.TestCase):
    def test_malformed_rule_record_rejected(self):
        for rules in ([None],[[]],[{"rule_id":" ","priority":1}]):
            with self.assertRaisesRegex(ValueError,"invalid_rule_precedence_identity"):
                ordered_rules(rules)

    def test_conflict_cannot_clear_hold_or_omit_proposal(self):
        trace=[{"rule_id":"r","round":1,"priority":1,"proposed":{"x":True}}]
        for contested,held in ((["x"],False),(["missing"],True),(["x"],1)):
            with self.assertRaisesRegex(ValueError,"invalid_rule_precedence_receipt"):
                receipt(trace,contested,held)

    def test_no_conflict_hold_is_preserved_without_winner(self):
        r=receipt([],[],True)
        self.assertTrue(r["all_derivations_held"])
        self.assertIsNone(r["automatic_winner"])
        self.assertFalse(r["priority_confers_authority"])
