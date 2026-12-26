import unittest
from services.fabric.msc_numerical_verification import check,FIELD

def q(value,unit):
    return {"value":value,"unit":unit}

def run(spec,facts):
    return check({FIELD:[spec]},facts)

class NumericalVerificationTests(unittest.TestCase):
    def test_decimal_sum_exact(self):
        r=run({"operation":"sum","inputs":["a","b"],"target":"total"},{"a":q("0.1","USD"),"b":q("0.2","USD"),"total":q("0.3","USD")})
        self.assertFalse(r["review_hold"])

    def test_mixed_units_recompute_and_mismatch(self):
        spec={"operation":"sum","inputs":["a","b"],"target":"total"}
        facts={"a":q(1,"m"),"b":q(20,"cm"),"total":q(120,"cm")}
        self.assertFalse(run(spec,facts)["review_hold"])
        facts["total"]=q(121,"cm")
        r=run(spec,facts)
        self.assertEqual(r["invalidated_target_keys"],["total"])
        self.assertTrue(r["review_hold"])

    def test_exact_inch_conversion(self):
        r=run({"operation":"convert","inputs":["a"],"target":"b"},{"a":q(1,"in"),"b":q("2.54","cm")})
        self.assertFalse(r["review_hold"])

    def test_explicit_half_even_rounding(self):
        spec={"operation":"convert","inputs":["a"],"target":"b","round_places":2}
        facts={"a":q("1.005","USD"),"b":q("1.00","USD")}
        self.assertFalse(run(spec,facts)["review_hold"])
        facts["b"]=q("1.01","USD")
        self.assertTrue(run(spec,facts)["review_hold"])

    def test_incompatible_unknown_and_boolean_hold(self):
        spec={"operation":"sum","inputs":["a","b"],"target":"t"}
        for b in (q(1,"kg"),q(1,"EUR"),q(True,"USD"),q("NaN","USD"),None):
            self.assertTrue(run(spec,{"a":q(1,"USD"),"b":b,"t":q(2,"USD")})["review_hold"])

    def test_range_boundaries_and_inversion(self):
        spec={"operation":"range","target":"t","minimum":"lo","maximum":"hi"}
        facts={"t":q(100,"cm"),"lo":q(1,"m"),"hi":q(2,"m")}
        self.assertFalse(run(spec,facts)["review_hold"])
        facts["lo"]=q(3,"m")
        self.assertTrue(run(spec,facts)["review_hold"])

    def test_no_self_referential_total_or_implicit_check(self):
        self.assertTrue(run({"operation":"sum","inputs":["x"],"target":"x"},{"x":q(1,"m")})["review_hold"])
        self.assertFalse(check({}, {})["review_hold"])
        self.assertFalse(check({}, {})["all_numeric_claims_verified"])
