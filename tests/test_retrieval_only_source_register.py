"""GAP-005 retrieval-only logical provenance fixtures."""
import unittest
from services.migrations.msc_retrieval_only_source_register import (
    MANIFEST_SCHEMA, register_logical_sources,
)


def record(source_id="source-1", **kw):
    return dict(source_kind="PROJECT_KNOWLEDGE", source_namespace="project-index",
                logical_source_id=source_id, version_ref=None,
                citation_refs=["local-citation-1"], access_claim="RETRIEVAL_ONLY",
                raw_authorization_claim="UNKNOWN") | kw


def manifest(records=None, **kw):
    return dict(schema=MANIFEST_SCHEMA, project_id="project",
                source_ref="local-owner-capture",
                records=[record()] if records is None else records) | kw


def register(records=None):
    return register_logical_sources(manifest=manifest(records))


class RetrievalOnlySourceTests(unittest.TestCase):
    def test_missing_inventory(self):
        r = register_logical_sources()
        self.assertFalse(r["inventory_supplied"])
        self.assertIsNone(r["inventory"])
        self.assertIsNone(r["total_project_logical_source_count"])
        self.assertEqual(r["gap_status"], "OPEN_RETRIEVAL_ONLY_SOURCE_LIMITATION")

    def test_empty_inventory_not_completeness(self):
        r = register([])
        self.assertTrue(r["inventory_supplied"])
        self.assertEqual(r["inventory"]["supplied_logical_source_count"], 0)
        self.assertFalse(r["inventory_completeness_verified"])

    def test_retrieval_only_preserves_provenance(self):
        r = register([record(version_ref="v1", raw_authorization_claim="AUTHORIZED_CLAIM")])
        row = r["sources"][0]
        self.assertEqual(row["disposition"], "LOGICAL_PROVENANCE_ONLY")
        self.assertEqual(row["citation_refs"], ["local-citation-1"])
        self.assertEqual(row["logical_source_id"], "source-1")
        self.assertEqual(row["version_ref"], "v1")
        self.assertFalse(row["citation_verified"])
        self.assertFalse(row["materialization_permitted"])

    def test_connector_provenance_distinct(self):
        r = register([record(), record(source_kind="CONNECTOR_SYNCED")])
        self.assertEqual(len(r["sources"]), 2)
        self.assertEqual({x["source_kind"] for x in r["sources"]},
                         {"PROJECT_KNOWLEDGE", "CONNECTOR_SYNCED"})

    def test_namespace_distinct(self):
        self.assertEqual(len(register([record(), record(source_namespace="other")])["sources"]), 2)

    def test_authorized_raw_claim_only_review_candidate(self):
        r = register([record(access_claim="RAW_MATERIALIZABLE_CLAIM",
                             raw_authorization_claim="AUTHORIZED_CLAIM")])
        row = r["sources"][0]
        self.assertEqual(row["disposition"], "CANDIDATE_FOR_INDEPENDENT_RAW_ACCESS_REVIEW")
        for key in ("raw_authorization_verified", "raw_bytes_verified",
                    "materialization_permitted", "materialization_performed"):
            self.assertFalse(row[key])
        for key in ("raw_access_verified", "raw_authorization_verified",
                    "raw_materialization_performed", "byte_archival_parity_verified",
                    "native_ingest_performed"):
            self.assertFalse(r[key])

    def test_raw_claim_without_authorization(self):
        r = register([record(access_claim="RAW_MATERIALIZABLE_CLAIM")])
        self.assertEqual(r["sources"][0]["disposition"], "RAW_AUTHORIZATION_UNCONFIRMED")

    def test_denied_access(self):
        r = register([record(access_claim="RAW_MATERIALIZABLE_CLAIM",
                             raw_authorization_claim="NOT_AUTHORIZED")])
        self.assertEqual(r["sources"][0]["disposition"], "RAW_ACCESS_NOT_AUTHORIZED")

    def test_unavailable_claim(self):
        r = register([record(access_claim="UNAVAILABLE", citation_refs=[])])
        self.assertEqual(r["sources"][0]["disposition"], "RAW_ACCESS_UNAVAILABLE_CLAIM")

    def test_unknown_claim(self):
        r = register([record(access_claim="UNKNOWN", citation_refs=[])])
        self.assertEqual(r["sources"][0]["disposition"], "UNKNOWN_RAW_ACCESS")
        self.assertIsNone(r["sources"][0]["version_ref"])

    def test_retrieval_only_requires_citation(self):
        with self.assertRaises(ValueError):
            register([record(citation_refs=[])])

    def test_duplicate_logical_identity_rejected(self):
        with self.assertRaises(ValueError):
            register([record(), record(version_ref="v2")])

    def test_invalid_fields_and_raw_payload_rejected(self):
        for row in (record(raw_content="private"), record(access_claim="VERIFIED"),
                    record(raw_authorization_claim=True), record(source_kind="FILE"),
                    record(citation_refs=["x", "x"]), record(logical_source_id=" "),
                    record(citation_refs="x"), record(version_ref=2)):
            with self.subTest(row=row), self.assertRaises(ValueError):
                register([row])

    def test_invalid_inventory_rejected(self):
        for value in (manifest(project_id=""), manifest(records="bad"),
                      manifest(schema="unknown"), manifest(raw_content="private")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                register_logical_sources(manifest=value)

    def test_claim_hash_normalizes_record_and_citation_order(self):
        a = register([record("a", citation_refs=["c2", "c1"]), record("b")])
        b = register([record("b"), record("a", citation_refs=["c1", "c2"])])
        c = register([record("b"), record("a", citation_refs=["c1", "c3"])])
        self.assertEqual(a["inventory"]["manifest_claim_sha256"],
                         b["inventory"]["manifest_claim_sha256"])
        self.assertNotEqual(a["inventory"]["manifest_claim_sha256"],
                            c["inventory"]["manifest_claim_sha256"])
