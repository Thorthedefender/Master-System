"""Synthetic CAP-283 offline chronology regression fixtures."""
import copy
import unittest

from services.relational.msc_cross_branch_chronology import build_cross_branch_chronology


class CrossBranchChronologyTests(unittest.TestCase):
    cutoff = "2026-01-01T15:00:00Z"

    def event(self, name, branch, time, **overrides):
        row = dict(event_id=name, chat_branch=branch, event_time=time,
                   available_to_engine_at="2026-01-01T14:00:00Z",
                   source_ref="fixture", source_revision_id="v1",
                   evidence_unit_id="unit-" + name, source_tier="tier2",
                   timing_exact=True)
        row.update(overrides)
        return row

    def build(self, rows):
        return build_cross_branch_chronology(rows, knowledge_cutoff=self.cutoff)

    def test_merge_by_actual_instant_across_offsets_and_branches(self):
        rows = [self.event("b", "group", "2026-01-01T08:20:00-05:00"),
                self.event("a", "direct", "2026-01-01T13:10:00Z"),
                self.event("c", "other", "2026-01-01T13:20:00Z")]
        original = copy.deepcopy(rows)
        result = self.build(rows)
        self.assertEqual([[n["event_id"] for n in g["events"]]
                          for g in result["groups"]], [["a"], ["b", "c"]])
        self.assertEqual(result["edges"], [
            {"from_group": 0, "to_group": 1,
             "kind": "strict_temporal_precedence_only"}])
        self.assertEqual(rows, original)
        self.assertEqual(result["groups"][1]["events"][0]["source_tier"], "tier2")
        self.assertEqual(result, self.build(list(reversed(rows))))

    def test_uncertain_time_is_not_ordered(self):
        rows = [self.event("a", "direct", "2026-01-01T13:00:00"),
                self.event("b", "group", "2026-01-01T13:00:00Z", timing_exact=False),
                self.event("c", "group", None)]
        result = self.build(rows)
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["edges"], [])
        self.assertEqual(len(result["unresolved_events"]), 3)

    def test_knowledge_cutoff_excludes_late_unknown_and_future(self):
        rows = [self.event("a", "group", "2026-01-01T13:00:00Z",
                           available_to_engine_at="2026-01-01T16:00:00Z"),
                self.event("b", "group", "2026-01-01T13:00:00Z",
                           available_to_engine_at=None),
                self.event("c", "direct", "2026-01-01T16:00:00Z")]
        result = self.build(rows)
        self.assertEqual(result["excluded_count"], 3)
        self.assertEqual(result["groups"], [])

    def test_no_authority_or_content(self):
        result = self.build([self.event("a", "direct", "2026-01-01T13:00:00Z",
                                       text="synthetic", formal_reply="another")])
        node = result["groups"][0]["events"][0]
        self.assertNotIn("text", node)
        self.assertNotIn("formal_reply", node)
        self.assertFalse(result["state_mutation_allowed"])
        self.assertFalse(result["interpretation_authority"])
        self.assertEqual(result["coverage"], "supplied_manifest_only")

    def test_identity_and_cutoff_required(self):
        row = self.event("a", "group", "2026-01-01T13:00:00Z")
        with self.assertRaises(ValueError):
            self.build([row, row])
        with self.assertRaises(ValueError):
            self.build([dict(row, chat_branch="")])
        with self.assertRaises(ValueError):
            build_cross_branch_chronology([row], knowledge_cutoff="2026-01-01")


if __name__ == "__main__":
    unittest.main()
