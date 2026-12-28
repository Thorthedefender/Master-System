"""CAP-291 synthetic payload-inventory regression tests."""
import copy
import unittest

from services.relational.msc_mirrored_payload_inventory import inventory_mirrored_payloads


class MirroredPayloadInventoryTests(unittest.TestCase):
    def placement(self, name, channel, **kwargs):
        row = dict(placement_id=name, channel_ref=channel,
                   source_ref="fixture-" + name, source_revision_id="v1",
                   evidence_unit_id="unit-" + name, source_tier="tier2",
                   declared_event_ref="event-a", payload_sha256="a" * 64)
        row.update(kwargs)
        return row

    def test_one_content_unit_across_multiple_placements(self):
        rows = [self.placement("a", "branch-a"),
                self.placement("b", "branch-b", source_tier="tier3"),
                self.placement("c", "branch-c")]
        original = copy.deepcopy(rows)
        result = inventory_mirrored_payloads(rows)
        self.assertEqual(result["content_unit_count"], 1)
        self.assertEqual(result["placement_count"], 3)
        self.assertEqual(len(result["content_units"][0]["placements"]), 3)
        self.assertEqual(result["content_units"][0]["placements"][1]["source_tier"], "tier3")
        self.assertEqual(rows, original)

    def test_same_payload_in_different_declared_events_not_collapsed(self):
        rows = [self.placement("a", "branch-a"),
                self.placement("b", "branch-b", declared_event_ref="event-b")]
        self.assertEqual(inventory_mirrored_payloads(rows)["content_unit_count"], 2)

    def test_distinct_payloads_not_collapsed(self):
        rows = [self.placement("a", "branch-a"),
                self.placement("b", "branch-b", payload_sha256="b" * 64)]
        self.assertEqual(inventory_mirrored_payloads(rows)["content_unit_count"], 2)

    def test_missing_or_invalid_grouping_is_unresolved(self):
        rows = [self.placement("a", "branch-a", declared_event_ref=None),
                self.placement("b", "branch-b", payload_sha256="invalid")]
        result = inventory_mirrored_payloads(rows)
        self.assertEqual(result["content_unit_count"], 0)
        self.assertEqual(len(result["unresolved_placements"]), 2)

    def test_reject_duplicate_or_missing_placement_identity(self):
        row = self.placement("a", "branch-a")
        with self.assertRaises(ValueError):
            inventory_mirrored_payloads([row, row])
        with self.assertRaises(ValueError):
            inventory_mirrored_payloads([dict(row, source_revision_id="")])

    def test_deterministic_inventory_has_no_state_authority(self):
        rows = [self.placement("b", "branch-b"),
                self.placement("a", "branch-a", text="synthetic")]
        result = inventory_mirrored_payloads(rows)
        self.assertEqual(result, inventory_mirrored_payloads(list(reversed(rows))))
        self.assertNotIn("text", result["content_units"][0]["placements"][0])
        for key in ("source_authenticity_verified", "independence_certified",
                    "relational_credit_authorized", "state_mutation_allowed"):
            self.assertFalse(result[key])


if __name__ == "__main__":
    unittest.main()
