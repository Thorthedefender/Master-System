import unittest

from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    PERSONAL_MORPHOLOGY_PRIOR_ERROR, personal_morphology_prior_provenance,
    require_offline_ui_telemetry,
)


class PersonalMorphologyPriorExclusionTests(unittest.TestCase):
    def test_declared_personal_prior_is_recognized(self):
        for label in ("personal_message_morphology_prior", "message_morphology_intensity_prior"):
            self.assertTrue(personal_morphology_prior_provenance(label))
            with self.assertRaisesRegex(ValueError, PERSONAL_MORPHOLOGY_PRIOR_ERROR):
                require_offline_ui_telemetry(label)

    def test_explicit_schema_is_blocked(self):
        payload = {"metadata": {"schema": "MSC-PERSONAL-MORPHOLOGY-PRIOR-1.0"}}
        self.assertTrue(personal_morphology_prior_provenance(provenance=payload))
        with self.assertRaisesRegex(ValueError, PERSONAL_MORPHOLOGY_PRIOR_ERROR):
            require_offline_ui_telemetry(provenance=payload)

    def test_generic_decoder_refuses_declared_prior(self):
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, PERSONAL_MORPHOLOGY_PRIOR_ERROR):
                fn({"personal_message_morphology_prior": {}})

    def test_nested_provenance_is_blocked(self):
        for key in ("metadata", "coverage", "source_cursor", "decoder", "source_policy"):
            with self.subTest(key=key), self.assertRaisesRegex(
                    ValueError, PERSONAL_MORPHOLOGY_PRIOR_ERROR):
                require_offline_ui_telemetry(provenance={
                    key: {"telemetry_kind": "message_morphology_intensity_prior"}})

    def test_ordinary_text_and_unrelated_descriptive_morphology_not_matched(self):
        for value in ({"text": "personal message morphology prior"},
                      {"telemetry_kind": "historical_wall_morphology"},
                      {"metadata": {"message_length": 12}}):
            self.assertFalse(personal_morphology_prior_provenance(provenance=value))


if __name__ == "__main__":
    unittest.main()
