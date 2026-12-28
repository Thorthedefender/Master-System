"""Validate documentation reconciliation without importing any MSC runtime."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "pr51_evidence_index", Path(__file__).resolve().parents[1] / "scripts/pr51_evidence_index.py"
)
INDEX = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INDEX)


class EvidenceIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = INDEX.read_docs()

    def modify(self, file, old, new):
        inputs = dict(self.inputs)
        raw = inputs[file]
        self.assertIn(old, raw)
        inputs[file] = raw.replace(old, new, 1)
        return inputs

    def assert_rejected(self, inputs):
        with self.assertRaises((ValueError, KeyError)):
            INDEX.build_index(inputs)

    def test_all_frozen_ids_and_statuses_remain_intact(self):
        report = INDEX.build_index(self.inputs)
        self.assertEqual(list(report["transactions"]), [f"PR37-{i:03d}" for i in range(1, 501)])
        self.assertEqual(report["original_status_counts"], INDEX.STATUSES)
        self.assertEqual(report["follow_up_evidence_counts"], {
            INDEX.PARTIAL: 14, INDEX.BOUNDED: 28, "NO_INDEXED_BATCH_EVIDENCE": 456,
            "RELATED_PRESENTATION_REPAIR": 1, "PARTIAL_IMPLEMENTATION_REPAIR": 1,
        })

    def test_shared_methods_not_double_counted(self):
        report = INDEX.build_index(self.inputs)
        self.assertEqual(report["distinct_selected_fixture_methods"], 126)
        self.assertEqual(report["batches"]["01"]["distinct_selected_methods"], 77)
        self.assertEqual(report["batches"]["02"]["distinct_selected_methods"], 49)
        for one, other in (("PR37-010", "PR37-032"), ("PR37-032", "PR37-010")):
            e = report["transactions"][one]["follow_up_evidence"]
            self.assertEqual(e["shared_methods_with"], other)
            self.assertEqual(e["selected_methods"], 6)

    def test_related_repairs_not_fixture_completion_or_formal_promotion(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        self.assertEqual(rows["PR37-479"]["original_status"], "OPEN")
        self.assertEqual(rows["PR37-479"]["follow_up_evidence"]["evidence_state"], "PARTIAL_IMPLEMENTATION_REPAIR")
        self.assertEqual(rows["PR37-449"]["original_status"], "OPEN")
        self.assertEqual(rows["PR37-449"]["follow_up_evidence"]["evidence_state"], "RELATED_PRESENTATION_REPAIR")
        self.assertNotIn("selected_methods", rows["PR37-479"]["follow_up_evidence"])
        self.assertEqual(rows["PR37-185"]["follow_up_evidence"]["evidence_state"], "NO_INDEXED_BATCH_EVIDENCE")

    def test_source_pins_deduplicated_without_claiming_runtime_validation(self):
        report = INDEX.build_index(self.inputs)
        self.assertEqual(report["unique_declared_source_pins"], 91)
        self.assertEqual(report["batches"]["01"]["declared_source_pins"], 53)
        self.assertEqual(report["batches"]["02"]["declared_source_pins"], 91)
        self.assertIn("no tests rerun", report["note"])

    def test_local_closures_remain_separate_from_formal_acceptance_and_original_status(self):
        report = INDEX.build_index(self.inputs)
        self.assertEqual(report["local_engineering_closed"], 85)
        self.assertEqual(report["local_engineering_not_closed"], 415)
        self.assertEqual(report["additional_distinct_closure_checks"], 439)
        self.assertEqual(report["formal_verified"], 0)
        for id_ in ("PR37-004", "PR37-006", "PR37-009", "PR37-011", "PR37-016", "PR37-017", "PR37-019", "PR37-020", "PR37-021", "PR37-022", "PR37-023", "PR37-024", "PR37-025", "PR37-026", "PR37-031", "PR37-033", "PR37-034", "PR37-036", "PR37-038", "PR37-041"):
            row = report["transactions"][id_]
            self.assertEqual(row["original_status"], "IMPLEMENTED_VALIDATION_PENDING")
            self.assertEqual(row["local_engineering_status"], INDEX.CLOSED)
            self.assertEqual(row["closure"]["formal_acceptance"], "PENDING")
        self.assertEqual(report["transactions"]["PR37-035"]["local_engineering_status"], INDEX.CLOSED)

    def test_calendar_original_open_locally_closed_without_formal_promotion(self):
        from unittest.mock import patch
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-286"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],12)
        with patch.dict(INDEX.STANDALONE_OPEN_CLOSURES,{},clear=True):
            self.assert_rejected(self.inputs)

    def test_contention_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-373"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],7)

    def test_measured_index_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-457"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],3)

    def test_connection_management_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-460"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_diagnostic_redaction_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-392"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],6)

    def test_query_profile_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-456"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],3)

    def test_local_evidence_label_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-393"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)

    def test_benchmark_reproducibility_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-489"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_fixture_restore_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-386"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)
        self.assertEqual(row["functional_integration"]["status"],"MANUAL_LOCAL_COMMAND_COMPLETE")

    def test_audit_integrity_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-439"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],6)

    def test_snapshot_pagination_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-459"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],6)

    def test_event_volume_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-454"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)

    def test_resource_retention_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-464"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_allocation_profile_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-463"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_backup_input_budget_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-430"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_calendar_queue_baseline_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-455"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_archive_data_only_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-432"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_historical_migration_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-493"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_backup_path_boundary_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-431"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_common_baseline_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-451"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_streaming_archive_staging_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-466"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_native_disk_admission_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-374"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],6)

    def test_control_center_load_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-478"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_disk_threshold_witness_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-467"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)

    def test_dashboard_source_coverage_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-276"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_dashboard_polling_prior_repair_preserved_and_local_closure_independent(self):
        from unittest.mock import patch
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-479"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],"PARTIAL_IMPLEMENTATION_REPAIR")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],6)
        with patch.dict(INDEX.COMPLETED_REPAIR_CLOSURES,{},clear=True):
            self.assert_rejected(self.inputs)

    def test_topology_cache_capacity_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-462"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)

    def test_owner_review_overview_original_open_locally_closed_without_formal_promotion(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-292"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_health_contract_closure_keeps_host_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-353"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],6)

    def test_startup_timing_fixture_closure_keeps_host_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-483"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)

    def test_lifecycle_journal_and_coordinator_have_distinct_new_evidence(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-032"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],INDEX.PARTIAL)
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)
        self.assertEqual(report["transactions"]["PR37-010"]["closure"]["new_selected_methods"],6)
        self.assertEqual(report["transactions"]["PR37-010"]["closure"]["formal_acceptance"],"PENDING")
        with patch.dict(INDEX.COMPLETED_ORIGINAL_PARTIAL_CLOSURES,{},clear=True):
            self.assert_rejected(self.inputs)

    def test_manual_fault_taxonomy_closure_keeps_host_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-351"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],3)

    def test_native_observation_freshness_closure_keeps_host_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-012"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],INDEX.PARTIAL)
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)

    def test_local_fault_owner_scope_closure_keeps_host_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-352"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],3)

    def test_capacity_envelope_closure_keeps_host_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-487"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)

    def test_fixture_rollback_readiness_closure_keeps_write_and_host_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-399"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_operational_coverage_closure_keeps_actual_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-045"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_fault_impact_review_closure_keeps_actual_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-357"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_startup_corruption_sample_closure_keeps_host_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-371"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],3)

    def test_fixture_pin_closure_keeps_actual_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-391"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],4)

    def test_recovery_tabletop_closure_keeps_actual_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-387"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],5)

    def test_configuration_recovery_closure_keeps_host_acceptance_pending(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-381"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["closure"]["new_selected_methods"],3)

    def test_rollout_closure_counts_and_separate_standalone_evidence(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        for id_, new, old in (("PR37-023", 3, 2), ("PR37-024", 5, 0)):
            c = rows[id_]["closure"]
            self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (new, old))
            self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_13.md")
        self.assertEqual(rows["PR37-024"]["follow_up_evidence"]["evidence_state"], "NO_INDEXED_BATCH_EVIDENCE")
        self.assertEqual(rows["PR37-024"]["local_engineering_status"], INDEX.CLOSED)

    def test_unapproved_standalone_closure_rejected(self):
        from unittest.mock import patch
        with patch.dict(INDEX.STANDALONE_LOCAL_CLOSURES, {}, clear=True):
            self.assert_rejected(self.inputs)

    def test_changed_rollout_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_13.md", b"PR37-024", b"PR37-999"))

    def test_export_closure_counts_and_adjacent_partial_ids(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        c = rows["PR37-036"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (6, 6))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_14.md")
        self.assertEqual(rows["PR37-035"]["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(rows["PR37-037"]["local_engineering_status"],INDEX.CLOSED)

    def test_changed_export_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_14.md", b"PR37-036", b"PR37-999"))

    def test_preview_closure_counts_and_corruption_gap(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        c = rows["PR37-038"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (6, 5))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_15.md")
        self.assertEqual(rows["PR37-037"]["local_engineering_status"], INDEX.CLOSED)

    def test_changed_reconstruction_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_15.md", b"PR37-038", b"PR37-999"))

    def test_environment_closure_counts_and_not_host_acceptance(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        c = rows["PR37-041"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (6, 5))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_16.md")
        self.assertIn("OS isolation",c["scope_and_remaining_gate"])
        self.assertEqual(c["formal_acceptance"],"PENDING")

    def test_changed_environment_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_16.md", b"PR37-041", b"PR37-999"))

    def test_lifecycle_invariant_claim_not_live_lifecycle_acceptance(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        c = rows["PR37-033"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (5, 6))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_17.md")
        self.assertEqual(rows["PR37-010"]["local_engineering_status"], INDEX.CLOSED)
        self.assertEqual(rows["PR37-010"]["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(rows["PR37-032"]["closure"]["report"],"TRANSACTION_CLOSURES.md")
        self.assertEqual(rows["PR37-032"]["closure"]["formal_acceptance"],"PENDING")

    def test_changed_lifecycle_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_17.md", b"PR37-033", b"PR37-999"))

    def test_subscription_metadata_closure_counts_not_external_acceptance(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        for id_, old in (("PR37-019", 3), ("PR37-020", 2)):
            c = rows[id_]["closure"]
            self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (4, old))
            self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_18.md")
            self.assertEqual(c["formal_acceptance"],"PENDING")

    def test_changed_subscription_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_18.md", b"PR37-019", b"PR37-999"))

    def test_supplemental_partial_does_not_promote_or_double_count(self):
        report = INDEX.build_index(self.inputs)
        self.assertEqual(report["additional_distinct_partial_checks"],40)
        self.assertEqual(report["local_engineering_closed"],85)
        for id_, new, old in (("PR37-035",2,2),("PR37-037",3,4)):
            row=report["transactions"][id_]
            self.assertEqual(row["follow_up_evidence"]["evidence_state"],INDEX.PARTIAL)
            self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
            self.assertEqual((row["supplemental_partial"]["new_selected_methods"],
                              row["supplemental_partial"]["previous_methods_rerun"]),(new,old))
            self.assertEqual(row["closure"]["new_selected_methods"],4 if id_=="PR37-035" else 6)

    def test_integrity_partial_preserved_after_local_closure(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-372"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],"NO_INDEXED_BATCH_EVIDENCE")
        self.assertEqual(row["supplemental_partial"]["new_selected_methods"],5)
        self.assertEqual(row["supplemental_partial"]["previous_methods_rerun"],0)
        self.assertEqual(row["closure"]["new_selected_methods"],6)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")

    def test_backup_byte_review_partial_preserved_after_local_closure(self):
        row = INDEX.build_index(self.inputs)["transactions"]["PR37-385"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["supplemental_partial"]["new_selected_methods"],10)
        self.assertEqual(row["supplemental_partial"]["previous_methods_rerun"],0)
        self.assertEqual(row["closure"]["new_selected_methods"],5)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")

    def test_migration_preflight_partial_preserved_after_local_closure(self):
        row = INDEX.build_index(self.inputs)["transactions"]["PR37-382"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["supplemental_partial"]["new_selected_methods"],8)
        self.assertEqual(row["supplemental_partial"]["previous_methods_rerun"],0)
        self.assertEqual(row["closure"]["new_selected_methods"],4)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")

    def test_topology_display_partial_preserved_after_local_closure_without_formal_promotion(self):
        row = INDEX.build_index(self.inputs)["transactions"]["PR37-039"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],INDEX.PARTIAL)
        self.assertEqual(row["supplemental_partial"]["new_selected_methods"],12)
        self.assertEqual(row["supplemental_partial"]["previous_methods_rerun"],0)
        self.assertEqual(row["closure"]["new_selected_methods"],7)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")

    def test_functional_command_shared_evidence_counted_once(self):
        report=INDEX.build_index(self.inputs)
        self.assertEqual(report["functional_integration_distinct_new_checks"],250)
        self.assertEqual(report["additional_distinct_partial_checks"],40)
        for id_ in ("PR37-382","PR37-385"):
            row=report["transactions"][id_]
            self.assertEqual(row["original_status"],"OPEN")
            self.assertEqual(row["functional_integration"]["status"],"MANUAL_LOCAL_COMMAND_COMPLETE")
            self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)

    def test_learning_evidence_quality_view_remains_partial_without_scoped_receipts(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-346"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"READ_ONLY_EVIDENCE_QUALITY_VIEW_PARTIAL")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertIn("effect/error-band receipts",row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)

    def test_recovery_measurement_remains_partial_without_owner_objectives(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-358"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"SYNTHETIC_RECOVERY_MEASUREMENT_PARTIAL")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertIn("owner-reviewed",row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)

    def test_technical_graph_presentation_does_not_promote_native_scope(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-264"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"READ_ONLY_TECHNICAL_GRAPH_PRESENTATION_PARTIAL")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertIn("independently scoped",row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_subsystem_matrix_declarations_do_not_promote_acceptance(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-300"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"MANUAL_SUBSYSTEM_ACCEPTANCE_MATRIX_PARTIAL")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertIn("independently authenticated",row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_run_summary_reconciliation_does_not_promote_receipt_acceptance(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-189"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"READ_ONLY_RUN_SUMMARY_RECONCILIATION_PARTIAL")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertIn("durable receipt evidence", row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_identity_presentation_minimization_does_not_promote_authority(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-436"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"ENROLLMENT_PRESENTATION_MINIMIZATION_PARTIAL")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertIn("purpose-bound", row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_manual_incident_history_does_not_promote_native_acceptance(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-356"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"MANUAL_DURABLE_INCIDENT_HISTORY_PARTIAL")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertIn("independently verified postcondition", row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_manual_occurrence_review_does_not_promote_incident_acceptance(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-355"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"MANUAL_DECLARED_OCCURRENCE_REVIEW_PARTIAL")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertEqual(report["local_engineering_closed"],85)

    def test_private_telemetry_retention_closure_is_not_runtime_proof(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-099"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],5)
        self.assertEqual(row["closure"]["previous_methods_rerun"],0)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertIn("classifier",row["closure"]["scope_and_remaining_gate"])

    def test_unavailable_interface_metadata_closure_does_not_promote_runtime(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-042"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],INDEX.BOUNDED)
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],5)
        self.assertEqual(row["closure"]["previous_methods_rerun"],4)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertIn("actual Lab runtime",row["closure"]["scope_and_remaining_gate"])

    def test_integration_map_closure_is_source_only_not_invocation_proof(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-046"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],INDEX.PARTIAL)
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],6)
        self.assertEqual(row["closure"]["previous_methods_rerun"],0)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertIn("actual adapter invocation",row["closure"]["scope_and_remaining_gate"])

    def test_compatibility_boundary_closure_does_not_promote_cross_version_or_host(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-008"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],6)
        self.assertEqual(row["closure"]["previous_methods_rerun"],23)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(report["transactions"]["PR37-040"]["local_engineering_status"],"NOT_CLOSED_IN_PR51")

    def test_component_contract_catalog_closure_preserves_native_acceptance_gate(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-027"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],5)
        self.assertEqual(row["closure"]["previous_methods_rerun"],21)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["disposition"]["state"],"LOCALLY_CLOSED_FORMAL_PENDING")

    def test_lifecycle_admission_closure_is_independent_of_shared_fixture(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-010"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],INDEX.PARTIAL)
        self.assertEqual(row["follow_up_evidence"]["shared_methods_with"],"PR37-032")
        self.assertEqual(row["closure"]["new_selected_methods"],6)
        self.assertEqual(row["closure"]["previous_methods_rerun"],27)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["disposition"]["state"],"LOCALLY_CLOSED_FORMAL_PENDING")

    def test_capability_catalog_closure_is_non_authorizing_local_evidence(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-007"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],7)
        self.assertEqual(row["closure"]["previous_methods_rerun"],19)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["disposition"]["state"],"LOCALLY_CLOSED_FORMAL_PENDING")

    def test_architecture_matrix_local_closure_is_not_release_acceptance(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-050"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],6)
        self.assertEqual(row["closure"]["previous_methods_rerun"],14)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")
        self.assertEqual(row["disposition"]["state"],"LOCALLY_CLOSED_FORMAL_PENDING")

    def test_config_postcondition_partial_preserves_revalidated_closures(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-367"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["disposition"]["state"],"PARTIAL_PENDING")
        self.assertEqual(row["functional_integration"]["status"],"CONFIG_LOCAL_POSTCONDITION_PARTIAL")
        for id_ in ("PR37-024","PR37-381"):
            self.assertEqual(report["transactions"][id_]["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(report["formal_verified"],0)

    def test_deployment_awareness_index_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-282"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"LOCAL_READ_ONLY_PROJECTION_COMPLETE")

    def test_migration_restart_matrix_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-383"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"LOCAL_INTERRUPTION_MATRIX_PARTIAL")

    def test_clock_arithmetic_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-015"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"LOCAL_CLOCK_ARITHMETIC_PARTIAL")

    def test_static_gate_local_closure_not_formal(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-492"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["functional_integration"]["status"],"LOCAL_STATIC_GATE_COMPLETE")
        self.assertEqual(row["closure"]["new_selected_methods"],2)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")

    def test_expanded_static_inventory_historical_partial_preserved(self):
        manifest = json.loads(self.inputs["STATIC_INVENTORY_02238e3.json"])
        evidence = json.loads(self.inputs["STATIC_INVENTORY_02238e3_EVIDENCE.json"])
        self.assertEqual(len(manifest),1840)
        self.assertEqual(len({row[0].casefold() for row in manifest}),1840)
        self.assertEqual(evidence["local_counts"],{"passed":1611,"held":229,"failed":0})
        self.assertEqual(evidence["combined_passed"],1615)
        self.assertEqual(evidence["combined_held"],225)
        self.assertFalse(evidence["selected_source_executed"])
        self.assertFalse(evidence["formal_verified"])
        pins = {row[0]:row[1] for row in manifest}
        local_held = {row["path"]:row["blob"] for row in evidence["local_held_or_failed"]}
        for row in evidence["hosted_syntax_only"]["passed"]:
            self.assertEqual(pins[row["path"]], row["blob"])
            self.assertEqual(local_held[row["path"]], row["blob"])
        self.assertEqual(len(evidence["hosted_syntax_only"]["passed"]),4)
        report=INDEX.build_index(self.inputs)
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["transactions"]["PR37-492"]["local_engineering_status"],INDEX.CLOSED)

    def test_complete_static_manifest_and_selected_gate_not_formal(self):
        manifest=json.loads(self.inputs["STATIC_INVENTORY_318c1c2.json"])
        ev=json.loads(self.inputs["STATIC_INVENTORY_318c1c2_EVIDENCE.json"])
        self.assertEqual(len(manifest),1842)
        self.assertEqual(len({row[0].casefold() for row in manifest}),1842)
        self.assertEqual(ev["local_counts"],{"passed":1842,"held":0,"failed":0})
        self.assertEqual(ev["selected_contract_gate"]["counts"],{"passed":22,"held":0,"failed":0})
        self.assertEqual(ev["selected_contract_gate"]["canonical_routes"],31)
        self.assertEqual(ev["selected_contract_gate"]["original_transactions"],500)
        self.assertFalse(ev["selected_source_executed"])
        self.assertFalse(ev["formal_verified"])
        self.assertFalse(ev["runtime_acceptance"])
        report=INDEX.build_index(self.inputs)
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_migration_requested_scope_local_closure_not_formal(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-281"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],7)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")

    def test_bounded_calendar_batch_local_closure_not_formal(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-458"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["closure"]["new_selected_methods"],10)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")

    def test_owner_manifest_local_closure_not_process_acceptance(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-001"]
        self.assertEqual(row["original_status"],"IMPLEMENTED_VALIDATION_PENDING")
        self.assertEqual(row["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],INDEX.PARTIAL)
        self.assertEqual(row["closure"]["new_selected_methods"],6)
        self.assertEqual(row["closure"]["formal_acceptance"],"PENDING")

    def test_calendar_atomic_projection_partial_preserves_revalidated_batch_closure(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-378"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"CALENDAR_ATOMIC_PROJECTION_PARTIAL")
        self.assertEqual(report["transactions"]["PR37-458"]["local_engineering_status"],INDEX.CLOSED)
        self.assertEqual(report["local_engineering_closed"],85)

    def test_lifecycle_escalation_review_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-368"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"LIFECYCLE_ESCALATION_REVIEW_PARTIAL")

    def test_audit_accountability_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-449"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["follow_up_evidence"]["evidence_state"],"RELATED_PRESENTATION_REPAIR")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"AUDIT_ACCOUNTABILITY_METADATA_PARTIAL")

    def test_manual_retention_preview_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-442"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"MANUAL_RETENTION_METADATA_PREVIEW_PARTIAL")

    def test_calendar_audit_read_boundary_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-440"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"CALENDAR_AUDIT_READ_BOUNDARY_PARTIAL")

    def test_manual_export_review_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-441"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"MANUAL_EXPORT_REVIEW_PARTIAL")

    def test_calendar_batch_capacity_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-278"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"CALENDAR_BATCH_CAPACITY_PARTIAL")

    def test_lifecycle_fault_correlation_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-354"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"LIFECYCLE_FAULT_CORRELATION_PARTIAL")

    def test_manual_cli_redaction_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-428"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"MANUAL_DIAGNOSTIC_ARGUMENT_REDACTION_PARTIAL")

    def test_sync_metadata_preview_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-290"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"LOCAL_SYNC_METADATA_PREVIEW_PARTIAL")

    def test_calendar_threshold_review_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-488"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"CALENDAR_REGRESSION_THRESHOLD_PARTIAL")

    def test_calendar_source_scope_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-285"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"CALENDAR_SOURCE_SCOPE_PARTIAL")

    def test_recovery_fixture_view_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-388"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"NATIVE_RECOVERY_FIXTURE_VIEW_PARTIAL")

    def test_dependency_source_review_partial_not_closed(self):
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-446"]
        self.assertEqual(row["original_status"],"OPEN")
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"HASH_LOCKED_DEPENDENCY_PROMOTION_PARTIAL")

    def test_changed_functional_integration_evidence_rejected(self):
        self.assert_rejected(self.modify("FUNCTIONAL_DELIVERABLE_BATCH_30.md", b"PR37-382", b"PR37-999"))

    def test_changed_topology_display_evidence_rejected(self):
        self.assert_rejected(self.modify("PARTIAL_EVIDENCE_BATCH_29.md", b"PR37-039", b"PR37-999"))

    def test_changed_migration_preflight_evidence_rejected(self):
        self.assert_rejected(self.modify("PARTIAL_EVIDENCE_BATCH_28.md", b"PR37-382", b"PR37-999"))

    def test_changed_backup_byte_evidence_rejected(self):
        self.assert_rejected(self.modify("PARTIAL_EVIDENCE_BATCH_27.md", b"PR37-385", b"PR37-999"))

    def test_changed_standalone_partial_evidence_rejected(self):
        self.assert_rejected(self.modify("PARTIAL_EVIDENCE_BATCH_26.md", b"PR37-372", b"PR37-999"))

    def test_changed_partial_evidence_rejected(self):
        self.assert_rejected(self.modify("PARTIAL_EVIDENCE_BATCH_25.md", b"PR37-035", b"PR37-999"))

    def test_boot_readiness_counts_and_pending_native_scope(self):
        c = INDEX.build_index(self.inputs)["transactions"]["PR37-009"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (6, 3))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_24.md")
        self.assertEqual(c["formal_acceptance"], "PENDING")

    def test_changed_boot_readiness_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_24.md", b"PR37-009", b"PR37-999"))

    def test_fixture_isolation_counts_and_pending_native_scope(self):
        c = INDEX.build_index(self.inputs)["transactions"]["PR37-026"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (7, 2))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_23.md")
        self.assertEqual(c["formal_acceptance"], "PENDING")

    def test_changed_fixture_isolation_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_23.md", b"PR37-026", b"PR37-999"))

    def test_inventory_topology_counts_and_pending_native_scope(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        for id_, old in (("PR37-004", 2), ("PR37-006", 3)):
            c = rows[id_]["closure"]
            self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (4, old))
            self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_22.md")
            self.assertEqual(c["formal_acceptance"], "PENDING")

    def test_changed_inventory_topology_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_22.md", b"PR37-004", b"PR37-999"))

    def test_capability_health_counts_and_pending_native_scope(self):
        c = INDEX.build_index(self.inputs)["transactions"]["PR37-017"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (6, 1))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_21.md")
        self.assertEqual(c["formal_acceptance"], "PENDING")

    def test_changed_capability_health_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_21.md", b"PR37-017", b"PR37-999"))

    def test_snapshot_persistence_counts_and_pending_native_scope(self):
        c = INDEX.build_index(self.inputs)["transactions"]["PR37-011"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (5, 2))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_20.md")
        self.assertEqual(c["formal_acceptance"], "PENDING")

    def test_changed_snapshot_persistence_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_20.md", b"PR37-011", b"PR37-999"))

    def test_revision_fence_counts_and_pending_native_scope(self):
        c = INDEX.build_index(self.inputs)["transactions"]["PR37-016"]["closure"]
        self.assertEqual((c["new_selected_methods"], c["previous_methods_rerun"]), (5, 2))
        self.assertEqual(c["report"], "TRANSACTION_CLOSURES_BATCH_19.md")
        self.assertEqual(c["formal_acceptance"],"PENDING")

    def test_changed_revision_fence_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_19.md", b"PR37-016", b"PR37-999"))

    def test_storage_closure_counts_not_double_counted(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        for id_, prior in (("PR37-031", 3), ("PR37-034", 7)):
            closure = rows[id_]["closure"]
            self.assertEqual(closure["new_selected_methods"], 5)
            self.assertEqual(closure["previous_methods_rerun"], prior)
            self.assertEqual(closure["report"], "TRANSACTION_CLOSURES_BATCH_11.md")

    def test_feature_matrix_closure_counts_and_pending_acceptance(self):
        rows = INDEX.build_index(self.inputs)["transactions"]
        closure = rows["PR37-025"]["closure"]
        self.assertEqual((closure["new_selected_methods"], closure["previous_methods_rerun"]), (7, 2))
        self.assertEqual(closure["report"], "TRANSACTION_CLOSURES_BATCH_12.md")
        self.assertEqual(rows["PR37-037"]["local_engineering_status"], INDEX.CLOSED)

    def test_changed_feature_matrix_evidence_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_12.md", b"PR37-025", b"PR37-999"))

    def test_missing_storage_closure_reference_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES_BATCH_11.md", b"PR37-034", b"PR37-999"))

    def test_changed_closure_claim_rejected(self):
        self.assert_rejected(self.modify("TRANSACTION_CLOSURES.md", b"Formal VERIFIED: 0/500", b"Formal VERIFIED: 2/500"))

    def test_changed_inventory_text_rejected_even_with_same_status_counts(self):
        self.assert_rejected(self.modify(INDEX.INVENTORY, b"Runtime ownership map", b"Changed title"))

    def test_duplicate_inventory_id_rejected(self):
        self.assert_rejected(self.modify(INDEX.INVENTORY, b"| PR37-002 |", b"| PR37-001 |"))

    def test_unknown_evidence_id_rejected(self):
        self.assert_rejected(self.modify("VALIDATION_BATCH_01.md", b"PR37-001 Runtime", b"PR37-999 Runtime"))

    def test_evidence_title_mismatch_rejected(self):
        self.assert_rejected(self.modify("VALIDATION_BATCH_01.md", b"Runtime ownership map", b"Modified title"))

    def test_nonsuccessful_method_counts_rejected(self):
        self.assert_rejected(self.modify("VALIDATION_BATCH_01.md", b"| 3/3 |", b"| 2/3 |"))

    def test_shared_method_count_conflict_rejected(self):
        self.assert_rejected(self.modify("VALIDATION_BATCH_01.md", b"Lifecycle evidence | 6/6", b"Lifecycle evidence | 7/7"))

    def test_unrecognized_formal_status_not_accepted_as_local_evidence(self):
        self.assert_rejected(self.modify("VALIDATION_BATCH_02.md", b"| PARTIAL_LOCAL_EVIDENCE |", b"| VERIFIED |"))

    def test_source_manifest_conflict_rejected(self):
        inputs = dict(self.inputs)
        name = "BATCH_02_SOURCE_PINS.json"
        manifest = json.loads(inputs[name])
        manifest["files"][0]["sha"] = "0" * 40
        inputs[name] = json.dumps(manifest).encode()
        self.assert_rejected(inputs)

    def test_duplicate_source_pin_rejected(self):
        inputs = dict(self.inputs)
        name = "BATCH_01_SOURCE_PINS.json"
        manifest = json.loads(inputs[name])
        manifest["files"][1] = manifest["files"][0]
        inputs[name] = json.dumps(manifest).encode()
        self.assert_rejected(inputs)

    def test_changed_witness_prose_rejected_even_when_counts_match(self):
        self.assert_rejected(self.modify("VALIDATION_BATCH_01.md", b"Owner inventory uniqueness", b"Unreviewed witness"))

    def test_missing_repair_reference_rejected(self):
        inputs = dict(self.inputs)
        inputs["REPAIR_BATCH_03.md"] = b"Unrelated report"
        self.assert_rejected(inputs)


    def test_dependency_candidate_locks_and_evidence_remain_pending(self):
        import hashlib
        raw=self.inputs["DEPENDENCY_CANDIDATE_20261227.json"]
        manifest=json.loads(raw)
        proof=json.loads(self.inputs["DEPENDENCY_CANDIDATE_EVIDENCE_20261227.json"])
        self.assertEqual(hashlib.sha256(raw).hexdigest(),proof["candidate_manifest_sha256"])
        for lane, name in (("connector","CONNECTOR_CANDIDATE_LOCK.txt"),("ingest","INGEST_CANDIDATE_LOCK.txt")):
            packages=manifest["lanes"][lane]["packages"]
            expected="".join(f"{p['name']}=={p['version']} --hash=sha256:{p['sha256']}\n" for p in packages)
            self.assertEqual(self.inputs[name].decode(),expected)
        self.assertEqual(proof["review"]["status"],"candidate_bytes_metadata_verified")
        self.assertEqual(len(proof["review"]["packages"]),5)
        self.assertFalse(proof["review"]["artifact_build_provenance_verified"])
        self.assertFalse(proof["review"]["base_image_identity_verified"])
        self.assertFalse(proof["runtime_requirements_changed"])
        self.assertFalse(proof["activation_authorized"])
        row=INDEX.build_index(self.inputs)["transactions"]["PR37-446"]
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")


    def test_dependency_promotion_keeps_image_provenance_unverified(self):
        import hashlib
        evidence=json.loads(self.inputs["DEPENDENCY_PROMOTION_EVIDENCE_20261227.json"])
        self.assertTrue(evidence["promotion_authorized"])
        self.assertTrue(evidence["build_definitions_require_hashes"])
        self.assertTrue(evidence["offline_pip_install"]["wrong_hash_held"])
        self.assertFalse(evidence["offline_pip_install"]["package_installed_after_wrong_hash"])
        for lane, name in (("connector","CONNECTOR_CANDIDATE_LOCK.txt"),("ingest","INGEST_CANDIDATE_LOCK.txt")):
            self.assertEqual(hashlib.sha256(self.inputs[name]).hexdigest(),
                             evidence["promoted_requirements"][lane])
        self.assertTrue(all(b["manifest_config_bytes_verified"] for b in evidence["observed_official_base_identities"]))
        self.assertFalse(evidence["immutable_base_identity_promoted"])
        self.assertFalse(evidence["actual_container_image_built"])
        self.assertFalse(evidence["actual_candidate_image_provenance_verified"])
        self.assertFalse(evidence["production_activation_authorized"])
        r=INDEX.build_index(self.inputs)
        self.assertEqual(r["transactions"]["PR37-446"]["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(r["formal_verified"],0)


    def test_exact_base_pin_receipt_does_not_promote_provenance(self):
        receipt=json.loads(self.inputs["DEPENDENCY_BASE_PIN_EVIDENCE_20261227.json"])
        self.assertTrue(receipt["immutable_base_identity_promoted"])
        self.assertFalse(receipt["actual_candidate_image_provenance_verified"])
        self.assertFalse(receipt["actual_container_image_built"])
        self.assert_rejected(self.modify("DEPENDENCY_BASE_PIN_EVIDENCE_20261227.json", b'"actual_container_image_built":false',b'"actual_container_image_built":true'))
        report=INDEX.build_index(self.inputs)
        self.assertEqual(report["transactions"]["PR37-446"]["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_notification_presentation_redaction_does_not_close_recipient_delivery(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-438"]
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"NOTIFICATION_INBOX_PRESENTATION_REDACTION_PARTIAL")
        self.assertIn("recipient binding",row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_uncertain_folder_receipt_repair_does_not_close_native_recovery(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-259"]
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"FOLDER_FINALIZATION_UNCERTAINTY_HOLD_PARTIAL")
        self.assertIn("receipt reconciliation",row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)

    def test_integrity_metadata_repair_does_not_close_native_handoff(self):
        report=INDEX.build_index(self.inputs)
        row=report["transactions"]["PR37-257"]
        self.assertEqual(row["local_engineering_status"],"NOT_CLOSED_IN_PR51")
        self.assertEqual(row["functional_integration"]["status"],"SOURCE_INTEGRITY_SIZE_METADATA_PARTIAL")
        self.assertIn("source revision",row["disposition"]["remaining_gate"])
        self.assertEqual(report["local_engineering_closed"],85)
        self.assertEqual(report["formal_verified"],0)


if __name__ == "__main__":
    unittest.main()
