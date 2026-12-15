"""Synthetic regression coverage for CAP-281; no person-specific calibration."""
import unittest

from services.relational.msc_interaction_decoder import decode_domain_response


class IntensityPolarityInvariantTests(unittest.TestCase):
    @staticmethod
    def decode(valence=None, content=None, dyadic=None):
        return decode_domain_response(
            response_occurred=None,
            semantic_valence=valence,
            content_intensity=content,
            dyadic_intensity=dyadic,
            directedness=None,
            reciprocity_level=None,
            target_class=None,
            gate_effect=None,
        )

    def test_intensity_does_not_supply_missing_polarity(self):
        for intensity in (None, 0.0, 0.5, 1.0):
            with self.subTest(intensity=intensity):
                result = self.decode(content=intensity, dyadic=intensity)
                self.assertIsNone(result["semantic_valence"])

    def test_same_intensity_preserves_distinct_explicit_polarities(self):
        for valence in (-1.0, 0.0, 1.0):
            with self.subTest(valence=valence):
                result = self.decode(valence=valence, content=0.8, dyadic=0.2)
                self.assertEqual(result["semantic_valence"], valence)
                self.assertEqual(result["content_intensity"], 0.8)
                self.assertEqual(result["dyadic_intensity"], 0.2)

    def test_polarity_does_not_supply_missing_intensity(self):
        for valence in (-1.0, 0.0, 1.0):
            result = self.decode(valence=valence)
            self.assertIsNone(result["content_intensity"])
            self.assertIsNone(result["dyadic_intensity"])

    def test_intensity_does_not_infer_authority(self):
        result = self.decode(content=1.0, dyadic=1.0)
        self.assertIsNone(result["gate_effect"])
        self.assertIsNone(result["response_occurred"])
        for key in ("consent_inferred", "partner_selection_inferred",
                    "enactment_inferred"):
            self.assertFalse(result[key])

    def test_separate_numeric_ranges(self):
        for kwargs in ({"valence": 1.1}, {"valence": -1.1},
                       {"content": -0.1}, {"content": 1.1},
                       {"dyadic": -0.1}, {"dyadic": 1.1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.decode(**kwargs)


if __name__ == "__main__":
    unittest.main()
