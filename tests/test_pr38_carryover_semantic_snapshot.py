import unittest
from services.fabric.msc_semantic_selection import Selector

class SemanticSnapshotTests(unittest.TestCase):
    def record(self,ref):
        return {"memory_id":ref,"subject":"synthetic","content":"fixture rollback deployment","tags":[]}
    def test_source_mutation_after_offer_never_changes_selected_projection(self):
        original=self.record("a");selector=Selector("rollback deployment")
        selector.offer(original)
        original["tags"].append("private")
        original["content"]="changed synthetic content"
        selected,receipt=selector.finish(10)
        self.assertEqual(selected[0][1]["tags"],[])
        self.assertEqual(selected[0][1]["content"],"fixture rollback deployment")
        self.assertFalse(receipt["source_grants_verified"])
        selected[0][1]["tags"].append("changed")
        self.assertEqual(selector.finish(10)[0][0][1]["tags"],[])
    def test_repeated_finish_does_not_accumulate_rejections(self):
        selector=Selector("rollback deployment")
        for ref in ("a","b"):selector.offer(self.record(ref))
        self.assertEqual(selector.finish(10),selector.finish(10))
        self.assertEqual(selector.finish(10)[1]["rejected"],{"duplicate_content":1})
    def test_invalid_page_bound_and_nested_scope_denial(self):
        selector=Selector("rollback deployment")
        record=self.record("foreign")
        record["metadata"]={"project_id":"fixture-other"}
        selector.offer(record)
        self.assertEqual(selector.finish(1)[0],[])
        with self.assertRaises(ValueError):selector.finish(False)
