"""CAP-362: Cross-model equivalence mapping."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_crosswalk


class EngineeringCrosswalkTests(unittest.TestCase):
    def test_baseline_mapping(self):
        r = describe_engineering_crosswalk("durable_baseline")
        self.assertEqual(r["labels"]["house"], "foundation")
        self.assertEqual(r["status"], "CONCEPTUAL_LABELS_ONLY")

    def test_selection_and_enactment_separate(self):
        a = describe_engineering_crosswalk("selection")
        b = describe_engineering_crosswalk("enactment")
        self.assertEqual(a["labels"]["data_center"], "service authorized")
        self.assertEqual(b["labels"]["data_center"], "deployed service")
        self.assertNotEqual(a["labels"], b["labels"])

    def test_unknown_and_invalid(self):
        for value in (None, "", "other"):
            self.assertEqual(describe_engineering_crosswalk(value)["status"], "UNKNOWN_NO_DATA")
            self.assertEqual(describe_engineering_crosswalk(value)["labels"], {})
        with self.assertRaises(ValueError):
            describe_engineering_crosswalk([])

    def test_copy_isolation(self):
        a = describe_engineering_crosswalk("gate")
        a["labels"]["tank"] = "changed"
        self.assertEqual(describe_engineering_crosswalk("gate")["labels"]["tank"], "valve/cap")

    def test_no_authority(self):
        r = describe_engineering_crosswalk("enactment")
        for k in ("state_equivalence_verified", "state_conversion_performed", "personal_mapping_performed",
                  "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
