"""GAP-020 synthetic reference claims, not actual recovered project history."""
import unittest

from services.migrations.msc_abandoned_branch_recovery_register import (
    MANIFEST_SCHEMA, register_abandoned_branch_recovery,
)


def claim(key="c", **overrides):
    return dict(claim_id=key, family_id="family", branch_id="branch",
                branch_kind="EXPERIMENT", claim_type="EXISTENCE_REFERENCE",
                source_ref="local-reference", source_sha256="a"*64, value=None) | overrides


def manifest(*rows):
    return dict(schema=MANIFEST_SCHEMA, project_id="project", capture_ref="local-capture",
                capture_sha256="b"*64, claims=list(rows))


def register(*rows):
    return register_abandoned_branch_recovery(manifest=manifest(*rows))


class AbandonedBranchRecoveryTests(unittest.TestCase):
    def test_missing_manifest_is_unknown(self):
        report = register_abandoned_branch_recovery()
        self.assertIsNone(report["supplied_branch_count"])
        self.assertIsNone(report["historical_branch_total"])

    def test_empty_manifest_not_no_historical_branches(self):
        report = register()
        self.assertEqual(report["supplied_branch_count"], 0)
        self.assertIsNone(report["historical_branch_total"])
        self.assertFalse(report["lineage_completeness_verified"])

    def test_reference_without_artifact_does_not_infer_abandonment(self):
        report = register(claim())
        row = report["branches"][0]
        self.assertEqual(row["artifact_reference_status"], "NO_ARTIFACT_REFERENCE_SUPPLIED")
        self.assertEqual(row["historical_lifecycle_status"], "UNKNOWN")
        self.assertFalse(row["existence_verified"])
        self.assertFalse(report["missing_artifact_proves_nonexistence"])
        self.assertFalse(report["missing_artifact_proves_abandonment"])

    def test_explicit_abandonment_is_unverified_claim_not_reactivation(self):
        report = register(claim(claim_type="LIFECYCLE_DECLARATION", value="ABANDONED"))
        row = report["branches"][0]
        self.assertEqual(row["lifecycle_claims"], ["ABANDONED"])
        self.assertFalse(row["lifecycle_verified"])
        self.assertFalse(row["eligible_for_automatic_reactivation"])
        for field in ("branch_reactivated", "runtime_registration_performed",
                      "definition_reconstructed", "current_head_resolved", "source_state_mutated"):
            self.assertFalse(report[field])

    def test_active_and_abandoned_claims_not_resolved_by_order(self):
        report = register(claim("a", claim_type="LIFECYCLE_DECLARATION", value="ACTIVE"),
                          claim("b", claim_type="LIFECYCLE_DECLARATION", value="ABANDONED"))
        row = report["branches"][0]
        self.assertEqual(row["lifecycle_claims"], ["ABANDONED", "ACTIVE"])
        self.assertTrue(row["lifecycle_claims_differ"])
        self.assertEqual(row["historical_lifecycle_status"], "UNKNOWN")

    def test_artifact_reference_not_definition_or_verified_bytes(self):
        row = register(claim(claim_type="ARTIFACT_REFERENCE",
                             value={"artifact_ref":"local", "artifact_sha256":None}))["branches"][0]
        self.assertEqual(row["artifact_reference_status"], "REFERENCE_SUPPLIED_UNVERIFIED")
        self.assertEqual(row["historical_definition_status"], "UNKNOWN")

    def test_conflicting_artifact_digest_claims_preserved(self):
        rows = [claim(str(i), claim_type="ARTIFACT_REFERENCE",
                      value={"artifact_ref":"local", "artifact_sha256":h*64})
                for i,h in enumerate(("a","b"))]
        self.assertEqual(register(*rows)["branches"][0]["artifact_digest_conflict_refs"], ["local"])

    def test_missing_parent_is_reference_not_synthetic_branch(self):
        report = register(claim(claim_type="PARENT_REFERENCE", value="unknown-parent"))
        self.assertEqual(report["supplied_branch_count"], 1)
        self.assertEqual(report["unresolved_parent_references"], [{
            "family_id":"family", "branch_id":"branch", "referenced_parent_id":"unknown-parent",
            "source_claim_ids":["c"]}])
        self.assertFalse(report["branches"][0]["parent_lineage_verified"])

    def test_branch_scope_not_joined_across_families(self):
        report = register(claim("a", claim_type="PARENT_REFERENCE", value="parent"),
                          claim("b", family_id="other", branch_id="parent"))
        self.assertEqual(report["supplied_branch_count"], 2)
        self.assertEqual(len(report["unresolved_parent_references"]), 1)

    def test_differing_parent_and_kind_claims_remain_visible(self):
        row = register(claim("a", claim_type="PARENT_REFERENCE", value="p1"),
                       claim("b", branch_kind="ARCHITECTURE_BRANCH",
                             claim_type="PARENT_REFERENCE", value="p2"))["branches"][0]
        self.assertTrue(row["branch_kind_claims_differ"])
        self.assertTrue(row["parent_claims_differ"])
        self.assertFalse(row["parent_lineage_verified"])

    def test_self_parent_duplicate_claim_id_and_bad_digest_rejected(self):
        for rows in ([claim(claim_type="PARENT_REFERENCE", value="branch")],
                     [claim(),claim()], [claim(source_sha256="bad")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                register(*rows)

    def test_raw_definition_and_fabricated_lifecycle_not_accepted(self):
        for row in (claim(raw_text="private"), claim(value="definition"),
                    claim(claim_type="LIFECYCLE_DECLARATION", value="INFERRED_ABANDONED")):
            with self.subTest(row=row), self.assertRaises(ValueError):
                register(row)

    def test_canonical_hash_independent_of_claim_order(self):
        a,b = claim("a"), claim("b")
        first,second = register(a,b), register(b,a)
        self.assertEqual(first, second)
        self.assertIsNone(first["historical_branch_coverage_percent"])
        self.assertFalse(first["source_bytes_verified"])


if __name__ == "__main__":
    unittest.main()
