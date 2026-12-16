"""GAP-001 bounded reconciliation; no fabricated project-wide denominator."""
import unittest
from services.migrations.msc_conversation_export_reconciliation import (
    reconcile_conversation_exports, MANIFEST_SCHEMA,
    assess_conversation_turn_order, TURN_MANIFEST_SCHEMA,
)


def row(key="a", **kw):
    return dict(conversation_id=key, title="title",
                created_at="2026-09-17T00:00:00+00:00",
                updated_at="2026-09-18T00:00:00+00:00", content_sha256="b"*64, **{}) | kw


def manifest(role, records=None, **kw):
    return dict(schema=MANIFEST_SCHEMA, role=role, project_id="p",
                source_ref="owner-local", source_sha256="a"*64,
                records=[row()] if records is None else records) | kw


def compare(left=None, right=None):
    return reconcile_conversation_exports(audit_manifest=left, export_manifest=right)


class ConversationReconciliationTests(unittest.TestCase):
    def test_absence_is_unknown_not_zero(self):
        item = compare()
        self.assertIsNone(item["raw_project_conversation_total"])
        self.assertIsNone(item["audit_supplied_count"])
        self.assertIsNone(item["comparison"])
        self.assertEqual(item["gap_status"], "OPEN_SOURCE_ACCESS_BLOCKER")

    def test_one_manifest_does_not_compare(self):
        item = compare(manifest("AUDIT_BASELINE"))
        self.assertEqual(item["audit_supplied_count"], 1)
        self.assertIsNone(item["comparison"])

    def test_equal_is_not_exhaustive(self):
        item = compare(manifest("AUDIT_BASELINE"), manifest("OWNER_SUPPLIED_EXPORT"))
        self.assertTrue(item["comparison"]["all_supplied_rows_match"])
        self.assertFalse(item["exhaustive_raw_chat_coverage_verified"])
        self.assertFalse(item["source_bytes_verified"])
        self.assertIsNone(item["raw_project_coverage_percent"])

    def test_new_and_missing_ids_are_not_deletion(self):
        item = compare(manifest("AUDIT_BASELINE", [row("a"), row("b")]),
                       manifest("OWNER_SUPPLIED_EXPORT", [row("a"), row("c")]))
        self.assertEqual(item["comparison"]["audit_only_ids"], ["b"])
        self.assertEqual(item["comparison"]["export_only_ids"], ["c"])
        self.assertFalse(item["comparison"]["missing_id_means_deleted"])

    def test_diff_fields(self):
        item = compare(manifest("AUDIT_BASELINE"),
                       manifest("OWNER_SUPPLIED_EXPORT", [row(title="changed", content_sha256="c"*64)]))
        self.assertEqual(item["comparison"]["shared_field_comparison"][0]["different_fields"],
                         ["title", "content_sha256"])

    def test_unknown_is_not_matching(self):
        item = compare(manifest("AUDIT_BASELINE", [row(content_sha256=None)]),
                       manifest("OWNER_SUPPLIED_EXPORT", [row(content_sha256=None)]))
        self.assertFalse(item["comparison"]["all_supplied_rows_match"])
        self.assertEqual(item["comparison"]["shared_field_comparison"][0]["unknown_fields"],
                         ["content_sha256"])

    def test_empty_manifests_not_coverage(self):
        item = compare(manifest("AUDIT_BASELINE", []), manifest("OWNER_SUPPLIED_EXPORT", []))
        self.assertFalse(item["comparison"]["all_supplied_rows_match"])
        self.assertIsNone(item["raw_project_conversation_total"])

    def test_duplicate_id_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE", [row(), row()]))

    def test_cross_project_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE"), manifest("OWNER_SUPPLIED_EXPORT", project_id="other"))

    def test_bad_hash_or_naive_time_rejected(self):
        for record in (row(content_sha256="not-a-hash"), row(created_at="2026-09-17T00:00:00")):
            with self.assertRaises(ValueError):
                compare(manifest("AUDIT_BASELINE", [record]))

    def test_raw_payload_not_accepted(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE", [row(raw_text="private text")]))

    def test_no_output_contains_title_or_source_content(self):
        item = compare(manifest("AUDIT_BASELINE", [row(title="private-original")]),
                       manifest("OWNER_SUPPLIED_EXPORT", [row(title="private-other")]))
        self.assertNotIn("private-original", str(item))
        self.assertNotIn("private-other", str(item))
        self.assertFalse(item["source_evidence_created"])
        self.assertFalse(item["source_state_mutated"])



def turn(key, state="ROOT", parent=None, stamp="2026-09-17T00:00:00+00:00"):
    return dict(turn_id=key, parent_state=state, parent_turn_id=parent, created_at=stamp)


def turn_manifest(*conversations):
    return dict(schema=TURN_MANIFEST_SCHEMA, project_id="p", source_ref="owner-local",
                source_sha256="a"*64, conversations=[
                    dict(conversation_id=key, turns=turns) for key, turns in conversations])


class ConversationTurnOrderingTests(unittest.TestCase):
    def test_gap017_missing_manifest_keeps_counts_unknown(self):
        report = assess_conversation_turn_order()
        self.assertIsNone(report["supplied_turn_count"])
        self.assertIsNone(report["raw_project_conversation_total"])
        self.assertIsNone(report["raw_project_coverage_percent"])

    def test_gap017_empty_available_surface_not_empty_project(self):
        report = assess_conversation_turn_order(manifest=turn_manifest())
        self.assertEqual(report["supplied_conversation_count"], 0)
        self.assertEqual(report["supplied_turn_count"], 0)
        self.assertIsNone(report["raw_project_turn_total"])
        self.assertFalse(report["complete_project_turn_order_verified"])

    def test_gap017_explicit_chain_not_global_completeness(self):
        report = assess_conversation_turn_order(manifest=turn_manifest(
            ("c", [turn("b", "LINKED", "a"), turn("a")])
        ))
        row = report["conversations"][0]
        self.assertTrue(row["supplied_graph_is_single_parent_chain"])
        self.assertEqual(row["explicit_local_parent_links"],
                         [{"parent_turn_id": "a", "child_turn_id": "b"}])
        self.assertFalse(row["original_conversation_complete_verified"])
        self.assertFalse(report["cross_conversation_total_order_established"])
        self.assertIsNone(report["raw_project_coverage_percent"])

    def test_gap017_missing_parent_and_unknown_are_distinct(self):
        report = assess_conversation_turn_order(manifest=turn_manifest(
            ("c", [turn("a", "UNKNOWN"), turn("b", "LINKED", "missing")])
        ))
        row = report["conversations"][0]
        self.assertEqual(row["unknown_parent_turn_ids"], ["a"])
        self.assertEqual(row["missing_parent_links"],
                         [{"turn_id": "b", "missing_parent_turn_id": "missing"}])
        self.assertFalse(row["supplied_graph_connected_to_one_declared_root"])

    def test_gap017_fork_not_linearized_by_timestamp(self):
        row = assess_conversation_turn_order(manifest=turn_manifest(
            ("c", [turn("a"), turn("b", "LINKED", "a"), turn("c", "LINKED", "a")])
        ))["conversations"][0]
        self.assertTrue(row["supplied_graph_connected_to_one_declared_root"])
        self.assertFalse(row["supplied_graph_is_single_parent_chain"])
        self.assertEqual(row["fork_parent_turn_ids"], ["a"])

    def test_gap017_cross_chat_ids_not_joined(self):
        report = assess_conversation_turn_order(manifest=turn_manifest(
            ("x", [turn("a")]), ("y", [turn("b", "LINKED", "a")])
        ))
        self.assertEqual(report["supplied_conversation_count"], 2)
        self.assertEqual(report["conversations"][1]["missing_parent_links"],
                         [{"turn_id": "b", "missing_parent_turn_id": "a"}])

    def test_gap017_clock_conflict_does_not_rewrite_parent(self):
        row = assess_conversation_turn_order(manifest=turn_manifest(
            ("c", [turn("a"), turn("b", "LINKED", "a", "2026-09-16T23:59:00Z"),
                   turn("c", "LINKED", "b", None)])
        ))["conversations"][0]
        self.assertEqual(row["child_timestamp_before_parent_turn_ids"], ["b"])
        self.assertEqual(row["turn_ids_without_timestamp"], ["c"])
        self.assertEqual(len(row["explicit_local_parent_links"]), 2)

    def test_gap017_equal_instants_not_ordering_evidence(self):
        row = assess_conversation_turn_order(manifest=turn_manifest(
            ("c", [turn("a"), turn("b", "LINKED", "a", "2026-09-16T19:00:00-05:00")])
        ))["conversations"][0]
        self.assertEqual(row["child_timestamp_equal_parent_turn_ids"], ["b"])

    def test_gap017_cycles_rejected(self):
        for turns in ([turn("a", "LINKED", "a")],
                      [turn("a", "LINKED", "b"), turn("b", "LINKED", "a")]):
            with self.subTest(turns=turns), self.assertRaisesRegex(ValueError, "cycle"):
                assess_conversation_turn_order(manifest=turn_manifest(("c", turns)))

    def test_gap017_duplicate_ids_rejected(self):
        for manifest in (turn_manifest(("c", [turn("a"), turn("a")])),
                         turn_manifest(("c", []), ("c", []))):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                assess_conversation_turn_order(manifest=manifest)

    def test_gap017_bad_metadata_and_raw_text_rejected(self):
        for record in (turn("a", "ROOT", "b"), turn("a", "LINKED"),
                       turn("a", stamp="2026-09-17T00:00:00"),
                       turn("a") | {"raw_text": "private"}):
            with self.assertRaises(ValueError):
                assess_conversation_turn_order(manifest=turn_manifest(("c", [record])))

    def test_gap017_locked_library_count_is_not_raw_chat_denominator(self):
        from services.migrations.msc_learning_thor_source_inventory import load_source_inventory_lock
        lock = load_source_inventory_lock()
        self.assertEqual(len(lock["records"]), 569)
        self.assertFalse(lock["completeness_boundary"]["raw_project_chat_enumeration_complete"])
        report = assess_conversation_turn_order(manifest=turn_manifest(("c", [turn("a")])))
        self.assertIsNone(report["raw_project_conversation_total"])
        self.assertFalse(report["raw_source_bytes_verified"])
        self.assertFalse(report["source_state_mutated"])


if __name__ == "__main__":
    unittest.main()
