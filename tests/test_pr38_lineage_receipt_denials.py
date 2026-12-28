import sqlite3
import unittest
from services.fabric.msc_evidence_lineage import group_evidence,native_lineage
from test_pr37_evidence_lineage import record

class LineageReceiptDenials(unittest.TestCase):
    def test_unbound_lineage_cannot_erase_missing_native_evidence(self):
        item=record(1)
        item["native_lineage"]={"schema":"MSC-NATIVE-LINEAGE-1.0","keys":[],
                                "gaps":[],"declared_only":True}
        result=group_evidence({"items":[item]}, {})
        self.assertIn("native_lineage_unavailable",result["families"][0]["lineage_gaps"])
        self.assertEqual(result["corroboration_credit"],0)

    def test_bound_native_receipt_retains_declared_gaps(self):
        with sqlite3.connect(":memory:") as con:
            item=record(2)
            item["native_lineage"]=native_lineage(con,item)
            r=group_evidence({"items":[item]}, {})
            self.assertEqual(r["families"][0]["lineage_gaps"],[])
            item["native_lineage"]["keys"].append(item["native_lineage"]["keys"][0])
            self.assertIn("native_lineage_unavailable",group_evidence({"items":[item]}, {})["families"][0]["lineage_gaps"])

    def test_scoped_root_held_before_ancestor_read(self):
        with sqlite3.connect(":memory:") as con:
            item={**record(3),"source_kind":"consolidation","person_ref":"fixture-only"}
            receipt=native_lineage(con,item)
            self.assertEqual(receipt["keys"],[])
            self.assertIn("root_scope_excluded",receipt["gaps"])
            result=group_evidence({"items":[record(1),item]}, {})
            self.assertEqual(result["observed_family_count"],2)
            self.assertTrue(any("root_scope_excluded" in family["lineage_gaps"] for family in result["families"]))
            self.assertEqual(result["corroboration_credit"],0)
