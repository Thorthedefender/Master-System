"""PR37-496: exact closure register reconciliation and explicit 500-ID dispositions."""
import unittest
from unittest.mock import patch
import test_pr51_evidence_index as prior

INDEX = prior.INDEX

class DispositionIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = INDEX.read_docs()

    def repinned(self, raw):
        inputs = dict(self.inputs)
        inputs["TRANSACTION_CLOSURES.md"] = raw
        with patch.dict(INDEX.EVIDENCE_PINS, {"TRANSACTION_CLOSURES.md": INDEX.blob_sha(raw)}):
            return INDEX.build_index(inputs)

    def test_duplicate_closed_table_row_held_even_when_review_pin_matches(self):
        raw = self.inputs["TRANSACTION_CLOSURES.md"]
        line = next(x for x in raw.splitlines() if x.startswith(b"| PR37-004 |"))
        with self.assertRaises(ValueError):
            self.repinned(raw.replace(line, line+b"\n"+line, 1))

    def test_missing_table_row_held_even_if_id_appears_in_evidence_prose(self):
        raw = self.inputs["TRANSACTION_CLOSURES.md"]
        line = next(x for x in raw.splitlines() if x.startswith(b"| PR37-004 |"))
        self.assertIn(b"PR37-004", raw.replace(line, b"", 1))
        with self.assertRaises(ValueError):
            self.repinned(raw.replace(line, b"", 1))

    def test_unregistered_closure_row_held(self):
        raw = self.inputs["TRANSACTION_CLOSURES.md"]
        line = next(x for x in raw.splitlines() if x.startswith(b"| PR37-004 |"))
        with self.assertRaises(ValueError):
            self.repinned(raw.replace(line, line+b"\n"+line.replace(b"PR37-004",b"PR37-500"), 1))

    def test_partial_or_formally_verified_label_cannot_be_promoted(self):
        raw = self.inputs["TRANSACTION_CLOSURES.md"]
        for label in (b"PARTIAL", b"VERIFIED"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                self.repinned(raw.replace(b"LOCAL_ENGINEERING_CLOSED", label, 1))

    def test_every_id_has_explicit_disposition_and_no_formal_promotion(self):
        report = INDEX.build_index(self.inputs)
        rows = report["transactions"]
        self.assertEqual(sum(report["disposition_counts"].values()), 500)
        self.assertEqual(report["disposition_counts"]["LOCALLY_CLOSED_FORMAL_PENDING"], report["local_engineering_closed"])
        self.assertEqual(report["formal_verified"], 0)
        for id_, item in rows.items():
            with self.subTest(id=id_):
                disposition = item["disposition"]
                self.assertTrue(disposition["remaining_gate"])
                self.assertEqual(disposition["formal_acceptance"], "PENDING")
                self.assertEqual(disposition["original_inventory_blob_sha"], INDEX.INVENTORY_PIN)
                for ref in disposition["evidence"]:
                    self.assertEqual(ref["blob_sha"], INDEX.blob_sha(self.inputs[ref["report"]]))
        self.assertEqual(rows["PR37-500"]["disposition"]["state"], "OPEN_PENDING")
        self.assertEqual(rows["PR37-378"]["disposition"]["state"], "PARTIAL_PENDING")
        self.assertEqual(rows["PR37-004"]["disposition"]["state"], "LOCALLY_CLOSED_FORMAL_PENDING")
        self.assertEqual(rows["PR37-005"]["disposition"]["state"], "VALIDATION_PENDING")

    def test_missing_remaining_gate_cannot_become_local_closure(self):
        raw = self.inputs["TRANSACTION_CLOSURES.md"]
        line = next(x for x in raw.splitlines() if x.startswith(b"| PR37-004 |"))
        changed = line.rsplit(b"|", 2)[0] + b"| |"
        with self.assertRaises(ValueError):
            self.repinned(raw.replace(line, changed, 1))
