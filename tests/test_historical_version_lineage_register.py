"""GAP-008 historical reference and unknown-definition fixtures."""
import unittest

from services.migrations.msc_historical_version_lineage_register import (
    MANIFEST_SCHEMA, register_historical_version_lineage,
)


def version(v="v1", **kw):
    return dict(family_id="family", version_id=v, lineage_refs=["local-lineage"],
                definition_claim="ABSENT", definition_ref=None,
                definition_sha256_claim=None) | kw


def edge(older="v1", successor="v2", **kw):
    return dict(family_id="family", older_version_id=older,
                successor_version_id=successor, source_refs=["local-edge"]) | kw


def manifest(versions=None, edges=None, **kw):
    return dict(schema=MANIFEST_SCHEMA, project_id="project", source_ref="local-capture",
                versions=[version()] if versions is None else versions,
                supersession_claims=[] if edges is None else edges) | kw


def register(versions=None, edges=None):
    return register_historical_version_lineage(manifest=manifest(versions, edges))


class HistoricalVersionLineageTests(unittest.TestCase):
    def test_no_inventory(self):
        r = register_historical_version_lineage()
        self.assertFalse(r["inventory_supplied"])
        self.assertIsNone(r["historical_version_count"])
        self.assertEqual(r["gap_status"], "OPEN_HISTORICAL_DEFINITION_LIMITATION")

    def test_empty_inventory_not_complete(self):
        r = register([], [])
        self.assertTrue(r["inventory_supplied"])
        self.assertEqual(r["inventory"]["supplied_version_count"], 0)
        self.assertFalse(r["lineage_completeness_verified"])

    def test_absent_definition_preserved_as_unknown(self):
        row = register()["versions"][0]
        self.assertEqual(row["version_id"], "v1")
        self.assertEqual(row["lineage_refs"], ["local-lineage"])
        self.assertEqual(row["historical_definition_status"], "UNKNOWN")
        self.assertEqual(row["historical_behavior_status"], "UNKNOWN")

    def test_partial_claim_not_reconstructed(self):
        row = register([version(definition_claim="PARTIAL_CLAIM",
                                definition_ref="local-fragment")])["versions"][0]
        self.assertEqual(row["definition_claim"], "PARTIAL_CLAIM")
        self.assertFalse(row["definition_completeness_verified"])
        self.assertEqual(row["historical_definition_status"], "UNKNOWN")

    def test_complete_claim_not_verified(self):
        r = register([version(definition_claim="COMPLETE_CLAIM", definition_ref="local-copy",
                              definition_sha256_claim="a"*64)])
        row = r["versions"][0]
        self.assertFalse(row["definition_bytes_verified"])
        self.assertEqual(row["historical_behavior_status"], "UNKNOWN")
        for key in ("historical_definition_parity_verified", "historical_behavior_parity_verified",
                    "current_head_resolved", "current_head_promoted",
                    "definition_reconstructed", "native_ingest_performed"):
            self.assertFalse(r[key])

    def test_missing_endpoint_preserved(self):
        r = register(edges=[edge()])
        self.assertEqual(r["inventory"]["supplied_version_count"], 1)
        self.assertEqual([v["version_id"] for v in r["versions"]], ["v1", "v2"])
        self.assertEqual(r["versions"][1]["definition_claim"], "UNKNOWN")
        self.assertEqual(r["supersession_claims"][0]["missing_version_record_ids"], ["v2"])

    def test_both_missing_endpoints_preserved(self):
        r = register([], [edge()])
        self.assertEqual(len(r["versions"]), 2)
        self.assertEqual(r["supersession_claims"][0]["missing_version_record_ids"], ["v1", "v2"])

    def test_known_endpoints_not_verified_edge(self):
        r = register([version(), version("v2")], [edge()])
        self.assertEqual(r["supersession_claims"][0]["missing_version_record_ids"], [])
        self.assertFalse(r["supersession_claims"][0]["supersession_verified"])

    def test_family_identity_separate(self):
        r = register([version(), version(family_id="other")], [edge(family_id="other")])
        self.assertEqual(len(r["versions"]), 3)
        self.assertEqual(r["supersession_claims"][0]["missing_version_record_ids"], ["v2"])

    def test_no_numeric_order_inference(self):
        r = register([version("v1"), version("v9")])
        self.assertEqual(r["supersession_claims"], [])
        self.assertFalse(r["current_head_resolved"])

    def test_conflicting_cycle_claims_not_resolved(self):
        r = register([], [edge(), edge("v2", "v1")])
        self.assertEqual(len(r["supersession_claims"]), 2)
        self.assertFalse(r["lineage_consistency_verified"])
        self.assertFalse(r["current_head_promoted"])

    def test_duplicate_versions_rejected(self):
        with self.assertRaises(ValueError):
            register([version(), version(definition_claim="UNKNOWN")])

    def test_duplicate_and_self_edges_rejected(self):
        for edges in ([edge(), edge()], [edge("v1", "v1")]):
            with self.assertRaises(ValueError):
                register(edges=edges)

    def test_invalid_version_claims_rejected(self):
        for v in (version(definition_claim="VERIFIED"), version(lineage_refs=[]),
                  version(definition_ref="unexpected"),
                  version(definition_claim="PARTIAL_CLAIM"),
                  version(definition_claim="COMPLETE_CLAIM", definition_ref="local",
                          definition_sha256_claim="invalid"),
                  version(raw_definition="private")):
            with self.subTest(v=v), self.assertRaises(ValueError):
                register([v])

    def test_invalid_manifest_or_edge_rejected(self):
        for m in (manifest(schema="unknown"), manifest(project_id=""),
                  manifest(edges=[edge(source_refs=[])]),
                  manifest(edges=[edge(successor_version_id="")])):
            with self.subTest(m=m), self.assertRaises(ValueError):
                register_historical_version_lineage(manifest=m)

    def test_canonical_claim_hash_normalizes_order(self):
        a = register([version("v1", lineage_refs=["b", "a"]), version("v2")], [edge()])
        b = register([version("v2"), version("v1", lineage_refs=["a", "b"])], [edge()])
        c = register([version("v2"), version("v1", lineage_refs=["a", "c"])], [edge()])
        self.assertEqual(a["inventory"]["manifest_claim_sha256"],
                         b["inventory"]["manifest_claim_sha256"])
        self.assertNotEqual(a["inventory"]["manifest_claim_sha256"],
                            c["inventory"]["manifest_claim_sha256"])
