import unittest
from services.fabric.msc_numerical_verification import check,number,Unverified,UNITS

class NumericInputDenials(unittest.TestCase):
    def test_invalid_projection_cannot_report_clear(self):
        for obs,facts in (([],{}),({},[]),(None,{}),({},False)):
            with self.assertRaisesRegex(ValueError,"invalid_numeric_projection"):
                check(obs,facts)

    def test_out_of_range_integer_is_static_unverified(self):
        for value in (10**25,10**5000):
            with self.assertRaisesRegex(Unverified,"invalid_decimal"):
                number(value)

    def test_unit_table_is_immutable(self):
        with self.assertRaises(TypeError):
            UNITS["m"]=("invalid",1)
