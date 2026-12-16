import sqlite3
import unittest
from services.fabric.msc_evidence_lineage import group_evidence,native_lineage
from services.fabric.msc_reasoning_uncertainty import initial_support

def record(i,source="original",content=None):
    return {"memory_id":str(i),"source_kind":"ingest_artifact","source_ref":source,
            "content":content or ("copy "+str(i)),"confidence":.9,"retrieval_score":.9}

class LineageTests(unittest.TestCase):
    def test_ten_derivatives_one_family(self):
        items=[record(i) for i in range(10)]
        r=initial_support({"items":items},{},0)
        self.assertEqual(r["evidence_lineage"]["observed_family_count"],1)
        self.assertEqual(r["evidence_lineage"]["known_duplicate_records"],9)
        self.assertEqual(r["independent_authenticated_sources"],0)
        self.assertEqual(r["initial_planning_score_ceiling"],initial_support({"items":items[:1]},{},0)["initial_planning_score_ceiling"])

    def test_exact_cross_lane_copy_and_transitive_bridge(self):
        items=[record(1,"a","same"),record(2,"a","bridge"),record(3,"b","bridge")]
        r=group_evidence({"items":items},{"associations":[{"memory_id":"x","content":"same"}]})
        self.assertEqual(r["observed_family_count"],1)
        self.assertEqual(r["known_duplicate_records"],3)

    def test_distinct_or_unknown_never_independent(self):
        r=group_evidence({"items":[record(1,"a"),record(2,"b")]},{"associations":[{}]})
        self.assertEqual(r["observed_family_count"],3)
        self.assertEqual(r["corroboration_credit"],0)
        self.assertTrue(r["unlinked_families_may_share_origin"])

    def test_native_consolidation_ancestry_and_scoped_parent(self):
        with sqlite3.connect(":memory:") as con:
            con.row_factory=sqlite3.Row
            con.execute("CREATE TABLE memories(memory_id,source_kind,source_ref,content,person_ref,session_ref,status)")
            con.execute("CREATE TABLE consolidation_runs(result_memory_id,source_ids_json)")
            con.executemany("INSERT INTO memories VALUES(?,?,?,?,?,?,?)",[
                ("1","ingest_artifact","original","first",None,None,"active"),
                ("2","ingest_artifact","secret","private","person",None,"active")])
            con.execute("INSERT INTO consolidation_runs VALUES(?,?)",("3",'["1","2"]'))
            derivative={**record(3),"source_kind":"consolidation","source_ref":"deterministic"}
            derivative["native_lineage"]=native_lineage(con,derivative)
            self.assertIn("ancestor_unavailable",derivative["native_lineage"]["gaps"])
            self.assertEqual(group_evidence({"items":[record(1),derivative]}, {})["observed_family_count"],1)
            self.assertNotIn("secret",str(derivative["native_lineage"]))

    def test_cycle_and_malformed_parent_list_are_held(self):
        with sqlite3.connect(":memory:") as con:
            con.row_factory=sqlite3.Row
            con.execute("CREATE TABLE memories(memory_id,source_kind,source_ref,content,person_ref,session_ref,status)")
            con.execute("CREATE TABLE consolidation_runs(result_memory_id,source_ids_json)")
            con.execute("INSERT INTO memories VALUES(?,?,?,?,?,?,?)",("1","consolidation","mode","copy",None,None,"active"))
            con.execute("INSERT INTO consolidation_runs VALUES(?,?)",("1",'["1","2"]'))
            item={**record(1),"source_kind":"consolidation"}
            self.assertIn("lineage_cycle",native_lineage(con,item)["gaps"])
            con.execute("UPDATE consolidation_runs SET source_ids_json='null'")
            self.assertIn("malformed_consolidation",native_lineage(con,item)["gaps"])
