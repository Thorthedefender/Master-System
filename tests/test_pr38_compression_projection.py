import unittest
from test_pr37_compression_fidelity import golden
from services.fabric.msc_context_compression import source_projection,compress_context,verify_context,preview_reference

class ProjectionTests(unittest.TestCase):
    def test_snapshot_is_detached_and_fidelity_preserved(self):
        cycle=golden()
        bundle=compress_context(cycle)
        projection=source_projection(cycle)
        projection["memory_recall"]["items"][0]["source_ref"]="changed"
        projection["context_manifest"]["gaps"].clear()
        self.assertEqual(cycle["memory_recall"]["items"][0]["source_ref"],"source-7")
        self.assertEqual(cycle["context_manifest"]["gaps"],["revision_unverified"])
        self.assertEqual(verify_context(cycle,bundle),source_projection(cycle))

    def test_malformed_source_holds_expected_fields_and_references(self):
        for mutate in (lambda c:c.pop("uncertainty"),lambda c:c.update(runtime_context=[]),
                       lambda c:c.update(cycle_id=""),lambda c:c["runtime_context"].update(run_id=None),
                       lambda c:c["observations"].update(number=float("nan"))):
            cycle=golden()
            mutate(cycle)
            with self.assertRaisesRegex(ValueError,"compression_source_invalid"):
                compress_context(cycle)

    def test_preview_rejects_unknown_lane_or_missing_reference(self):
        for record,cycle_id,lane in (({"entity_id":"w"},"cycle-1","unknown"),
                ({},"cycle-1","memory"),({"entity_id":"w"},"","world"),
                ({"memory_id":["m"]},"cycle-1","memory")):
            with self.assertRaisesRegex(ValueError,"compression_preview_invalid"):
                preview_reference(record,cycle_id,lane)
        self.assertEqual(preview_reference({"entity_id":"w"},"cycle-1","world")["reference"],"w")
