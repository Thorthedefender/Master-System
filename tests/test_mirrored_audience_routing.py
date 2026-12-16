"""CAP-292: synthetic audience-routing and exclusivity boundary tests."""
import copy
import unittest

from services.relational.msc_mirrored_payload_inventory import inventory_mirrored_payloads


class AudienceRoutingTests(unittest.TestCase):
    def placement(self, name, scope=None, **kwargs):
        row = dict(placement_id=name, channel_ref="branch-" + name,
                   source_ref="fixture-" + name, source_revision_id="v1",
                   evidence_unit_id="unit-" + name, source_tier="tier2",
                   declared_event_ref="event-a", payload_sha256="a" * 64,
                   declared_audience_scope=scope)
        row.update(kwargs)
        return row

    def routing(self, rows):
        return inventory_mirrored_payloads(rows)["content_units"][0]["audience_routing"]

    def assert_no_exclusivity(self, routing):
        for key in ("exclusive_distribution_established",
                    "special_disclosure_established", "recipient_exposure_established",
                    "intent_inferred", "relational_credit_authorized"):
            self.assertFalse(routing[key])
        self.assertEqual(routing["scope"], "supplied_placements_only")

    def test_public_and_restricted_mirror_is_one_content_unit(self):
        rows = [self.placement("a", "public"), self.placement("b", "restricted")]
        before = copy.deepcopy(rows)
        result = inventory_mirrored_payloads(rows)
        self.assertEqual(result["content_unit_count"], 1)
        unit = result["content_units"][0]
        self.assertEqual(unit["audience_routing"]["status"],
                         "public_and_restricted_placements_declared")
        self.assert_no_exclusivity(unit["audience_routing"])
        self.assertEqual(rows, before)

    def test_restricted_only_does_not_prove_exclusivity(self):
        routing = self.routing([self.placement("a", "restricted")])
        self.assertEqual(routing["status"],
                         "restricted_placement_declared_other_coverage_unresolved")
        self.assert_no_exclusivity(routing)

    def test_public_only_does_not_prove_complete_distribution(self):
        routing = self.routing([self.placement("a", "public")])
        self.assertEqual(routing["status"],
                         "public_placement_declared_other_coverage_unresolved")
        self.assert_no_exclusivity(routing)

    def test_missing_and_invalid_scopes_remain_unknown(self):
        rows = [self.placement("a"), self.placement("b", ["restricted"])]
        result = inventory_mirrored_payloads(rows)["content_units"][0]
        self.assertEqual(result["audience_routing"]["status"], "audience_scope_unresolved")
        self.assertTrue(all(row["declared_audience_scope"] == "unknown"
                            for row in result["placements"]))

    def test_separate_events_do_not_share_routing(self):
        result = inventory_mirrored_payloads([
            self.placement("a", "public"),
            self.placement("b", "restricted", declared_event_ref="event-b")])
        self.assertEqual(result["content_unit_count"], 2)
        for unit in result["content_units"]:
            self.assertNotEqual(unit["audience_routing"]["status"],
                                "public_and_restricted_placements_declared")

    def test_unsupported_claims_are_not_propagated(self):
        routing = self.routing([self.placement("a", "restricted",
                              exclusive_distribution_established=True,
                              special_disclosure_established=True)])
        self.assert_no_exclusivity(routing)


if __name__ == "__main__":
    unittest.main()
