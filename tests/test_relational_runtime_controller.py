import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_relational_runtime import (
    ANALYTIC_STAGES,
    BOOT_EXTENSION_STAGES,
    DASHBOARD_SECTIONS,
    FEATURE_REGISTRY,
    PERSISTENCE_STAGES,
    POST_COMMIT_STAGES,
    PRE_ANALYTIC_STAGES,
    RelationalRuntimeController,
)


class RelationalRuntimeControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="A ↔ B",
        )
        self.relation_id = relation["relation_id"]
        self.runtime = RelationalRuntimeController(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def test_cold_start_requires_boot_receipt_and_explicit_everything(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        self.assertTrue(run["ok"])
        self.assertEqual(run["run"]["status"], "PASS")
        self.assertTrue(run["verification"]["ok"])

        stages = {(item["phase"], item["stage"]) for item in run["stages"]}
        expected = {
            ("pre_analytic", name) for name in PRE_ANALYTIC_STAGES
        } | {
            ("boot_extension", name)
            for name in BOOT_EXTENSION_STAGES
        } | {
            ("analytic", name) for name in ANALYTIC_STAGES
        } | {
            ("persistence", name) for name in PERSISTENCE_STAGES
        } | {
            ("post_commit", name) for name in POST_COMMIT_STAGES
        }
        self.assertEqual(stages, expected)
        self.assertEqual(len(run["features"]), len(FEATURE_REGISTRY))
        self.assertEqual(len(run["dashboard_audit"]), len(DASHBOARD_SECTIONS))

        kinds = [item["receipt_kind"] for item in run["receipts"]]
        self.assertEqual(kinds, ["BOOT", "WRITEBACK"])
        self.assertEqual(
            run["run"]["boot_receipt_id"],
            run["receipts"][0]["receipt_id"],
        )
        self.assertEqual(
            run["run"]["writeback_receipt_id"],
            run["receipts"][1]["receipt_id"],
        )
        self.assertTrue(
            run["contracts"]["analytics_before_boot_receipt_forbidden"]
        )
        self.assertTrue(run["contracts"]["silent_feature_omission_forbidden"])
        self.assertTrue(run["contracts"]["silent_dashboard_omission_forbidden"])

    def test_preanalytic_boot_receipt_follows_durable_readback(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        runtime_state = metadata["runtime_boot_state"]
        readback = metadata["boot_state_readback"]
        verification = metadata["boot_receipt_verification"]
        boot_receipt = run["receipts"][0]
        payload = boot_receipt["payload"]

        self.assertEqual(boot_receipt["receipt_kind"], "BOOT")
        self.assertEqual(boot_receipt["status"], "PASS")
        self.assertEqual(
            payload["schema"],
            "MSC-RELATIONAL-BOOT-RECEIPT-1.0",
        )
        self.assertEqual(payload["owner"], "BootGate")
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(
            payload["source_contract"],
            "Learning Thor Growth Engine V2 Cold-Start Runtime Contract v1.1",
        )
        self.assertEqual(
            payload["receipt_id"],
            boot_receipt["receipt_id"],
        )
        self.assertEqual(
            payload["run_id"],
            run["run"]["run_id"],
        )
        self.assertEqual(payload["relation_id"], self.relation_id)
        self.assertEqual(payload["local_date"], "2026-09-15")
        self.assertEqual(payload["runtime_boot_state"], runtime_state)
        self.assertEqual(payload["boot_state_readback"], readback)
        self.assertEqual(payload["source_hard_preflight_step_count"], 8)
        self.assertEqual(
            payload["native_pre_analytic_stage_count"],
            len(PRE_ANALYTIC_STAGES),
        )
        self.assertEqual(
            payload["pre_receipt_stage_count"],
            len(PRE_ANALYTIC_STAGES) - 1,
        )
        self.assertTrue(payload["analytics_forbidden_before_receipt"])
        self.assertFalse(payload["analytics_started_before_receipt"])
        self.assertFalse(
            payload["feature_registry_loaded_before_receipt"]
        )
        self.assertTrue(payload["receipt_readback_required"])
        self.assertFalse(
            payload["analytics_gate_enforced_by_receipt_writer"]
        )
        self.assertFalse(
            payload["ordered_analytic_execution_performed"]
        )

        self.assertEqual(
            runtime_state["schema"],
            "MSC-RELATIONAL-BOOT-RUNTIME-STATE-1.0",
        )
        self.assertEqual(runtime_state["status"], "PASS")
        self.assertTrue(runtime_state["current_heads_written"])
        self.assertTrue(runtime_state["runtime_state_written"])
        self.assertFalse(runtime_state["receipt_linked"])
        self.assertFalse(runtime_state["analytics_started"])

        self.assertEqual(
            readback["schema"],
            "MSC-RELATIONAL-BOOT-READBACK-1.0",
        )
        self.assertEqual(readback["owner"], "BootGate")
        self.assertEqual(readback["status"], "PASS")
        self.assertTrue(all(readback["checks"].values()))
        self.assertFalse(readback["analytics_started"])
        self.assertFalse(readback["receipt_written"])

        self.assertEqual(
            verification["receipt_id"],
            boot_receipt["receipt_id"],
        )
        self.assertTrue(verification["receipt_written"])
        self.assertTrue(
            verification["receipt_readback_verified"]
        )
        self.assertFalse(verification["analytics_started"])
        self.assertFalse(verification["analytics_gate_enforced"])
        self.assertEqual(
            verification["resolved_boot_state_sha256"],
            payload["resolved_boot_state_sha256"],
        )

        stage_by_name = {
            item["stage"]: item
            for item in run["stages"]
            if item["phase"] == "pre_analytic"
        }
        write_state = stage_by_name["WRITE_RUNTIME_BOOT_STATE"]
        readback_stage = stage_by_name["READBACK_VERIFY_BOOT_STATE"]
        receipt_stage = stage_by_name["WRITE_BOOT_RECEIPT"]
        self.assertEqual(write_state["status"], "PASS")
        self.assertEqual(write_state["detail"], runtime_state)
        self.assertEqual(readback_stage["status"], "PASS")
        self.assertEqual(readback_stage["detail"], readback)
        self.assertEqual(receipt_stage["status"], "PASS")
        self.assertEqual(receipt_stage["detail"], verification)
        self.assertLessEqual(
            write_state["created_at"],
            readback_stage["created_at"],
        )
        self.assertLessEqual(
            readback_stage["created_at"],
            boot_receipt["created_at"],
        )
        self.assertLessEqual(
            boot_receipt["created_at"],
            receipt_stage["created_at"],
        )

        self.assertEqual(
            run["verification"]["checks"]["boot_receipt_schema"],
            "MSC-RELATIONAL-BOOT-RECEIPT-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"]["boot_readback_schema"],
            "MSC-RELATIONAL-BOOT-READBACK-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"]["boot_readback_status"],
            "PASS",
        )
        self.assertTrue(
            run["verification"]["checks"][
                "boot_receipt_readback_verified"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "preanalytic_boot_receipt_owned_by_later_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_runtime_state_written_before_readback"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_state_readback_required_before_receipt"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_receipt_is_durably_readback_verified"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_receipt_source_contract_v1_1_preserved"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_receipt_feature_registry_loads_after_receipt"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_receipt_is_gate_evidence_not_gate_enforcement"
            ]
        )

    def test_boot_readback_failure_blocks_before_receipt_and_analytics(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._persist_runtime_boot_state

        def corrupt_boot_state(**kwargs):
            item = original(**kwargs)
            with self.store.connect() as con:
                con.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET latest_event_sequence=999999
                    WHERE relation_id=?
                    """,
                    (self.relation_id,),
                )
            return item

        runtime._persist_runtime_boot_state = corrupt_boot_state

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-BOOT-RECEIPT-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            receipt_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='BOOT'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            analytic_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='analytic'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            readback_stage = con.execute(
                """
                SELECT * FROM relational_stage_results
                WHERE run_id=? AND phase='pre_analytic'
                  AND stage='READBACK_VERIFY_BOOT_STATE'
                """,
                (failed["run_id"],),
            ).fetchone()
            receipt_stage = con.execute(
                """
                SELECT * FROM relational_stage_results
                WHERE run_id=? AND phase='pre_analytic'
                  AND stage='WRITE_BOOT_RECEIPT'
                """,
                (failed["run_id"],),
            ).fetchone()

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-BOOT-RECEIPT-001",
        )
        self.assertIsNone(failed["boot_receipt_id"])
        self.assertEqual(
            head["status"],
            "BOOT_RECEIPT_BLOCKED",
        )
        self.assertEqual(receipt_count, 0)
        self.assertEqual(analytic_count, 0)
        self.assertEqual(readback_stage["status"], "BLOCKED")
        self.assertIsNone(receipt_stage)

    def test_boot_receipt_payload_tamper_fails_readback_verification(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        receipt = run["receipts"][0]
        payload = dict(receipt["payload"])
        payload["analytics_started_before_receipt"] = True

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_runtime_receipts
                SET payload_json=?
                WHERE receipt_id=?
                """,
                (
                    __import__("json").dumps(
                        payload,
                        sort_keys=True,
                    ),
                    receipt["receipt_id"],
                ),
            )

        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run["run"]["run_id"],
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "MSC-RC-BOOT-RECEIPT-001",
            verification["errors"],
        )

    def test_analytics_boot_gate_authorizes_only_verified_boot_receipt(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        gate = metadata["analytics_boot_gate"]
        plan = metadata["execution_plan"]

        self.assertEqual(
            gate["schema"],
            "MSC-RELATIONAL-ANALYTICS-BOOT-GATE-1.0",
        )
        self.assertEqual(gate["owner"], "ExecutionGate")
        self.assertEqual(gate["status"], "PASS")
        self.assertIsNone(gate["error_code"])
        self.assertEqual(gate["relation_id"], self.relation_id)
        self.assertEqual(gate["run_id"], run["run"]["run_id"])
        self.assertEqual(
            gate["boot_receipt_id"],
            run["run"]["boot_receipt_id"],
        )
        self.assertEqual(
            gate["execution_plan_schema"],
            "MSC-RELATIONAL-EXECUTION-PLAN-1.0",
        )
        self.assertEqual(
            gate["execution_plan_source_schema"],
            "LT-GE-EXECUTION-PLAN-1.0",
        )
        self.assertEqual(
            gate["hard_gate"]["name"],
            "PRE_ANALYTIC_BOOT_COMMIT",
        )
        self.assertTrue(
            gate["hard_gate"]["analytics_blocked_until_pass"]
        )
        self.assertEqual(
            gate["hard_gate"]["failure_behavior"],
            "STOP_BEFORE_ANALYTICS_AND_REPORT_FAIL",
        )
        self.assertEqual(
            gate["hard_gate"]["required_steps"],
            plan["hard_gate"]["required_steps"],
        )
        self.assertEqual(
            set(gate["source_required_step_statuses"]),
            set(plan["hard_gate"]["required_steps"]),
        )
        self.assertTrue(
            all(
                status not in {"BLOCKED", "FAIL"}
                for status in gate[
                    "source_required_step_statuses"
                ].values()
            )
        )
        self.assertTrue(all(gate["checks"].values()))
        self.assertTrue(gate["analytics_allowed"])
        self.assertTrue(gate["gate_enforced"])
        self.assertTrue(
            gate["evaluated_before_feature_registry_load"]
        )
        self.assertTrue(gate["evaluated_before_analytics"])
        self.assertFalse(gate["feature_registry_loaded"])
        self.assertFalse(gate["analytics_started"])
        self.assertFalse(
            gate["ordered_analytic_execution_performed"]
        )

        gate_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "boot_extension"
            and item["stage"] == "ENFORCE_ANALYTICS_BOOT_GATE"
        )
        registry_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "boot_extension"
            and item["stage"] == "LOAD_FEATURE_REGISTRY"
        )
        first_analytic = next(
            item
            for item in run["stages"]
            if item["phase"] == "analytic"
            and item["ordinal"] == 1
        )
        self.assertEqual(gate_stage["ordinal"], 1)
        self.assertEqual(gate_stage["status"], "PASS")
        self.assertEqual(gate_stage["detail"], gate)
        self.assertEqual(registry_stage["ordinal"], 2)
        self.assertLessEqual(
            gate_stage["created_at"],
            registry_stage["created_at"],
        )
        self.assertLessEqual(
            gate_stage["created_at"],
            first_analytic["created_at"],
        )

        self.assertEqual(
            run["receipts"][1]["payload"]["analytics_boot_gate"],
            gate,
        )
        self.assertEqual(
            run["verification"]["checks"][
                "analytics_boot_gate_schema"
            ],
            "MSC-RELATIONAL-ANALYTICS-BOOT-GATE-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "analytics_boot_gate_status"
            ],
            "PASS",
        )
        self.assertTrue(
            run["verification"]["checks"][
                "analytics_boot_gate_allowed"
            ]
        )
        self.assertEqual(
            run["verification"]["checks"][
                "analytics_boot_gate_stage_ordinal"
            ],
            1,
        )

        self.assertFalse(
            run["contracts"][
                "analytics_boot_gate_owned_by_later_transaction"
            ]
        )
        self.assertEqual(
            run["contracts"]["analytics_boot_gate_schema"],
            "MSC-RELATIONAL-ANALYTICS-BOOT-GATE-1.0",
        )
        self.assertTrue(
            run["contracts"][
                "analytics_boot_gate_reads_durable_boot_receipt"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "analytics_boot_gate_uses_execution_plan_hard_gate"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "analytics_boot_gate_runs_before_feature_registry"
            ]
        )
        self.assertTrue(
            run["contracts"]["analytics_boot_gate_runs_before_analytics"]
        )
        self.assertTrue(
            run["contracts"]["analytics_boot_gate_fail_closed"]
        )
        self.assertFalse(
            run["contracts"][
                "analytics_boot_gate_ordered_execution_owned_by_later_transaction"
            ]
        )

    def test_ordered_analytic_execution_uses_loaded_plan_sequence(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        plan = metadata["execution_plan"]
        ordered = metadata["ordered_analytic_execution"]

        self.assertEqual(
            ordered["schema"],
            "MSC-RELATIONAL-ORDERED-ANALYTIC-EXECUTION-1.0",
        )
        self.assertEqual(ordered["owner"], "Orchestrator")
        self.assertEqual(ordered["status"], "PASS")
        self.assertIsNone(ordered["error_code"])
        self.assertEqual(ordered["relation_id"], self.relation_id)
        self.assertEqual(ordered["run_id"], run["run"]["run_id"])
        self.assertEqual(
            ordered["execution_plan_schema"],
            plan["schema"],
        )
        self.assertEqual(
            ordered["execution_plan_source_schema"],
            plan["source_schema"],
        )
        self.assertEqual(
            ordered["execution_plan_sha256"],
            plan["plan_sha256"],
        )
        self.assertTrue(ordered["execution_plan_is_order_authority"])
        self.assertFalse(
            ordered["execution_plan_loader_performed_execution"]
        )
        self.assertTrue(
            ordered["static_analytic_stages_is_validation_reference"]
        )
        self.assertEqual(
            ordered["source_analytic_sequence"],
            plan["analytic_sequence"],
        )
        self.assertEqual(
            ordered["native_analytic_sequence"],
            ANALYTIC_STAGES,
        )
        self.assertEqual(
            ordered["native_stage_aliases"],
            plan["native_stage_aliases"],
        )
        self.assertEqual(ordered["expected_stage_count"], 16)
        self.assertTrue(all(ordered["checks"].values()))
        self.assertEqual(
            ordered["completed_source_stages"],
            ordered["source_analytic_sequence"],
        )
        self.assertEqual(
            ordered["completed_native_stages"],
            ANALYTIC_STAGES,
        )
        self.assertEqual(ordered["last_completed_ordinal"], 16)
        self.assertTrue(ordered["all_stages_executed"])
        self.assertTrue(ordered["ordered_execution_complete"])
        self.assertFalse(
            ordered["post_commit_sequence_executed_by_orchestrator"]
        )
        self.assertTrue(
            ordered["legacy_post_commit_loop_outside_orchestrator_scope"]
        )
        self.assertTrue(ordered["transactional_prepare_started"])

        self.assertEqual(
            ordered["stage_pairs"][2],
            {
                "ordinal": 3,
                "source_stage": "BUILD_THOR_RUNTIME",
                "native_stage": "BUILD_ACTOR_RUNTIME",
            },
        )
        self.assertEqual(
            ordered["stage_pairs"][3],
            {
                "ordinal": 4,
                "source_stage": "BUILD_ELLIE_OBSERVABLE_CONTEXT",
                "native_stage":
                    "BUILD_COUNTERPART_OBSERVABLE_CONTEXT",
            },
        )

        analytic_rows = sorted(
            (
                item
                for item in run["stages"]
                if item["phase"] == "analytic"
            ),
            key=lambda item: item["ordinal"],
        )
        self.assertEqual(
            [item["ordinal"] for item in analytic_rows],
            list(range(1, 17)),
        )
        self.assertEqual(
            [item["stage"] for item in analytic_rows],
            ANALYTIC_STAGES,
        )
        for source_stage, native_stage in zip(
            ordered["source_analytic_sequence"],
            ANALYTIC_STAGES,
        ):
            self.assertEqual(
                ordered["stage_statuses"][source_stage][
                    "native_stage"
                ],
                native_stage,
            )

        self.assertEqual(
            run["receipts"][1]["payload"][
                "ordered_analytic_execution"
            ],
            ordered,
        )
        self.assertEqual(
            run["verification"]["checks"][
                "ordered_analytic_execution_schema"
            ],
            "MSC-RELATIONAL-ORDERED-ANALYTIC-EXECUTION-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "ordered_analytic_execution_status"
            ],
            "PASS",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "ordered_analytic_execution_completed_count"
            ],
            16,
        )
        self.assertTrue(
            run["verification"]["checks"][
                "ordered_analytic_execution_plan_authority"
            ]
        )

        self.assertEqual(
            plan["plan_is_execution_authority"],
            False,
        )
        self.assertFalse(
            run["contracts"][
                "analytics_boot_gate_ordered_execution_owned_by_later_transaction"
            ]
        )
        self.assertEqual(
            run["contracts"]["ordered_analytic_execution_schema"],
            "MSC-RELATIONAL-ORDERED-ANALYTIC-EXECUTION-1.0",
        )
        self.assertTrue(
            run["contracts"][
                "ordered_analytic_execution_plan_is_order_authority"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "ordered_analytic_execution_uses_source_to_native_aliases"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "ordered_analytic_execution_requires_gate_pass"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "ordered_analytic_execution_requires_runtime_state"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "ordered_analytic_execution_checkpoints_each_stage"
            ]
        )
        self.assertTrue(
            run["contracts"]["ordered_analytic_execution_fail_closed"]
        )
        self.assertTrue(
            run["contracts"][
                "ordered_analytic_execution_postcommit_owned_by_later_transaction"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "transactional_prepare_owned_by_later_transaction"
            ]
        )

    def test_ordered_analytic_execution_blocks_plan_order_divergence(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._load_execution_plan

        def reordered_plan(boot_manifest):
            plan = original(boot_manifest)
            plan = dict(plan)
            sequence = list(plan["analytic_sequence"])
            sequence[4], sequence[5] = sequence[5], sequence[4]
            plan["analytic_sequence"] = sequence
            return plan

        runtime._load_execution_plan = reordered_plan

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-ANALYTIC-ORDER-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            registry_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='boot_extension'
                  AND stage='LOAD_FEATURE_REGISTRY'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            analytic_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='analytic'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            feature_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_feature_results
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]

        metadata = __import__("json").loads(
            failed["metadata_json"]
        )
        ordered = metadata["ordered_analytic_execution"]
        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-ANALYTIC-ORDER-001",
        )
        self.assertEqual(head["status"], "ANALYTIC_ORDER_BLOCKED")
        self.assertEqual(registry_count, 1)
        self.assertEqual(analytic_count, 0)
        self.assertEqual(feature_count, 0)
        self.assertEqual(
            ordered["schema"],
            "MSC-RELATIONAL-ORDERED-ANALYTIC-EXECUTION-1.0",
        )
        self.assertEqual(ordered["status"], "BLOCKED")
        self.assertEqual(
            ordered["error_code"],
            "MSC-RC-ANALYTIC-ORDER-001",
        )
        self.assertFalse(
            ordered["checks"][
                "execution_plan_source_sequence_matches_recovered"
            ]
        )
        self.assertFalse(ordered["all_stages_executed"])
        self.assertFalse(ordered["ordered_execution_complete"])
        self.assertEqual(ordered["completed_source_stages"], [])
        self.assertEqual(ordered["completed_native_stages"], [])
        self.assertFalse(ordered["transactional_prepare_started"])

    def test_transactional_prepare_stages_all_required_write_inputs(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        prepare = metadata["persistence_prepare"]
        validation = metadata["persistence_validation"]
        expected_inputs = [
            "staged_event_ledger",
            "staged_event_register",
            "staged_timeline_index",
            "staged_temporal_learning",
            "staged_feature_state",
            "staged_daily_state",
            "staged_runtime_state",
            "staged_health_state",
        ]

        self.assertEqual(
            prepare["schema"],
            "MSC-RELATIONAL-PERSISTENCE-PREPARE-1.0",
        )
        self.assertEqual(
            prepare["owner"],
            "RuntimePersistenceManager",
        )
        self.assertEqual(prepare["status"], "READBACK_VERIFIED_PENDING_HEALTH")
        self.assertEqual(prepare["relation_id"], self.relation_id)
        self.assertEqual(prepare["run_id"], run["run"]["run_id"])
        self.assertEqual(prepare["local_date"], "2026-09-15")
        self.assertEqual(prepare["required_inputs"], expected_inputs)
        self.assertEqual(
            set(prepare["staged_writes"]),
            set(expected_inputs),
        )
        self.assertEqual(
            set(prepare["component_hashes"]),
            set(expected_inputs),
        )
        self.assertEqual(len(prepare["component_hashes"]), 8)
        self.assertEqual(len(prepare["prepare_sha256"]), 64)
        for key in expected_inputs:
            self.assertTrue(prepare["staged_writes"][key]["staged"])
            self.assertEqual(len(prepare["component_hashes"][key]), 64)

        self.assertEqual(prepare["validation_status"], "PASS")
        self.assertEqual(prepare["commit_decision"], "COMMIT")
        self.assertTrue(prepare["commit_applied"])
        self.assertTrue(prepare["readback_verified"])
        self.assertEqual(
            prepare["metadata"]["source_subengine_schema"],
            "LT-GE-SUBENGINE-CONFIG-1.2",
        )
        self.assertEqual(
            prepare["metadata"]["source_writeback_contract"],
            "Growth Engine V2 — Runtime Writeback Contract v1.2",
        )
        self.assertEqual(
            prepare["metadata"]["source_commit_sequence"],
            [
                "PREPARE",
                "VALIDATE_DATES_HORIZONS_FEATURE_OUTPUTS",
                "COMMIT",
                "READBACK_VERIFY",
                "RECONCILE_HEALTH",
                "WRITE_RECEIPT",
            ],
        )
        self.assertTrue(
            prepare["metadata"][
                "sole_runtime_commit_authority_declared"
            ]
        )
        self.assertTrue(
            prepare["metadata"][
                "sole_runtime_commit_authority_activated"
            ]
        )
        self.assertTrue(
            prepare["metadata"]["legacy_post_commit_path_still_active"]
        )
        self.assertTrue(
            prepare["metadata"][
                "commit_invariant_validation_performed"
            ]
        )
        self.assertTrue(
            prepare["metadata"]["atomic_commit_or_abort_performed"]
        )
        self.assertFalse(
            prepare["metadata"]["legacy_post_commit_mutation_authority"]
        )
        self.assertTrue(
            prepare["metadata"]["post_commit_readback_performed"]
        )
        self.assertEqual(
            prepare["metadata"]["validation_id"],
            validation["validation_id"],
        )
        self.assertEqual(
            prepare["metadata"]["validation_sha256"],
            validation["validation_sha256"],
        )

        prepare_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "persistence"
            and item["stage"] == "PREPARE"
        )
        validation_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "persistence"
            and item["stage"]
            == "VALIDATE_DATES_HORIZONS_FEATURE_OUTPUTS"
        )
        last_analytic = max(
            (
                item
                for item in run["stages"]
                if item["phase"] == "analytic"
            ),
            key=lambda item: item["ordinal"],
        )
        first_post = min(
            (
                item
                for item in run["stages"]
                if item["phase"] == "post_commit"
            ),
            key=lambda item: item["ordinal"],
        )
        self.assertEqual(prepare_stage["ordinal"], 1)
        self.assertEqual(prepare_stage["status"], "PASS")
        self.assertEqual(
            prepare_stage["detail"]["status"],
            "PREPARED",
        )
        self.assertEqual(
            prepare_stage["detail"]["validation_status"],
            "NOT_RUN",
        )
        self.assertEqual(
            prepare_stage["detail"]["prepare_id"],
            prepare["prepare_id"],
        )
        self.assertEqual(validation_stage["ordinal"], 2)
        self.assertEqual(validation_stage["status"], "PASS")
        self.assertEqual(validation_stage["detail"]["status"], "PASS")
        self.assertEqual(
            validation_stage["detail"]["commit_decision"],
            "UNDECIDED",
        )
        self.assertFalse(validation_stage["detail"]["commit_applied"])
        self.assertLessEqual(
            last_analytic["created_at"],
            prepare_stage["created_at"],
        )
        self.assertLessEqual(
            prepare_stage["created_at"],
            validation_stage["created_at"],
        )
        self.assertLessEqual(
            validation_stage["created_at"],
            first_post["created_at"],
        )

        with self.store.connect() as con:
            durable = con.execute(
                """
                SELECT * FROM relational_persistence_prepares
                WHERE run_id=? AND relation_id=?
                """,
                (run["run"]["run_id"], self.relation_id),
            ).fetchone()
            durable_validation = con.execute(
                """
                SELECT * FROM relational_persistence_validations
                WHERE run_id=? AND relation_id=?
                """,
                (run["run"]["run_id"], self.relation_id),
            ).fetchone()
        self.assertIsNotNone(durable)
        self.assertIsNotNone(durable_validation)
        self.assertEqual(durable["prepare_id"], prepare["prepare_id"])
        self.assertEqual(
            durable["status"],
            "READBACK_VERIFIED_PENDING_HEALTH",
        )
        self.assertEqual(durable["validation_status"], "PASS")
        self.assertEqual(durable["commit_decision"], "COMMIT")
        self.assertEqual(durable["commit_applied"], 1)
        self.assertEqual(durable["readback_verified"], 1)
        self.assertEqual(
            durable_validation["validation_id"],
            validation["validation_id"],
        )
        self.assertEqual(durable_validation["status"], "PASS")

        self.assertTrue(
            metadata["ordered_analytic_execution"][
                "transactional_prepare_started"
            ]
        )
        self.assertEqual(
            run["receipts"][1]["payload"]["persistence_prepare"],
            prepare,
        )
        self.assertEqual(
            run["receipts"][1]["payload"]["persistence_validation"],
            validation,
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_prepare_schema"
            ],
            "MSC-RELATIONAL-PERSISTENCE-PREPARE-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_prepare_status"
            ],
            "READBACK_VERIFIED_PENDING_HEALTH",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_prepare_input_count"
            ],
            8,
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_prepare_validation_status"
            ],
            "PASS",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_prepare_commit_decision"
            ],
            "COMMIT",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_validation_schema"
            ],
            "MSC-RELATIONAL-PERSISTENCE-VALIDATION-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_validation_status"
            ],
            "PASS",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_validation_failure_count"
            ],
            0,
        )
        self.assertTrue(
            run["verification"]["checks"][
                "persistence_validation_staged_writes_applied"
            ]
        )

        self.assertFalse(
            run["contracts"][
                "transactional_prepare_owned_by_later_transaction"
            ]
        )
        self.assertFalse(
            run["contracts"]["transactional_prepare_is_unvalidated"]
        )
        self.assertFalse(
            run["contracts"][
                "transactional_prepare_commit_decision_is_undecided"
            ]
        )
        self.assertTrue(
            run["contracts"]["transactional_prepare_does_not_apply_commit"]
        )
        self.assertFalse(
            run["contracts"][
                "transactional_prepare_readback_not_yet_performed"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "transactional_prepare_commit_invariant_validation_owned_by_later_transaction"
            ]
        )
        self.assertEqual(
            run["contracts"]["persistence_validation_schema"],
            "MSC-RELATIONAL-PERSISTENCE-VALIDATION-1.0",
        )
        self.assertTrue(
            run["contracts"]["persistence_validation_checks_dates"]
        )
        self.assertTrue(
            run["contracts"]["persistence_validation_checks_horizons"]
        )
        self.assertTrue(
            run["contracts"]["persistence_validation_checks_schemas"]
        )
        self.assertTrue(
            run["contracts"]["persistence_validation_checks_features"]
        )
        self.assertTrue(
            run["contracts"][
                "persistence_validation_does_not_apply_staged_writes"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "transactional_prepare_atomic_commit_abort_owned_by_later_transaction"
            ]
        )
        self.assertEqual(
            run["contracts"]["persistence_transaction_schema"],
            "MSC-RELATIONAL-PERSISTENCE-TRANSACTION-1.0",
        )
        self.assertTrue(
            run["contracts"]["persistence_transaction_sole_commit_authority"]
        )

    def test_commit_invariant_validation_blocks_horizon_mismatch(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._build_persistence_staged_writes

        def stale_event_horizon(**kwargs):
            staged = original(**kwargs)
            staged["staged_event_ledger"][
                "source_horizon_sequence"
            ] = -1
            return staged

        runtime._build_persistence_staged_writes = stale_event_horizon

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-VALIDATE-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            prepare = con.execute(
                """
                SELECT * FROM relational_persistence_prepares
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            validation = con.execute(
                """
                SELECT * FROM relational_persistence_validations
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            validation_stage = con.execute(
                """
                SELECT * FROM relational_stage_results
                WHERE run_id=? AND phase='persistence'
                  AND stage='VALIDATE_DATES_HORIZONS_FEATURE_OUTPUTS'
                """,
                (failed["run_id"],),
            ).fetchone()
            post_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            writeback_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='WRITEBACK'
                """,
                (failed["run_id"],),
            ).fetchone()[0]

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-PERSISTENCE-VALIDATE-001",
        )
        self.assertEqual(
            head["status"],
            "PERSISTENCE_VALIDATION_BLOCKED",
        )
        self.assertEqual(prepare["status"], "VALIDATION_BLOCKED")
        self.assertEqual(prepare["validation_status"], "BLOCKED")
        self.assertEqual(prepare["commit_decision"], "UNDECIDED")
        self.assertEqual(prepare["commit_applied"], 0)
        self.assertEqual(prepare["readback_verified"], 0)
        self.assertEqual(validation["status"], "BLOCKED")
        detail = __import__("json").loads(
            validation_stage["detail_json"]
        )
        self.assertEqual(
            detail["schema"],
            "MSC-RELATIONAL-PERSISTENCE-VALIDATION-1.0",
        )
        self.assertEqual(detail["status"], "BLOCKED")
        self.assertIn(
            "event_ledger_horizon_covers_processed_source",
            detail["failures"],
        )
        self.assertEqual(
            detail["source_errors"],
            ["GE2-WRITEBACK-001"],
        )
        self.assertEqual(detail["commit_decision"], "UNDECIDED")
        self.assertFalse(detail["commit_applied"])
        self.assertFalse(detail["readback_verified"])
        self.assertFalse(detail["metadata"]["staged_writes_applied"])
        self.assertEqual(post_count, 0)
        self.assertEqual(writeback_count, 0)

    def test_atomic_persistence_commit_applies_exact_prepared_set(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        prepare = metadata["persistence_prepare"]
        transaction = metadata["persistence_transaction"]
        expected_inputs = [
            "staged_event_ledger",
            "staged_event_register",
            "staged_timeline_index",
            "staged_temporal_learning",
            "staged_feature_state",
            "staged_daily_state",
            "staged_runtime_state",
            "staged_health_state",
        ]

        self.assertEqual(
            transaction["schema"],
            "MSC-RELATIONAL-PERSISTENCE-TRANSACTION-1.0",
        )
        self.assertEqual(
            transaction["owner"],
            "RuntimePersistenceManager",
        )
        self.assertEqual(transaction["decision"], "COMMIT")
        self.assertEqual(transaction["status"], "COMMITTED")
        self.assertTrue(transaction["commit_applied"])
        self.assertTrue(transaction["readback_verified"])
        self.assertEqual(
            transaction["applied_components"],
            expected_inputs,
        )
        self.assertEqual(
            set(transaction["component_hashes"]),
            set(expected_inputs),
        )
        self.assertEqual(len(transaction["transaction_sha256"]), 64)
        self.assertTrue(
            transaction["metadata"]["sole_runtime_commit_authority"]
        )
        self.assertFalse(
            transaction["metadata"]["raw_evidence_mutated"]
        )
        self.assertTrue(
            transaction["metadata"]["post_commit_readback_performed"]
        )

        register_stage = prepare["staged_writes"][
            "staged_event_register"
        ]
        runtime_stage = prepare["staged_writes"][
            "staged_runtime_state"
        ]
        with self.store.connect() as con:
            durable_tx = con.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE transaction_id=? AND run_id=?
                """,
                (
                    transaction["transaction_id"],
                    run["run"]["run_id"],
                ),
            ).fetchone()
            component_rows = con.execute(
                """
                SELECT component_key,run_id,transaction_id,
                       component_sha256
                FROM relational_committed_component_state
                WHERE relation_id=?
                ORDER BY component_key
                """,
                (self.relation_id,),
            ).fetchall()
            register = con.execute(
                """
                SELECT processed_horizon_sequence
                FROM relational_current_day_event_registers
                WHERE event_register_id=?
                """,
                (register_stage["event_register_id"],),
            ).fetchone()
            head = con.execute(
                """
                SELECT latest_event_sequence
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()

        self.assertIsNotNone(durable_tx)
        self.assertEqual(durable_tx["decision"], "COMMIT")
        self.assertEqual(durable_tx["status"], "COMMITTED")
        self.assertEqual(
            sorted(row["component_key"] for row in component_rows),
            sorted(expected_inputs),
        )
        self.assertTrue(
            all(
                row["run_id"] == run["run"]["run_id"]
                and row["transaction_id"]
                == transaction["transaction_id"]
                for row in component_rows
            )
        )
        self.assertEqual(
            register["processed_horizon_sequence"],
            register_stage["target_processed_horizon_sequence"],
        )
        self.assertEqual(
            head["latest_event_sequence"],
            runtime_stage["source_horizon_sequence"],
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_transaction_schema"
            ],
            "MSC-RELATIONAL-PERSISTENCE-TRANSACTION-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_transaction_status"
            ],
            "COMMITTED",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_transaction_decision"
            ],
            "COMMIT",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_transaction_applied_count"
            ],
            8,
        )
        self.assertTrue(
            run["verification"]["checks"][
                "persistence_transaction_readback_verified"
            ]
        )
        transaction_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "persistence"
            and item["stage"] == "COMMIT_OR_ABORT"
        )
        self.assertFalse(
            transaction_stage["detail"]["readback_verified"]
        )

    def test_post_commit_readback_rereads_and_verifies_committed_state(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        readback = metadata["persistence_readback"]
        prepare = metadata["persistence_prepare"]
        transaction = metadata["persistence_transaction"]

        self.assertEqual(
            readback["schema"],
            "MSC-RELATIONAL-PERSISTENCE-READBACK-1.0",
        )
        self.assertEqual(
            readback["owner"],
            "RuntimePersistenceManager",
        )
        self.assertEqual(readback["status"], "PASS")
        self.assertTrue(readback["readback_verified"])
        self.assertEqual(readback["failures"], [])
        self.assertEqual(readback["source_errors"], [])
        self.assertTrue(all(readback["checks"].values()))
        self.assertEqual(
            readback["transaction_id"],
            transaction["transaction_id"],
        )
        self.assertEqual(
            readback["prepare_id"],
            prepare["prepare_id"],
        )
        self.assertEqual(
            readback["component_hashes"],
            transaction["component_hashes"],
        )
        self.assertEqual(len(readback["readback_sha256"]), 64)
        self.assertTrue(
            readback["metadata"][
                "all_committed_runtime_state_reread"
            ]
        )
        self.assertFalse(
            readback["metadata"]["health_reconciliation_performed"]
        )
        self.assertFalse(
            readback["metadata"]["receipt_coherence_reconciled"]
        )

        readback_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "post_commit"
            and item["stage"] == "READBACK_VERIFY_ALL"
        )
        self.assertEqual(readback_stage["ordinal"], 9)
        self.assertEqual(readback_stage["status"], "PASS")
        self.assertEqual(readback_stage["detail"], readback)

        with self.store.connect() as con:
            durable = con.execute(
                """
                SELECT * FROM relational_persistence_readbacks
                WHERE readback_id=? AND run_id=?
                """,
                (
                    readback["readback_id"],
                    run["run"]["run_id"],
                ),
            ).fetchone()
            durable_prepare = con.execute(
                """
                SELECT status,readback_verified
                FROM relational_persistence_prepares
                WHERE run_id=?
                """,
                (run["run"]["run_id"],),
            ).fetchone()

        self.assertIsNotNone(durable)
        self.assertEqual(durable["status"], "PASS")
        self.assertEqual(
            durable["readback_sha256"],
            readback["readback_sha256"],
        )
        self.assertEqual(
            durable_prepare["status"],
            "READBACK_VERIFIED_PENDING_HEALTH",
        )
        self.assertEqual(durable_prepare["readback_verified"], 1)
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_readback_schema"
            ],
            "MSC-RELATIONAL-PERSISTENCE-READBACK-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_readback_status"
            ],
            "PASS",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_readback_failure_count"
            ],
            0,
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_readback_source_error_count"
            ],
            0,
        )
        self.assertFalse(
            run["contracts"][
                "persistence_transaction_post_commit_readback_owned_by_transaction_60"
            ]
        )
        self.assertEqual(
            run["contracts"]["persistence_readback_schema"],
            "MSC-RELATIONAL-PERSISTENCE-READBACK-1.0",
        )
        self.assertTrue(
            run["contracts"][
                "persistence_readback_all_committed_state_reread"
            ]
        )
        self.assertTrue(
            run["contracts"]["persistence_readback_fail_closed"]
        )
        self.assertFalse(
            run["contracts"][
                "persistence_readback_health_reconciliation_owned_by_transaction_61"
            ]
        )

    def test_post_commit_readback_blocks_tampered_committed_state(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._verify_persistence_readback

        def corrupt_then_verify(**kwargs):
            with self.store.connect() as con:
                con.execute(
                    """
                    UPDATE relational_committed_component_state
                    SET component_sha256=?
                    WHERE relation_id=?
                      AND component_key='staged_runtime_state'
                    """,
                    ("0" * 64, self.relation_id),
                )
            return original(**kwargs)

        runtime._verify_persistence_readback = corrupt_then_verify

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-READBACK-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            readback = con.execute(
                """
                SELECT * FROM relational_persistence_readbacks
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            prepare = con.execute(
                """
                SELECT * FROM relational_persistence_prepares
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            head = con.execute(
                """
                SELECT status FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            health_stage_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit'
                  AND stage='RECONCILE_HEALTH'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            writeback_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='WRITEBACK'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            readback_stage = con.execute(
                """
                SELECT status,detail_json
                FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit'
                  AND stage='READBACK_VERIFY_ALL'
                """,
                (failed["run_id"],),
            ).fetchone()

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-PERSISTENCE-READBACK-001",
        )
        self.assertEqual(head["status"], "PERSISTENCE_READBACK_BLOCKED")
        self.assertEqual(readback["status"], "BLOCKED")
        failures = __import__("json").loads(
            readback["failures_json"]
        )
        self.assertIn(
            "component_hashes_match_commit",
            failures,
        )
        self.assertEqual(prepare["status"], "READBACK_BLOCKED")
        self.assertEqual(prepare["readback_verified"], 0)
        self.assertEqual(readback_stage["status"], "BLOCKED")
        detail = __import__("json").loads(
            readback_stage["detail_json"]
        )
        self.assertFalse(detail["readback_verified"])
        self.assertEqual(health_stage_count, 0)
        self.assertEqual(writeback_count, 0)

    def test_post_commit_health_reconciles_verified_components(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        health = metadata["health_reconciliation"]
        readback = metadata["persistence_readback"]
        transaction = metadata["persistence_transaction"]
        expected_components = [
            "staged_event_ledger",
            "staged_event_register",
            "staged_timeline_index",
            "staged_temporal_learning",
            "staged_feature_state",
            "staged_daily_state",
            "staged_runtime_state",
            "staged_health_state",
        ]

        self.assertEqual(
            health["schema"],
            "MSC-RELATIONAL-HEALTH-RECONCILIATION-1.0",
        )
        self.assertEqual(health["owner"], "HealthReconciler")
        self.assertEqual(health["status"], "PASS")
        self.assertTrue(health["health_reconciled"])
        self.assertEqual(health["failures"], [])
        self.assertIsNone(health["error_code"])
        self.assertTrue(all(health["checks"].values()))
        self.assertEqual(
            health["readback_id"],
            readback["readback_id"],
        )
        self.assertEqual(
            health["transaction_id"],
            transaction["transaction_id"],
        )
        self.assertEqual(
            set(health["component_statuses"]),
            set(expected_components),
        )
        self.assertTrue(
            all(
                status == "PASS_VERIFIED_READBACK"
                for status in health[
                    "component_statuses"
                ].values()
            )
        )
        self.assertTrue(
            health["checks"][
                "no_verified_pending_contradiction"
            ]
        )
        self.assertEqual(
            set(health["pending_live_validation"]),
            {
                "automatic_next_day_rollover",
                "automatic_new_event_writeback",
                "automatic_eod_head_promotion_readback",
            },
        )
        self.assertTrue(
            all(
                status == "PENDING_LIVE_VALIDATION"
                for status in health[
                    "pending_live_validation"
                ].values()
            )
        )
        self.assertTrue(
            health["metadata"]["health_state_reread_performed"]
        )
        self.assertTrue(
            health["metadata"]["runtime_state_reread_performed"]
        )
        self.assertFalse(
            health["metadata"]["receipt_coherence_reconciled"]
        )
        self.assertEqual(len(health["reconciliation_sha256"]), 64)

        health_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "post_commit"
            and item["stage"] == "RECONCILE_HEALTH"
        )
        readback_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "post_commit"
            and item["stage"] == "READBACK_VERIFY_ALL"
        )
        self.assertEqual(health_stage["ordinal"], 10)
        self.assertEqual(health_stage["status"], "PASS")
        self.assertEqual(health_stage["detail"], health)
        self.assertLessEqual(
            readback_stage["created_at"],
            health_stage["created_at"],
        )

        with self.store.connect() as con:
            durable = con.execute(
                """
                SELECT * FROM relational_health_reconciliations
                WHERE reconciliation_id=? AND run_id=?
                """,
                (
                    health["reconciliation_id"],
                    run["run"]["run_id"],
                ),
            ).fetchone()
        self.assertIsNotNone(durable)
        self.assertEqual(durable["status"], "PASS")
        self.assertIsNone(durable["error_code"])
        self.assertEqual(
            durable["reconciliation_sha256"],
            health["reconciliation_sha256"],
        )

        self.assertEqual(
            run["verification"]["checks"][
                "health_reconciliation_schema"
            ],
            "MSC-RELATIONAL-HEALTH-RECONCILIATION-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "health_reconciliation_status"
            ],
            "PASS",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "health_reconciliation_failure_count"
            ],
            0,
        )
        self.assertTrue(
            run["verification"]["checks"][
                "health_no_verified_pending_contradiction"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "persistence_readback_health_reconciliation_owned_by_transaction_61"
            ]
        )
        self.assertEqual(
            run["contracts"]["health_reconciliation_schema"],
            "MSC-RELATIONAL-HEALTH-RECONCILIATION-1.0",
        )
        self.assertEqual(
            run["contracts"]["health_reconciliation_owner"],
            "HealthReconciler",
        )
        self.assertTrue(
            run["contracts"][
                "health_reconciliation_forbids_verified_pending_contradiction"
            ]
        )

    def test_post_commit_health_blocks_verified_pending_contradiction(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._post_commit_health_statuses

        def contradictory_statuses(verified_components):
            statuses, pending_live = original(verified_components)
            statuses["staged_health_state"] = "PENDING_VALIDATION"
            return statuses, pending_live

        runtime._post_commit_health_statuses = contradictory_statuses

        with self.assertRaisesRegex(
            RuntimeError,
            "GE2-STATE-RECONCILE-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            health = con.execute(
                """
                SELECT * FROM relational_health_reconciliations
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            head = con.execute(
                """
                SELECT status FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            health_stage = con.execute(
                """
                SELECT status,detail_json
                FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit'
                  AND stage='RECONCILE_HEALTH'
                """,
                (failed["run_id"],),
            ).fetchone()
            final_stage_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit'
                  AND stage='WRITE_FINAL_RUN_RECEIPT'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            writeback_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='WRITEBACK'
                """,
                (failed["run_id"],),
            ).fetchone()[0]

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "GE2-STATE-RECONCILE-001",
        )
        self.assertEqual(
            head["status"],
            "HEALTH_RECONCILIATION_BLOCKED",
        )
        self.assertEqual(health["status"], "BLOCKED")
        self.assertEqual(
            health["error_code"],
            "GE2-STATE-RECONCILE-001",
        )
        component_statuses = __import__("json").loads(
            health["component_statuses_json"]
        )
        self.assertEqual(
            component_statuses["staged_health_state"],
            "PENDING_VALIDATION",
        )
        failures = __import__("json").loads(
            health["failures_json"]
        )
        self.assertIn(
            "all_verified_components_pass_verified_readback",
            failures,
        )
        self.assertIn(
            "no_verified_pending_contradiction",
            failures,
        )
        self.assertEqual(health_stage["status"], "BLOCKED")
        stage_detail = __import__("json").loads(
            health_stage["detail_json"]
        )
        self.assertFalse(stage_detail["health_reconciled"])
        self.assertEqual(
            stage_detail["error_code"],
            "GE2-STATE-RECONCILE-001",
        )
        self.assertEqual(final_stage_count, 0)
        self.assertEqual(writeback_count, 0)

    def test_final_receipt_coherence_reconciles_runtime_and_writeback_pointers(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        coherence = metadata["receipt_coherence"]
        receipt_id = run["run"]["writeback_receipt_id"]

        self.assertEqual(
            coherence["schema"],
            "MSC-RELATIONAL-RECEIPT-COHERENCE-1.0",
        )
        self.assertEqual(coherence["owner"], "ReceiptReconciler")
        self.assertEqual(coherence["status"], "PASS")
        self.assertTrue(coherence["coherent"])
        self.assertEqual(coherence["failures"], [])
        self.assertIsNone(coherence["error_code"])
        self.assertTrue(all(coherence["checks"].values()))
        self.assertEqual(coherence["receipt_id"], receipt_id)
        self.assertEqual(
            coherence["runtime_latest_verified_receipt"],
            receipt_id,
        )
        self.assertEqual(
            coherence["writeback_latest_commit_receipt_id"],
            receipt_id,
        )
        self.assertTrue(
            coherence["checks"][
                "runtime_latest_verified_receipt_equals_writeback_latest_commit_receipt_id"
            ]
        )
        self.assertFalse(
            coherence["metadata"]["persistence_journal_written"]
        )
        self.assertEqual(
            coherence["metadata"]["persistence_journal_owner"],
            "transaction 63",
        )
        self.assertEqual(len(coherence["coherence_sha256"]), 64)

        final_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "post_commit"
            and item["stage"] == "WRITE_FINAL_RUN_RECEIPT"
        )
        self.assertEqual(final_stage["ordinal"], 11)
        self.assertEqual(final_stage["status"], "PASS")
        self.assertEqual(final_stage["detail"], coherence)

        writeback_receipt = next(
            item
            for item in run["receipts"]
            if item["receipt_kind"] == "WRITEBACK"
        )
        self.assertEqual(writeback_receipt["status"], "PASS")
        self.assertEqual(
            writeback_receipt["receipt_id"],
            receipt_id,
        )
        self.assertEqual(
            writeback_receipt["payload"]["receipt_coherence"],
            coherence,
        )

        with self.store.connect() as con:
            durable = con.execute(
                """
                SELECT * FROM relational_receipt_coherences
                WHERE coherence_id=? AND run_id=?
                """,
                (
                    coherence["coherence_id"],
                    run["run"]["run_id"],
                ),
            ).fetchone()
            head = con.execute(
                """
                SELECT latest_writeback_receipt_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
        self.assertIsNotNone(durable)
        self.assertEqual(durable["status"], "PASS")
        self.assertEqual(
            durable["coherence_sha256"],
            coherence["coherence_sha256"],
        )
        self.assertEqual(
            head["latest_writeback_receipt_id"],
            receipt_id,
        )
        self.assertEqual(head["status"], "PASS_VERIFIED_READBACK")

        self.assertEqual(
            run["verification"]["checks"][
                "receipt_coherence_schema"
            ],
            "MSC-RELATIONAL-RECEIPT-COHERENCE-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "receipt_coherence_status"
            ],
            "PASS",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "receipt_coherence_failure_count"
            ],
            0,
        )
        self.assertTrue(
            run["verification"]["checks"][
                "runtime_latest_verified_receipt_matches_writeback_latest_commit_receipt"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "persistence_transaction_receipt_coherence_owned_by_transaction_62"
            ]
        )
        self.assertEqual(
            run["contracts"]["receipt_coherence_schema"],
            "MSC-RELATIONAL-RECEIPT-COHERENCE-1.0",
        )
        self.assertEqual(
            run["contracts"]["receipt_coherence_owner"],
            "ReceiptReconciler",
        )
        self.assertTrue(
            run["contracts"][
                "receipt_coherence_source_invariant_enforced"
            ]
        )
        self.assertTrue(
            run["contracts"]["receipt_coherence_fail_closed"]
        )

    def test_final_receipt_coherence_blocks_stale_runtime_receipt_pointer(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._reconcile_receipt_coherence

        def stale_runtime_pointer(**kwargs):
            with self.store.connect() as con:
                con.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET writeback_receipt_id='stale-runtime-receipt'
                    WHERE run_id=? AND relation_id=?
                    """,
                    (
                        kwargs["run_id"],
                        kwargs["relation_id"],
                    ),
                )
            return original(**kwargs)

        runtime._reconcile_receipt_coherence = stale_runtime_pointer

        with self.assertRaisesRegex(
            RuntimeError,
            "GE2-RECEIPT-COHERENCE-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            coherence = con.execute(
                """
                SELECT * FROM relational_receipt_coherences
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            head = con.execute(
                """
                SELECT latest_writeback_receipt_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            receipt = con.execute(
                """
                SELECT * FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='WRITEBACK'
                """,
                (failed["run_id"],),
            ).fetchone()
            final_stage = con.execute(
                """
                SELECT status,detail_json
                FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit'
                  AND stage='WRITE_FINAL_RUN_RECEIPT'
                """,
                (failed["run_id"],),
            ).fetchone()

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "GE2-RECEIPT-COHERENCE-001",
        )
        self.assertEqual(
            failed["writeback_receipt_id"],
            "stale-runtime-receipt",
        )
        self.assertEqual(
            head["status"],
            "RECEIPT_COHERENCE_BLOCKED",
        )
        self.assertNotEqual(
            head["latest_writeback_receipt_id"],
            failed["writeback_receipt_id"],
        )
        self.assertEqual(coherence["status"], "BLOCKED")
        self.assertEqual(
            coherence["error_code"],
            "GE2-RECEIPT-COHERENCE-001",
        )
        failures = __import__("json").loads(
            coherence["failures_json"]
        )
        self.assertIn(
            "runtime_state_points_to_receipt",
            failures,
        )
        self.assertIn(
            "runtime_latest_verified_receipt_equals_writeback_latest_commit_receipt_id",
            failures,
        )
        self.assertEqual(receipt["status"], "BLOCKED")
        payload = __import__("json").loads(receipt["payload_json"])
        self.assertEqual(
            payload["receipt_coherence"]["status"],
            "BLOCKED",
        )
        self.assertEqual(final_stage["status"], "BLOCKED")
        stage_detail = __import__("json").loads(
            final_stage["detail_json"]
        )
        self.assertFalse(stage_detail["coherent"])
        self.assertEqual(
            stage_detail["error_code"],
            "GE2-RECEIPT-COHERENCE-001",
        )

    def test_persistence_journal_appends_commit_and_readback_records(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        metadata = run["run"]["metadata"]
        journal = metadata["persistence_journal"]
        transaction = metadata["persistence_transaction"]
        readback = metadata["persistence_readback"]
        health = metadata["health_reconciliation"]
        coherence = metadata["receipt_coherence"]
        receipt_id = run["run"]["writeback_receipt_id"]

        self.assertEqual(
            journal["schema"],
            "MSC-RELATIONAL-PERSISTENCE-JOURNAL-1.0",
        )
        self.assertEqual(journal["owner"], "Journal")
        self.assertEqual(journal["status"], "PASS")
        self.assertTrue(journal["append_only"])
        self.assertEqual(journal["entry_count"], 2)
        self.assertEqual(
            journal["record_types"],
            ["COMMIT_RECEIPT", "READBACK_VERIFICATION"],
        )
        self.assertEqual(
            journal["source_log"],
            "GE_Persistence_Journal.jsonl",
        )
        self.assertEqual(
            journal["source_write_receipt_error"],
            "GE2-WRITE-RECEIPT-001",
        )
        self.assertTrue(journal["retry_semantics_activated"])
        self.assertEqual(
            journal["retry_semantics_owner"],
            "Recovery",
        )

        commit_entry, verification_entry = journal["entries"]
        self.assertEqual(
            commit_entry["record_type"],
            "COMMIT_RECEIPT",
        )
        self.assertEqual(commit_entry["status"], "VERIFIED")
        self.assertEqual(commit_entry["receipt_id"], receipt_id)
        self.assertEqual(
            commit_entry["transaction_id"],
            transaction["transaction_id"],
        )
        self.assertIsNone(
            commit_entry["previous_entry_sha256"]
        )
        self.assertEqual(commit_entry["sequence"], 1)
        self.assertEqual(len(commit_entry["entry_sha256"]), 64)
        self.assertEqual(
            commit_entry["record"]["commit_receipt_id"],
            receipt_id,
        )
        self.assertEqual(
            commit_entry["record"]["transaction_sha256"],
            transaction["transaction_sha256"],
        )
        self.assertEqual(
            commit_entry["record"]["readback_sha256"],
            readback["readback_sha256"],
        )
        self.assertEqual(
            commit_entry["record"]["reconciliation_sha256"],
            health["reconciliation_sha256"],
        )
        self.assertEqual(
            commit_entry["record"]["coherence_sha256"],
            coherence["coherence_sha256"],
        )
        self.assertEqual(
            set(commit_entry["record"]["remaining_live_gates"]),
            set(health["pending_live_validation"]),
        )
        self.assertEqual(
            commit_entry["record"]["writes"][:8],
            transaction["applied_components"],
        )

        self.assertEqual(
            verification_entry["record_type"],
            "READBACK_VERIFICATION",
        )
        self.assertEqual(
            verification_entry["status"],
            "VERIFIED",
        )
        self.assertEqual(
            verification_entry["sequence"],
            commit_entry["sequence"] + 1,
        )
        self.assertEqual(
            verification_entry["previous_entry_sha256"],
            commit_entry["entry_sha256"],
        )
        self.assertEqual(
            verification_entry["record"][
                "verifies_commit_receipt_id"
            ],
            receipt_id,
        )
        self.assertEqual(
            verification_entry["record"]["commit_entry_id"],
            commit_entry["entry_id"],
        )
        self.assertEqual(
            verification_entry["record"][
                "commit_entry_sha256"
            ],
            commit_entry["entry_sha256"],
        )
        self.assertTrue(
            all(
                verification_entry["record"]["checks"].values()
            )
        )
        self.assertEqual(
            journal["latest_sequence"],
            verification_entry["sequence"],
        )
        self.assertEqual(
            journal["latest_entry_sha256"],
            verification_entry["entry_sha256"],
        )

        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM relational_persistence_journal
                WHERE run_id=? AND relation_id=?
                ORDER BY sequence
                """,
                (
                    run["run"]["run_id"],
                    self.relation_id,
                ),
            ).fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["record_type"], "COMMIT_RECEIPT")
        self.assertEqual(
            rows[1]["record_type"],
            "READBACK_VERIFICATION",
        )
        self.assertEqual(
            rows[1]["previous_entry_sha256"],
            rows[0]["entry_sha256"],
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_journal_schema"
            ],
            "MSC-RELATIONAL-PERSISTENCE-JOURNAL-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_journal_status"
            ],
            "PASS",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_journal_entry_count"
            ],
            2,
        )
        self.assertFalse(
            run["contracts"][
                "persistence_transaction_full_journal_owned_by_transaction_63"
            ]
        )
        self.assertEqual(
            run["contracts"]["persistence_journal_schema"],
            "MSC-RELATIONAL-PERSISTENCE-JOURNAL-1.0",
        )
        self.assertEqual(
            run["contracts"]["persistence_journal_owner"],
            "Journal",
        )
        self.assertTrue(
            run["contracts"]["persistence_journal_append_only"]
        )
        self.assertTrue(
            run["contracts"][
                "persistence_journal_hash_chain_required"
            ]
        )

    def test_persistence_journal_preserves_prior_run_chain(self):
        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        first_journal = first["run"]["metadata"][
            "persistence_journal"
        ]
        second_journal = second["run"]["metadata"][
            "persistence_journal"
        ]

        self.assertEqual(
            [entry["sequence"] for entry in first_journal["entries"]],
            [1, 2],
        )
        self.assertEqual(
            [entry["sequence"] for entry in second_journal["entries"]],
            [3, 4],
        )
        self.assertEqual(
            second_journal["entries"][0][
                "previous_entry_sha256"
            ],
            first_journal["latest_entry_sha256"],
        )
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT sequence,entry_sha256,previous_entry_sha256
                FROM relational_persistence_journal
                WHERE relation_id=?
                ORDER BY sequence
                """,
                (self.relation_id,),
            ).fetchall()
        self.assertEqual([row["sequence"] for row in rows], [1, 2, 3, 4])
        self.assertEqual(
            rows[2]["previous_entry_sha256"],
            rows[1]["entry_sha256"],
        )

    def test_persistence_journal_partial_append_fails_run_but_preserves_commit_record(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._insert_persistence_journal_record
        calls = {"count": 0}

        def fail_second_record(**kwargs):
            calls["count"] += 1
            if calls["count"] == 2:
                raise RuntimeError("forced journal verification append failure")
            return original(**kwargs)

        runtime._insert_persistence_journal_record = fail_second_record

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-JOURNAL-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT status,latest_writeback_receipt_id
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            rows = con.execute(
                """
                SELECT * FROM relational_persistence_journal
                WHERE run_id=?
                ORDER BY sequence
                """,
                (failed["run_id"],),
            ).fetchall()
            receipt = con.execute(
                """
                SELECT * FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='WRITEBACK'
                """,
                (failed["run_id"],),
            ).fetchone()

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-PERSISTENCE-JOURNAL-001",
        )
        self.assertEqual(
            head["status"],
            "PERSISTENCE_JOURNAL_BLOCKED",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["record_type"], "COMMIT_RECEIPT")
        self.assertEqual(rows[0]["status"], "VERIFIED")
        self.assertEqual(receipt["status"], "PASS")
        self.assertEqual(
            receipt["receipt_id"],
            head["latest_writeback_receipt_id"],
        )

    def test_persistence_journal_tamper_invalidates_consistency(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        run_id = run["run"]["run_id"]
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT entry_id,record_json
                FROM relational_persistence_journal
                WHERE run_id=? AND record_type='READBACK_VERIFICATION'
                """,
                (run_id,),
            ).fetchone()
            payload = __import__("json").loads(row["record_json"])
            payload["status"] = "TAMPERED"
            con.execute(
                """
                UPDATE relational_persistence_journal
                SET record_json=?
                WHERE entry_id=?
                """,
                (
                    __import__("json").dumps(
                        payload,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    row["entry_id"],
                ),
            )

        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run_id,
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "MSC-RC-PERSISTENCE-JOURNAL-001",
            verification["errors"],
        )

    def test_idempotent_retry_replays_committed_decision_without_double_apply(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._insert_persistence_journal_record
        calls = {"count": 0}

        def fail_second_record(**kwargs):
            calls["count"] += 1
            if calls["count"] == 2:
                raise RuntimeError(
                    "forced journal verification append failure"
                )
            return original(**kwargs)

        runtime._insert_persistence_journal_record = fail_second_record

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-JOURNAL-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            tx = con.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            identity = con.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            transaction_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            journal_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            committed_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_committed_component_state
                WHERE relation_id=? AND transaction_id=?
                """,
                (self.relation_id, tx["transaction_id"]),
            ).fetchone()[0]

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(tx["decision"], "COMMIT")
        self.assertIsNotNone(identity)
        self.assertEqual(
            identity["durable_decision"],
            "COMMIT",
        )
        self.assertEqual(journal_count_before, 1)
        self.assertEqual(committed_count_before, 8)

        first_retry = runtime.retry_persistence(
            run_id=failed["run_id"],
            idempotency_key=identity["idempotency_key"],
        )
        second_retry = runtime.retry_persistence(
            run_id=failed["run_id"],
            idempotency_key=identity["idempotency_key"],
        )

        self.assertEqual(first_retry, second_retry)
        self.assertEqual(
            first_retry["schema"],
            "MSC-RELATIONAL-PERSISTENCE-RETRY-1.0",
        )
        self.assertEqual(first_retry["owner"], "Recovery")
        self.assertEqual(
            first_retry["durable_decision"],
            "COMMIT",
        )
        self.assertEqual(
            first_retry["outcome"],
            "IDEMPOTENT_COMMIT_REPLAY_RECOVERY_PENDING",
        )
        self.assertFalse(first_retry["transaction_reapplied"])
        self.assertFalse(
            first_retry["component_mutation_applied"]
        )
        self.assertFalse(
            first_retry["participant_notifications_replayed"]
        )
        self.assertEqual(first_retry["transaction_rows_added"], 0)
        self.assertEqual(first_retry["journal_entries_added"], 0)
        self.assertEqual(
            first_retry["journal_entry_count_observed"],
            1,
        )
        self.assertTrue(first_retry["journal_transaction_match"])
        self.assertEqual(
            first_retry["committed_components_currently_bound"],
            8,
        )
        self.assertFalse(
            first_retry["crash_recovery_completed"]
        )
        self.assertEqual(
            first_retry["crash_recovery_owner"],
            "transaction 65",
        )
        self.assertEqual(len(first_retry["result_sha256"]), 64)

        with self.store.connect() as con:
            transaction_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            journal_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            committed_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_committed_component_state
                WHERE relation_id=? AND transaction_id=?
                """,
                (self.relation_id, tx["transaction_id"]),
            ).fetchone()[0]
            retry_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_retries
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]

        self.assertEqual(
            transaction_count_after,
            transaction_count_before,
        )
        self.assertEqual(
            journal_count_after,
            journal_count_before,
        )
        self.assertEqual(
            committed_count_after,
            committed_count_before,
        )
        self.assertEqual(retry_count, 1)

    def test_idempotent_retry_replays_abort_without_reapplying_transaction(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._upsert_committed_component_state
        calls = []

        def fail_after_write(connection, **kwargs):
            original(connection, **kwargs)
            calls.append(kwargs["component_key"])
            if len(calls) == 2:
                raise RuntimeError("forced atomic persistence fault")

        runtime._upsert_committed_component_state = fail_after_write

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-COMMIT-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            identity = con.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            journal_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            committed_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_committed_component_state
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]

        self.assertIsNotNone(identity)
        self.assertEqual(
            identity["durable_decision"],
            "ABORT",
        )
        retry = runtime.retry_persistence(
            run_id=failed["run_id"],
            idempotency_key=identity["idempotency_key"],
        )
        self.assertEqual(
            retry["outcome"],
            "IDEMPOTENT_ABORT_REPLAY",
        )
        self.assertEqual(retry["durable_decision"], "ABORT")
        self.assertFalse(retry["transaction_reapplied"])
        self.assertFalse(retry["component_mutation_applied"])
        self.assertEqual(retry["transaction_rows_added"], 0)
        self.assertEqual(retry["journal_entries_added"], 0)
        self.assertEqual(
            retry["journal_entry_count_observed"],
            0,
        )
        self.assertFalse(retry["crash_recovery_completed"])

        with self.store.connect() as con:
            journal_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            committed_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_committed_component_state
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]

        self.assertEqual(journal_count_after, journal_count_before)
        self.assertEqual(
            committed_count_after,
            committed_count_before,
        )

    def test_idempotent_retry_rejects_wrong_key_without_side_effects(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        run_id = run["run"]["run_id"]
        with self.store.connect() as con:
            retry_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_retries
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]
            tx_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]
            journal_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-RETRY-001",
        ):
            self.runtime.retry_persistence(
                run_id=run_id,
                idempotency_key="wrong-idempotency-key",
            )

        with self.store.connect() as con:
            retry_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_retries
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]
            tx_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]
            journal_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]

        self.assertEqual(retry_count_after, retry_count_before)
        self.assertEqual(tx_count_after, tx_count_before)
        self.assertEqual(
            journal_count_after,
            journal_count_before,
        )

    def test_successful_run_registers_retry_identity_without_performing_retry(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        tx = run["run"]["metadata"]["persistence_transaction"]
        with self.store.connect() as con:
            identity = con.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE run_id=?
                """,
                (run["run"]["run_id"],),
            ).fetchone()
            retry_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_retries
                WHERE run_id=?
                """,
                (run["run"]["run_id"],),
            ).fetchone()[0]

        self.assertIsNotNone(identity)
        self.assertEqual(
            identity["idempotency_key"],
            tx["idempotency_key"],
        )
        self.assertEqual(
            identity["transaction_id"],
            tx["transaction_id"],
        )
        self.assertEqual(identity["durable_decision"], "COMMIT")
        self.assertEqual(retry_count, 0)
        self.assertEqual(
            tx["retry_schema"],
            "MSC-RELATIONAL-PERSISTENCE-RETRY-1.0",
        )
        self.assertTrue(
            tx["metadata"]["retry_semantics_activated"]
        )
        self.assertEqual(
            tx["metadata"]["retry_owner"],
            "Recovery",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_retry_schema"
            ],
            "MSC-RELATIONAL-PERSISTENCE-RETRY-1.0",
        )
        self.assertTrue(
            run["verification"]["checks"][
                "persistence_idempotency_key_registered"
            ]
        )
        self.assertEqual(
            run["verification"]["checks"][
                "persistence_idempotency_decision"
            ],
            "COMMIT",
        )
        self.assertFalse(
            run["contracts"][
                "persistence_journal_retry_owned_by_transaction_64"
            ]
        )
        self.assertEqual(
            run["contracts"]["persistence_retry_owner"],
            "Recovery",
        )
        self.assertTrue(
            run["contracts"][
                "persistence_retry_never_reapplies_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "persistence_retry_duplicate_request_returns_same_result"
            ]
        )

    def test_crash_recovery_resumes_committed_run_from_durable_decision(self):
        runtime = RelationalRuntimeController(self.store)
        original_readback = runtime._verify_persistence_readback
        crashed = {"done": False}

        def crash_before_readback(**kwargs):
            if not crashed["done"]:
                crashed["done"] = True
                raise RuntimeError(
                    "simulated crash after durable COMMIT"
                )
            return original_readback(**kwargs)

        runtime._verify_persistence_readback = crash_before_readback

        with self.assertRaisesRegex(
            RuntimeError,
            "simulated crash after durable COMMIT",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            interrupted = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            tx = con.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()
            identity = con.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()
            readback_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_readbacks
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()[0]
            journal_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()[0]

        self.assertEqual(tx["decision"], "COMMIT")
        self.assertEqual(tx["status"], "COMMITTED")
        self.assertIsNotNone(identity)
        self.assertEqual(identity["durable_decision"], "COMMIT")
        self.assertEqual(readback_count, 0)
        self.assertEqual(journal_count, 0)

        retry = runtime.retry_persistence(
            run_id=interrupted["run_id"],
            idempotency_key=identity["idempotency_key"],
        )
        self.assertEqual(
            retry["outcome"],
            "IDEMPOTENT_COMMIT_REPLAY_RECOVERY_PENDING",
        )
        self.assertFalse(retry["crash_recovery_completed"])

        recovery = runtime.recover_persistence(
            run_id=interrupted["run_id"],
            idempotency_key=identity["idempotency_key"],
        )
        duplicate = runtime.recover_persistence(
            run_id=interrupted["run_id"],
            idempotency_key=identity["idempotency_key"],
        )
        self.assertEqual(recovery, duplicate)
        self.assertEqual(
            recovery["schema"],
            "MSC-RELATIONAL-PERSISTENCE-RECOVERY-1.0",
        )
        self.assertEqual(
            recovery["owner"],
            "RecoveryCoordinator",
        )
        self.assertTrue(recovery["completed"])
        self.assertEqual(
            recovery["durable_decision"],
            "COMMIT",
        )
        self.assertEqual(
            recovery["outcome"],
            "CRASH_RECOVERY_COMMIT_COMPLETED",
        )
        self.assertFalse(recovery["transaction_reapplied"])
        self.assertFalse(
            recovery["durable_decision_rewritten"]
        )
        self.assertFalse(recovery["raw_evidence_mutated"])
        self.assertFalse(recovery["formal_eod_mutated"])
        self.assertEqual(
            recovery["formal_eod_owner"],
            "transaction 66",
        )
        self.assertIn(
            "READBACK_VERIFY",
            recovery["recovery_steps"],
        )
        self.assertIn(
            "RECONCILE_HEALTH",
            recovery["recovery_steps"],
        )
        self.assertIn(
            "WRITE_FINAL_RUN_RECEIPT",
            recovery["recovery_steps"],
        )
        self.assertIn(
            "RECONCILE_RECEIPT_COHERENCE",
            recovery["recovery_steps"],
        )
        self.assertIn(
            "APPEND_PERSISTENCE_JOURNAL",
            recovery["recovery_steps"],
        )
        self.assertIn(
            "VERIFY_RECOVERED_RUNTIME",
            recovery["recovery_steps"],
        )

        with self.store.connect() as con:
            recovered_run = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()
            head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            recovery_row = con.execute(
                """
                SELECT * FROM relational_persistence_recoveries
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()
            transaction_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()[0]
            journal_rows = con.execute(
                """
                SELECT * FROM relational_persistence_journal
                WHERE run_id=? ORDER BY sequence
                """,
                (interrupted["run_id"],),
            ).fetchall()
            retry_row = con.execute(
                """
                SELECT result_json
                FROM relational_persistence_retries
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()

        self.assertEqual(recovered_run["status"], "PASS")
        self.assertIsNone(recovered_run["error_code"])
        self.assertEqual(
            head["status"],
            "PASS_VERIFIED_READBACK",
        )
        self.assertEqual(transaction_count, 1)
        self.assertEqual(len(journal_rows), 2)
        self.assertEqual(
            [row["record_type"] for row in journal_rows],
            ["COMMIT_RECEIPT", "READBACK_VERIFICATION"],
        )
        self.assertEqual(recovery_row["completed"], 1)
        updated_retry = __import__("json").loads(
            retry_row["result_json"]
        )
        self.assertTrue(
            updated_retry["crash_recovery_completed"]
        )
        self.assertEqual(
            updated_retry["crash_recovery_id"],
            recovery["recovery_id"],
        )
        verification = runtime.verify_consistency(
            self.relation_id,
            run_id=interrupted["run_id"],
        )
        self.assertTrue(verification["ok"])

    def test_crash_recovery_completes_partial_journal_without_duplicate_commit_record(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._insert_persistence_journal_record
        calls = {"count": 0}

        def fail_second_record(**kwargs):
            calls["count"] += 1
            if calls["count"] == 2:
                raise RuntimeError(
                    "forced journal verification append failure"
                )
            return original(**kwargs)

        runtime._insert_persistence_journal_record = fail_second_record

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-JOURNAL-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            identity = con.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            before = con.execute(
                """
                SELECT * FROM relational_persistence_journal
                WHERE run_id=? ORDER BY sequence
                """,
                (failed["run_id"],),
            ).fetchall()

        self.assertEqual(len(before), 1)
        commit_entry_id = before[0]["entry_id"]
        commit_entry_hash = before[0]["entry_sha256"]

        recovery = runtime.recover_persistence(
            run_id=failed["run_id"],
            idempotency_key=identity["idempotency_key"],
        )
        self.assertEqual(
            recovery["outcome"],
            "CRASH_RECOVERY_COMMIT_COMPLETED",
        )
        self.assertIn(
            "COMPLETE_PERSISTENCE_JOURNAL",
            recovery["recovery_steps"],
        )
        self.assertNotIn(
            "APPEND_PERSISTENCE_JOURNAL",
            recovery["recovery_steps"],
        )

        with self.store.connect() as con:
            after = con.execute(
                """
                SELECT * FROM relational_persistence_journal
                WHERE run_id=? ORDER BY sequence
                """,
                (failed["run_id"],),
            ).fetchall()
        self.assertEqual(len(after), 2)
        self.assertEqual(after[0]["entry_id"], commit_entry_id)
        self.assertEqual(
            after[0]["entry_sha256"],
            commit_entry_hash,
        )
        self.assertEqual(
            after[1]["record_type"],
            "READBACK_VERIFICATION",
        )
        self.assertEqual(
            after[1]["previous_entry_sha256"],
            commit_entry_hash,
        )

    def test_crash_recovery_finalizes_durable_abort_without_participant_apply(self):
        runtime = RelationalRuntimeController(self.store)
        original_upsert = runtime._upsert_committed_component_state
        original_commit = (
            runtime._commit_or_abort_persistence_transaction
        )
        calls = []

        def force_abort(connection, **kwargs):
            original_upsert(connection, **kwargs)
            calls.append(kwargs["component_key"])
            if len(calls) == 2:
                raise RuntimeError("forced atomic persistence fault")

        def crash_after_durable_abort(**kwargs):
            prepare, validation, transaction = original_commit(
                **kwargs
            )
            if transaction["decision"] == "ABORT":
                raise RuntimeError(
                    "simulated crash after durable ABORT"
                )
            return prepare, validation, transaction

        runtime._upsert_committed_component_state = force_abort
        runtime._commit_or_abort_persistence_transaction = (
            crash_after_durable_abort
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "simulated crash after durable ABORT",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            interrupted = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            tx = con.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()
            identity = con.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()
            committed_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_committed_component_state
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
            journal_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()[0]

        self.assertEqual(tx["decision"], "ABORT")
        self.assertEqual(tx["status"], "ABORTED")
        self.assertEqual(committed_before, 0)
        self.assertEqual(journal_before, 0)

        recovery = runtime.recover_persistence(
            run_id=interrupted["run_id"],
            idempotency_key=identity["idempotency_key"],
        )
        self.assertEqual(
            recovery["durable_decision"],
            "ABORT",
        )
        self.assertEqual(
            recovery["outcome"],
            "CRASH_RECOVERY_ABORT_COMPLETED",
        )
        self.assertEqual(
            recovery["recovery_steps"],
            [
                "FINALIZE_DURABLE_ABORT_WITHOUT_PARTICIPANT_APPLY"
            ],
        )
        self.assertFalse(recovery["transaction_reapplied"])

        with self.store.connect() as con:
            recovered_run = con.execute(
                """
                SELECT status,error_code
                FROM relational_runtime_runs
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()
            head = con.execute(
                """
                SELECT status FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            committed_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_committed_component_state
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
            journal_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (interrupted["run_id"],),
            ).fetchone()[0]

        self.assertEqual(recovered_run["status"], "FAIL")
        self.assertEqual(
            recovered_run["error_code"],
            "MSC-RC-PERSISTENCE-COMMIT-001",
        )
        self.assertEqual(head["status"], "PERSISTENCE_ABORTED")
        self.assertEqual(committed_after, 0)
        self.assertEqual(journal_after, 0)

    def test_crash_recovery_rejects_wrong_identity_without_mutation(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        run_id = run["run"]["run_id"]
        with self.store.connect() as con:
            recovery_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_recoveries
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]
            journal_count_before = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-RECOVERY-001",
        ):
            self.runtime.recover_persistence(
                run_id=run_id,
                idempotency_key="wrong-recovery-key",
            )

        with self.store.connect() as con:
            recovery_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_recoveries
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]
            journal_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_journal
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]
        self.assertEqual(
            recovery_count_after,
            recovery_count_before,
        )
        self.assertEqual(
            journal_count_after,
            journal_count_before,
        )

    def test_atomic_persistence_abort_rolls_back_component_state(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._upsert_committed_component_state
        calls = []

        def fail_after_write(connection, **kwargs):
            original(connection, **kwargs)
            calls.append(kwargs["component_key"])
            if len(calls) == 2:
                raise RuntimeError("forced atomic persistence fault")

        runtime._upsert_committed_component_state = fail_after_write

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-COMMIT-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            tx = con.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            prepare = con.execute(
                """
                SELECT * FROM relational_persistence_prepares
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()
            committed_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_committed_component_state
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
            post_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            writeback_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='WRITEBACK'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            head = con.execute(
                """
                SELECT status FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-PERSISTENCE-COMMIT-001",
        )
        self.assertEqual(head["status"], "PERSISTENCE_ABORTED")
        self.assertEqual(tx["decision"], "ABORT")
        self.assertEqual(tx["status"], "ABORTED")
        self.assertEqual(
            tx["error_code"],
            "MSC-RC-PERSISTENCE-COMMIT-001",
        )
        self.assertEqual(
            __import__("json").loads(tx["applied_components_json"]),
            [],
        )
        self.assertEqual(
            __import__("json").loads(tx["before_state_json"]),
            __import__("json").loads(tx["after_state_json"]),
        )
        self.assertEqual(prepare["status"], "ABORTED")
        self.assertEqual(prepare["commit_decision"], "ABORT")
        self.assertEqual(prepare["commit_applied"], 0)
        self.assertEqual(committed_count, 0)
        self.assertEqual(post_count, 0)
        self.assertEqual(writeback_count, 0)

    def test_transactional_prepare_blocks_missing_required_staged_input(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._build_persistence_staged_writes

        def missing_health(**kwargs):
            staged = original(**kwargs)
            staged.pop("staged_health_state")
            return staged

        runtime._build_persistence_staged_writes = missing_health

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-PERSISTENCE-PREPARE-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            prepare_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_persistence_prepares
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            prepare_stage = con.execute(
                """
                SELECT * FROM relational_stage_results
                WHERE run_id=? AND phase='persistence'
                  AND stage='PREPARE'
                """,
                (failed["run_id"],),
            ).fetchone()
            post_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            analytic_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='analytic'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            writeback_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='WRITEBACK'
                """,
                (failed["run_id"],),
            ).fetchone()[0]

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-PERSISTENCE-PREPARE-001",
        )
        self.assertEqual(
            head["status"],
            "PERSISTENCE_PREPARE_BLOCKED",
        )
        self.assertEqual(prepare_count, 0)
        self.assertEqual(analytic_count, 16)
        self.assertEqual(post_count, 0)
        self.assertEqual(writeback_count, 0)
        self.assertEqual(prepare_stage["status"], "BLOCKED")
        detail = __import__("json").loads(
            prepare_stage["detail_json"]
        )
        self.assertEqual(
            detail["schema"],
            "MSC-RELATIONAL-PERSISTENCE-PREPARE-1.0",
        )
        self.assertEqual(
            detail["error_code"],
            "MSC-RC-PERSISTENCE-PREPARE-001",
        )
        self.assertEqual(
            detail["validation_status"],
            "NOT_RUN",
        )
        self.assertEqual(
            detail["commit_decision"],
            "UNDECIDED",
        )
        self.assertFalse(detail["commit_applied"])
        self.assertFalse(detail["readback_verified"])

    def test_analytics_boot_gate_blocks_tampered_receipt_before_registry(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._evaluate_analytics_boot_gate

        def tamper_then_evaluate(**kwargs):
            with self.store.connect() as con:
                row = con.execute(
                    """
                    SELECT payload_json
                    FROM relational_runtime_receipts
                    WHERE receipt_id=?
                    """,
                    (kwargs["boot_receipt_id"],),
                ).fetchone()
                payload = __import__("json").loads(
                    row["payload_json"]
                )
                payload["analytics_started_before_receipt"] = True
                con.execute(
                    """
                    UPDATE relational_runtime_receipts
                    SET payload_json=?
                    WHERE receipt_id=?
                    """,
                    (
                        __import__("json").dumps(
                            payload,
                            sort_keys=True,
                        ),
                        kwargs["boot_receipt_id"],
                    ),
                )
            return original(**kwargs)

        runtime._evaluate_analytics_boot_gate = tamper_then_evaluate

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-ANALYTICS-BOOT-GATE-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            receipt_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='BOOT'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            gate_stage = con.execute(
                """
                SELECT * FROM relational_stage_results
                WHERE run_id=? AND phase='boot_extension'
                  AND stage='ENFORCE_ANALYTICS_BOOT_GATE'
                """,
                (failed["run_id"],),
            ).fetchone()
            registry_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='boot_extension'
                  AND stage='LOAD_FEATURE_REGISTRY'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            analytic_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='analytic'
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            feature_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_feature_results
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-ANALYTICS-BOOT-GATE-001",
        )
        self.assertIsNotNone(failed["boot_receipt_id"])
        self.assertIsNone(failed["writeback_receipt_id"])
        self.assertEqual(receipt_count, 1)
        self.assertEqual(
            head["status"],
            "ANALYTICS_BOOT_GATE_BLOCKED",
        )
        self.assertEqual(registry_count, 0)
        self.assertEqual(analytic_count, 0)
        self.assertEqual(feature_count, 0)
        self.assertEqual(gate_stage["status"], "BLOCKED")
        detail = __import__("json").loads(
            gate_stage["detail_json"]
        )
        self.assertEqual(
            detail["schema"],
            "MSC-RELATIONAL-ANALYTICS-BOOT-GATE-1.0",
        )
        self.assertEqual(
            detail["error_code"],
            "MSC-RC-ANALYTICS-BOOT-GATE-001",
        )
        self.assertFalse(detail["analytics_allowed"])
        self.assertFalse(
            detail["checks"][
                "receipt_proves_no_preboot_analytics"
            ]
        )
        self.assertFalse(detail["analytics_started"])
        self.assertFalse(detail["feature_registry_loaded"])

    def test_boot_manifest_loads_first_and_persists_recovered_contract(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        manifest = run["run"]["metadata"]["boot_manifest"]

        self.assertEqual(
            manifest["schema"],
            "MSC-RELATIONAL-BOOT-MANIFEST-1.0",
        )
        self.assertEqual(manifest["owner"], "BootLoader")
        self.assertEqual(manifest["status"], "PASS")
        self.assertEqual(
            manifest["source_schema"],
            "LT-GE-BOOT-MANIFEST-1.4",
        )
        self.assertEqual(
            manifest["engine"],
            "Learning Thor Growth Engine V2.2",
        )
        self.assertEqual(
            manifest["invocation"],
            "Run Growth Engine V2.",
        )
        self.assertEqual(
            manifest["mode"],
            "DETERMINISTIC_COLD_START",
        )
        self.assertEqual(manifest["timezone"], "America/Chicago")
        self.assertEqual(
            set(manifest["runtime_services"]),
            {
                "DayRolloverManager",
                "CurrentHeadResolver",
                "FeatureRuntimeManager",
                "RuntimePersistenceManager",
            },
        )
        self.assertEqual(
            len(manifest["required_runtime_files"]),
            16,
        )
        self.assertEqual(
            manifest["execution_plan_reference"],
            "Config/GE_Execution_Plan.json",
        )
        self.assertEqual(
            manifest["feature_registry_reference"],
            "Config/GE_Feature_Registry.json",
        )
        self.assertEqual(
            manifest["boot_sequence"][0],
            "LOAD_BOOT_MANIFEST",
        )
        self.assertEqual(
            manifest["boot_sequence"][-1],
            "VERIFY_FINAL_RUNTIME_CONSISTENCY",
        )
        self.assertEqual(len(manifest["boot_sequence"]), 14)
        self.assertTrue(manifest["preflight_gate"]["required"])
        self.assertTrue(
            manifest["preflight_gate"][
                "analytics_forbidden_before_boot_receipt"
            ]
        )
        self.assertTrue(
            manifest["preflight_gate"]["boot_receipt_required"]
        )
        self.assertEqual(len(manifest["manifest_sha256"]), 64)
        self.assertEqual(len(manifest["source_file_sha256"]), 64)
        self.assertTrue(
            manifest["source_path"].endswith(
                "msc_relational_boot_manifest.json"
            )
        )

        self.assertFalse(manifest["execution_plan_loaded"])
        self.assertFalse(manifest["feature_registry_loaded"])
        self.assertFalse(manifest["required_dependencies_verified"])
        self.assertFalse(
            manifest["manifest_loader_executes_declared_sequence"]
        )
        self.assertFalse(
            manifest["manifest_loader_mutates_analytic_state"]
        )

        first_pre = next(
            item
            for item in run["stages"]
            if item["phase"] == "pre_analytic"
            and item["ordinal"] == 1
        )
        self.assertEqual(first_pre["stage"], "LOAD_BOOT_MANIFEST")
        self.assertEqual(first_pre["status"], "PASS")
        self.assertEqual(first_pre["detail"], manifest)

        self.assertEqual(
            run["receipts"][0]["payload"]["boot_manifest"],
            manifest,
        )
        self.assertEqual(
            run["receipts"][1]["payload"]["boot_manifest"],
            manifest,
        )
        self.assertEqual(
            run["verification"]["checks"]["boot_manifest_schema"],
            "MSC-RELATIONAL-BOOT-MANIFEST-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "boot_manifest_source_schema"
            ],
            "LT-GE-BOOT-MANIFEST-1.4",
        )
        self.assertEqual(
            run["verification"]["checks"]["boot_manifest_sha256"],
            manifest["manifest_sha256"],
        )

        self.assertFalse(
            run["contracts"][
                "boot_manifest_loading_owned_by_later_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"]["boot_manifest_is_file_backed"]
        )
        self.assertTrue(
            run["contracts"]["boot_manifest_hash_stamped"]
        )
        self.assertTrue(
            run["contracts"][
                "boot_manifest_execution_plan_reference_only"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_manifest_feature_registry_reference_only"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_manifest_loader_does_not_execute_plan"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "boot_manifest_loader_does_not_dispatch_features"
            ]
        )

    def test_execution_plan_loads_second_and_preserves_recovered_contract(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        plan = run["run"]["metadata"]["execution_plan"]

        self.assertEqual(
            plan["schema"],
            "MSC-RELATIONAL-EXECUTION-PLAN-1.0",
        )
        self.assertEqual(plan["owner"], "BootLoader")
        self.assertEqual(plan["status"], "PASS")
        self.assertEqual(
            plan["source_schema"],
            "LT-GE-EXECUTION-PLAN-1.0",
        )
        self.assertEqual(
            plan["source_reference"],
            "Config/GE_Execution_Plan.json",
        )
        self.assertEqual(
            plan["source_file_sha256"],
            "1409a079c2e04ff0dac2f1c0b5780f91ee69958503390b9a67ea8a56168eed56",
        )
        self.assertEqual(
            plan["recovered_source_sha256"],
            plan["source_file_sha256"],
        )
        self.assertEqual(plan["source_file_bytes"], 1723)
        self.assertEqual(plan["recovered_source_bytes"], 1723)
        self.assertTrue(
            plan["source_path"].endswith(
                "msc_relational_execution_plan.json"
            )
        )

        self.assertEqual(plan["template_date"], "2026-09-15")
        self.assertFalse(plan["template_date_is_runtime_date"])
        self.assertEqual(plan["mode"], "RUNTIME_TEMPLATE")
        self.assertEqual(
            plan["hard_gate"]["name"],
            "PRE_ANALYTIC_BOOT_COMMIT",
        )
        self.assertTrue(
            plan["hard_gate"]["analytics_blocked_until_pass"]
        )
        self.assertEqual(
            plan["hard_gate"]["failure_behavior"],
            "STOP_BEFORE_ANALYTICS_AND_REPORT_FAIL",
        )
        self.assertEqual(plan["hard_gate_step_count"], 14)
        self.assertEqual(plan["analytic_stage_count"], 16)
        self.assertEqual(plan["post_commit_stage_count"], 11)
        self.assertEqual(
            plan["hard_gate"]["required_steps"][0],
            "RESOLVE_LOCAL_DATE",
        )
        self.assertEqual(
            plan["hard_gate"]["required_steps"][-1],
            "WRITE_BOOT_RECEIPT",
        )
        self.assertEqual(
            plan["analytic_sequence"][2],
            "BUILD_THOR_RUNTIME",
        )
        self.assertEqual(
            plan["analytic_sequence"][3],
            "BUILD_ELLIE_OBSERVABLE_CONTEXT",
        )
        self.assertEqual(
            plan["post_commit_sequence"][-1],
            "WRITE_FINAL_RUN_RECEIPT",
        )
        self.assertEqual(
            plan["native_stage_aliases"],
            {
                "BUILD_THOR_RUNTIME": "BUILD_ACTOR_RUNTIME",
                "BUILD_ELLIE_OBSERVABLE_CONTEXT":
                    "BUILD_COUNTERPART_OBSERVABLE_CONTEXT",
            },
        )
        self.assertEqual(
            set(plan["native_pre_analytic_extensions"]),
            {
                "LOAD_BOOT_MANIFEST",
                "LOAD_EXECUTION_PLAN",
                "RUN_ARTIFACT_RESOLVER_ANTI_STALENESS_CHECK",
                "SELF_HEAL_STALE_RUNTIME_HEAD",
            },
        )
        self.assertTrue(plan["native_runtime_compatible"])
        self.assertTrue(plan["plan_loaded"])
        self.assertFalse(plan["plan_is_execution_authority"])
        self.assertFalse(plan["analytics_gate_enforced_by_loader"])
        self.assertFalse(
            plan["ordered_analytic_execution_performed_by_loader"]
        )
        self.assertFalse(plan["feature_registry_loaded"])
        self.assertFalse(plan["features_dispatched"])

        second_pre = next(
            item
            for item in run["stages"]
            if item["phase"] == "pre_analytic"
            and item["ordinal"] == 2
        )
        self.assertEqual(second_pre["stage"], "LOAD_EXECUTION_PLAN")
        self.assertEqual(second_pre["status"], "PASS")
        self.assertEqual(second_pre["detail"], plan)

        self.assertEqual(
            run["receipts"][0]["payload"]["execution_plan"],
            plan,
        )
        self.assertEqual(
            run["receipts"][1]["payload"]["execution_plan"],
            plan,
        )
        self.assertEqual(
            run["verification"]["checks"]["execution_plan_schema"],
            "MSC-RELATIONAL-EXECUTION-PLAN-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "execution_plan_source_schema"
            ],
            "LT-GE-EXECUTION-PLAN-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"]["execution_plan_sha256"],
            plan["plan_sha256"],
        )

        self.assertFalse(
            run["contracts"][
                "execution_plan_loading_owned_by_later_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"]["execution_plan_is_file_backed"]
        )
        self.assertTrue(
            run["contracts"]["execution_plan_source_hash_locked"]
        )
        self.assertTrue(
            run["contracts"][
                "execution_plan_template_date_not_runtime_date"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "execution_plan_loader_validates_native_compatibility"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "execution_plan_loader_does_not_enforce_analytics_gate"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "execution_plan_loader_does_not_execute_analytic_order"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "execution_plan_loader_does_not_load_feature_registry"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "execution_plan_loader_does_not_dispatch_features"
            ]
        )

    def test_invalid_execution_plan_fails_closed_before_runtime_mutation(self):
        valid = self.runtime._load_execution_plan(
            self.runtime._load_boot_manifest()
        )["plan"]
        invalid = dict(valid)
        invalid["mode"] = "BROKEN_RUNTIME_TEMPLATE"
        plan_path = Path(self.temp.name) / "broken-execution-plan.json"
        plan_path.write_text(
            __import__("json").dumps(invalid, indent=2) + "\n",
            encoding="utf-8",
        )
        runtime = RelationalRuntimeController(
            self.store,
            execution_plan_path=plan_path,
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-EXECUTION-PLAN-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            run_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_runs
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
            head_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
            daily_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_daily_states
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]

        self.assertEqual(run_count, 0)
        self.assertEqual(head_count, 0)
        self.assertEqual(daily_count, 0)

    def test_feature_registry_loads_after_boot_receipt_before_analytics(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        registry = run["run"]["metadata"]["feature_registry"]

        self.assertEqual(
            registry["schema"],
            "MSC-RELATIONAL-FEATURE-REGISTRY-1.0",
        )
        self.assertEqual(
            registry["owner"],
            "FeatureRuntimeManager",
        )
        self.assertEqual(registry["status"], "PASS")
        self.assertEqual(
            registry["source_schema"],
            "LT-GE-FEATURE-REGISTRY-1.0",
        )
        self.assertEqual(
            registry["source_reference"],
            "Config/GE_Feature_Registry.json",
        )
        self.assertEqual(
            registry["source_file_sha256"],
            "ca398aa9aa282916602e0039f1df7b080ddb60697b7c8a1dbabe81fd2265cfb7",
        )
        self.assertEqual(
            registry["recovered_source_sha256"],
            registry["source_file_sha256"],
        )
        self.assertEqual(registry["source_file_bytes"], 4131)
        self.assertEqual(registry["recovered_source_bytes"], 4131)
        self.assertTrue(
            registry["source_path"].endswith(
                "msc_relational_feature_registry.json"
            )
        )

        self.assertEqual(registry["registry_status"], "ACTIVE")
        self.assertEqual(registry["feature_count"], 13)
        self.assertEqual(registry["enabled_feature_count"], 13)
        self.assertEqual(
            set(registry["enabled_feature_keys"]),
            set(FEATURE_REGISTRY),
        )
        self.assertEqual(
            registry["policy"]["allowed_no_data_statuses"],
            ["UNKNOWN", "NO_OP", "NOT_APPLICABLE", "PARTIAL"],
        )
        self.assertTrue(
            registry["policy"]["enabled_feature_must_emit_status"]
        )
        self.assertTrue(
            registry["policy"]["silent_feature_omission_forbidden"]
        )
        self.assertTrue(
            registry["policy"][
                "feature_output_is_not_independent_evidence"
            ]
        )

        self.assertEqual(
            registry["native_compatibility"][
                "WEEKLY_BAND_CONSOLIDATION"
            ]["native_owner"],
            "growth_learning",
        )
        self.assertEqual(
            registry["native_compatibility"][
                "AFF_LOCAL_ESCALATION"
            ]["source_owner"],
            "ActionSensor",
        )
        self.assertEqual(
            registry["native_compatibility"]["ETA_R_GIVEN_AFF"][
                "source_role"
            ],
            "weekly_goals_head",
        )
        self.assertEqual(
            registry["native_compatibility"]["DC_OBS10"][
                "dashboard_section"
            ],
            "DC_DIAGNOSTIC_AND_RC_CONTROLLER",
        )
        self.assertFalse(
            registry["native_compatibility"][
                "RC_NESTED_CONTROLLER_VIEW"
            ]["stateful"]
        )

        self.assertTrue(registry["native_runtime_compatible"])
        self.assertTrue(registry["loaded_after_boot_receipt"])
        self.assertTrue(registry["loaded_before_analytic_sequence"])
        self.assertTrue(registry["registry_loaded"])
        self.assertTrue(registry["registry_is_dispatch_authority"])
        self.assertEqual(
            registry["dispatch_authority_stage"],
            "DISPATCH_ENABLED_FEATURES",
        )
        self.assertFalse(registry["features_dispatched_by_loader"])
        self.assertFalse(
            registry[
                "missing_data_status_emission_performed_by_loader"
            ]
        )

        load_stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "boot_extension"
            and item["stage"] == "LOAD_FEATURE_REGISTRY"
        )
        self.assertEqual(load_stage["ordinal"], 2)
        self.assertEqual(load_stage["status"], "PASS")
        self.assertEqual(load_stage["detail"], registry)

        ordered = [
            (item["phase"], item["stage"])
            for item in run["stages"]
        ]
        load_index = ordered.index(
            ("boot_extension", "LOAD_FEATURE_REGISTRY")
        )
        first_analytic_index = next(
            index
            for index, item in enumerate(ordered)
            if item[0] == "analytic"
        )
        self.assertLess(load_index, first_analytic_index)
        self.assertIsNotNone(run["run"]["boot_receipt_id"])

        self.assertNotIn(
            "feature_registry",
            run["receipts"][0]["payload"],
        )
        self.assertEqual(
            run["receipts"][1]["payload"]["feature_registry"],
            registry,
        )
        self.assertEqual(
            run["verification"]["checks"]["feature_registry_schema"],
            "MSC-RELATIONAL-FEATURE-REGISTRY-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "feature_registry_source_schema"
            ],
            "LT-GE-FEATURE-REGISTRY-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"]["feature_registry_sha256"],
            registry["registry_sha256"],
        )
        self.assertEqual(
            run["verification"]["checks"][
                "feature_registry_enabled_count"
            ],
            registry["enabled_feature_count"],
        )

        self.assertFalse(
            run["contracts"][
                "feature_registry_loading_owned_by_later_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"]["feature_registry_is_file_backed"]
        )
        self.assertTrue(
            run["contracts"]["feature_registry_source_hash_locked"]
        )
        self.assertTrue(
            run["contracts"][
                "feature_registry_loads_after_boot_receipt"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "feature_registry_loads_before_analytic_sequence"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "feature_registry_native_compatibility_validated"
            ]
        )
        self.assertTrue(
            run["contracts"]["feature_registry_policy_preserved"]
        )
        self.assertFalse(
            run["contracts"][
                "feature_registry_dispatch_authority_owned_by_later_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "loaded_feature_registry_is_dispatch_authority"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "enabled_feature_dispatch_occurs_at_declared_analytic_stage"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "enabled_feature_dispatch_persists_exact_enabled_set"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "enabled_feature_dispatch_static_registry_not_authority"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "enabled_feature_dispatch_missing_data_policy_owned_by_later_transaction"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "explicit_no_data_status_emission_owned_by_later_transaction"
            ]
        )
        self.assertEqual(
            run["contracts"]["explicit_no_data_status_schema"],
            "MSC-RELATIONAL-NO-DATA-STATUS-1.0",
        )
        self.assertEqual(
            run["contracts"]["explicit_no_data_report_schema"],
            "MSC-RELATIONAL-NO-DATA-REPORT-1.0",
        )
        self.assertEqual(
            run["contracts"]["explicit_no_data_allowed_statuses"],
            ["UNKNOWN", "NO_OP", "NOT_APPLICABLE", "PARTIAL"],
        )
        self.assertTrue(
            run["contracts"][
                "explicit_no_data_silent_omission_forbidden"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "explicit_no_data_prose_only_substitution_forbidden"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "feature_registry_loader_does_not_dispatch_features"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "feature_registry_loader_does_not_emit_missing_data_statuses"
            ]
        )

    def test_enabled_feature_dispatch_uses_loaded_registry_as_authority(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        registry = run["run"]["metadata"]["feature_registry"]
        dispatch = run["run"]["metadata"]["feature_dispatch"]

        self.assertEqual(
            dispatch["schema"],
            "MSC-RELATIONAL-FEATURE-DISPATCH-1.0",
        )
        self.assertEqual(
            dispatch["owner"],
            "FeatureRuntimeManager",
        )
        self.assertEqual(dispatch["status"], "PASS")
        self.assertEqual(
            dispatch["run_id"],
            run["run"]["run_id"],
        )
        self.assertEqual(
            dispatch["registry_sha256"],
            registry["registry_sha256"],
        )
        self.assertTrue(dispatch["registry_is_dispatch_authority"])
        self.assertFalse(
            dispatch["static_registry_used_as_dispatch_authority"]
        )
        self.assertEqual(
            dispatch["dispatch_occurs_at_analytic_stage"],
            "DISPATCH_ENABLED_FEATURES",
        )
        self.assertEqual(
            dispatch["enabled_feature_keys"],
            registry["enabled_feature_keys"],
        )
        self.assertEqual(
            dispatch["completed_feature_keys"],
            registry["enabled_feature_keys"],
        )
        self.assertEqual(
            dispatch["persisted_feature_keys"],
            registry["enabled_feature_keys"],
        )
        self.assertEqual(dispatch["enabled_feature_count"], 13)
        self.assertEqual(dispatch["completed_feature_count"], 13)
        self.assertTrue(dispatch["all_enabled_features_invoked"])
        self.assertTrue(dispatch["all_enabled_features_persisted"])
        self.assertFalse(dispatch["silent_omission"])
        self.assertTrue(
            dispatch["missing_data_policy_applied_by_dispatch"]
        )
        self.assertTrue(
            dispatch["no_data_status_synthesized_by_dispatch"]
        )
        self.assertIsNone(dispatch["error_code"])

        stage = next(
            item
            for item in run["stages"]
            if item["phase"] == "analytic"
            and item["stage"] == "DISPATCH_ENABLED_FEATURES"
        )
        self.assertEqual(
            stage["ordinal"],
            ANALYTIC_STAGES.index("DISPATCH_ENABLED_FEATURES") + 1,
        )
        self.assertEqual(stage["status"], "PASS")
        self.assertEqual(stage["detail"], dispatch)

        feature_rows = {
            item["feature_key"]: item
            for item in run["features"]
        }
        self.assertEqual(
            set(feature_rows),
            set(registry["enabled_feature_keys"]),
        )
        for key in registry["enabled_feature_keys"]:
            row = feature_rows[key]
            compatibility = registry["native_compatibility"][key]
            self.assertEqual(
                row["owner"],
                compatibility["native_owner"],
            )
            self.assertEqual(
                row["dashboard_section"],
                compatibility["dashboard_section"],
            )
            self.assertEqual(
                row["output"]["feature_registry_sha256"],
                registry["registry_sha256"],
            )
            self.assertEqual(
                row["output"]["feature_source_role"],
                compatibility["source_role"],
            )
            self.assertEqual(
                row["output"]["feature_source_owner"],
                compatibility["source_owner"],
            )
            self.assertFalse(
                row["output"][
                    "feature_output_is_independent_evidence"
                ]
            )

        self.assertEqual(
            run["receipts"][1]["payload"]["feature_dispatch"],
            dispatch,
        )
        self.assertTrue(
            run["receipts"][1]["payload"]["all_features_emitted"]
        )
        self.assertEqual(
            run["verification"]["checks"]["feature_dispatch_schema"],
            "MSC-RELATIONAL-FEATURE-DISPATCH-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"]["feature_dispatch_status"],
            "PASS",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "feature_dispatch_completed_count"
            ],
            dispatch["completed_feature_count"],
        )
        self.assertFalse(
            run["verification"]["checks"][
                "feature_dispatch_silent_omission"
            ]
        )

    def test_missing_required_values_emit_explicit_no_data_statuses(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        report = run["run"]["metadata"]["no_data_status_emission"]
        self.assertEqual(
            report["schema"],
            "MSC-RELATIONAL-NO-DATA-REPORT-1.0",
        )
        self.assertEqual(report["owner"], "MissingDataPolicy")
        self.assertEqual(
            report["source_schema"],
            "LT-GE-DASHBOARD-SCHEMA-1.2",
        )
        self.assertEqual(
            report["source_silent_omission_error"],
            "FAIL_GE2_DASH_CONTRACT_015",
        )
        self.assertEqual(
            report["allowed_statuses"],
            ["UNKNOWN", "NO_OP", "NOT_APPLICABLE", "PARTIAL"],
        )
        self.assertTrue(report["every_dashboard_section_required"])
        self.assertTrue(report["prose_only_substitution_forbidden"])
        self.assertTrue(report["silent_omission_forbidden"])
        self.assertTrue(report["explicit_status_emission_complete"])
        self.assertEqual(
            report["lifecycle_deferred_sections"],
            ["FINAL_RUN_RECEIPT"],
        )

        feature_rows = {
            item["feature_key"]: item
            for item in run["features"]
        }
        dc = feature_rows["DC_OBS10"]
        self.assertEqual(dc["status"], "UNKNOWN")
        self.assertEqual(
            dc["output"]["missing_data_status"]["schema"],
            "MSC-RELATIONAL-NO-DATA-STATUS-1.0",
        )
        self.assertTrue(
            dc["output"]["missing_data_status"]["missing_data"]
        )
        self.assertFalse(
            dc["output"]["missing_data_status"][
                "required_value_available"
            ]
        )
        self.assertEqual(
            dc["output"]["missing_data_status"]["required_value"],
            "master_wall_overlay",
        )

        weekly = feature_rows["WEEKLY_BAND_CONSOLIDATION"]
        # A missing weekly goals head is UNKNOWN, not partial evidence.
        self.assertEqual(weekly["status"], "UNKNOWN")
        self.assertTrue(
            weekly["output"]["missing_data_status"]["missing_data"]
        )
        self.assertEqual(
            weekly["output"]["missing_data_status"]["required_value"],
            "weekly_goals_head",
        )

        cross_channel = feature_rows["CROSS_CHANNEL_CONTEXT"]
        self.assertEqual(cross_channel["status"], "NO_OP")
        self.assertFalse(
            cross_channel["output"]["missing_data_status"][
                "missing_data"
            ]
        )
        self.assertTrue(
            cross_channel["output"]["missing_data_status"][
                "required_value_available"
            ]
        )

        expected_missing_features = {
            "DC_OBS10",
            "RC_NESTED_CONTROLLER_VIEW",
            "LIVE_CALIBRATION_OVERLAY",
            "ETA_R_GIVEN_AFF",
            "WEEKLY_BAND_CONSOLIDATION",
        }
        self.assertTrue(
            expected_missing_features.issubset(
                set(report["feature_missing_keys"])
            )
        )
        self.assertNotIn(
            "CROSS_CHANNEL_CONTEXT",
            report["feature_missing_keys"],
        )

        dashboard = {
            item["section_key"]: item
            for item in run["dashboard_audit"]
        }
        wall = dashboard["RELATIONSHIP_WALL"]
        self.assertEqual(wall["status"], "UNKNOWN")
        self.assertTrue(
            wall["payload"]["missing_data_status"]["missing_data"]
        )
        self.assertEqual(
            wall["payload"]["missing_data_status"]["required_value"],
            "latest_snapshot",
        )

        temporal = dashboard["TEMPORAL_CONTEXT_AND_WINDOWS"]
        self.assertEqual(temporal["status"], "NO_OP")
        self.assertFalse(
            temporal["payload"]["missing_data_status"]["missing_data"]
        )

        actor = dashboard["ACTOR_RUNTIME"]
        self.assertEqual(actor["status"], "PARTIAL")
        self.assertTrue(
            actor["payload"]["missing_data_status"]["missing_data"]
        )
        self.assertTrue(
            actor["payload"]["missing_data_status"]["explicit"]
        )
        self.assertFalse(
            actor["payload"]["missing_data_status"][
                "prose_only_substitution"
            ]
        )

        final = dashboard["FINAL_RUN_RECEIPT"]
        self.assertEqual(final["status"], "PASS")
        self.assertFalse(
            final["payload"]["missing_data_status"]["missing_data"]
        )
        self.assertTrue(
            final["payload"]["missing_data_status"][
                "required_value_available"
            ]
        )
        self.assertNotIn(
            "FINAL_RUN_RECEIPT",
            report["dashboard_entries"],
        )

        self.assertEqual(
            run["receipts"][1]["payload"][
                "no_data_status_emission"
            ],
            report,
        )
        self.assertEqual(
            run["verification"]["checks"]["no_data_status_schema"],
            "MSC-RELATIONAL-NO-DATA-STATUS-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"]["no_data_report_schema"],
            "MSC-RELATIONAL-NO-DATA-REPORT-1.0",
        )
        self.assertFalse(
            run["verification"]["checks"]["no_data_silent_omission"]
        )
        self.assertFalse(
            run["verification"]["checks"][
                "no_data_prose_only_substitution"
            ]
        )
        self.assertTrue(run["verification"]["ok"])

    def test_missing_dashboard_status_envelope_fails_readback(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        actor = next(
            item
            for item in run["dashboard_audit"]
            if item["section_key"] == "ACTOR_RUNTIME"
        )
        payload = dict(actor["payload"])
        payload.pop("missing_data_status", None)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_dashboard_audit
                SET payload_json=?
                WHERE run_id=? AND section_key='ACTOR_RUNTIME'
                """,
                (
                    __import__("json").dumps(payload, sort_keys=True),
                    run["run"]["run_id"],
                ),
            )

        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run["run"]["run_id"],
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "MSC-RC-NO-DATA-001",
            verification["errors"],
        )

    def test_enabled_feature_dispatch_blocks_without_partial_feature_rows(self):
        runtime = RelationalRuntimeController(self.store)
        original = runtime._feature_status

        def broken_feature_status(feature_key, relation_state, heads):
            if feature_key == "DC_OBS10":
                raise RuntimeError("fixture dispatch failure")
            return original(feature_key, relation_state, heads)

        runtime._feature_status = broken_feature_status

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-FEATURE-DISPATCH-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            feature_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_feature_results
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            dispatch_stage = con.execute(
                """
                SELECT * FROM relational_stage_results
                WHERE run_id=? AND phase='analytic'
                  AND stage='DISPATCH_ENABLED_FEATURES'
                """,
                (failed["run_id"],),
            ).fetchone()
            later_analytic = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='analytic' AND ordinal>?
                """,
                (
                    failed["run_id"],
                    ANALYTIC_STAGES.index(
                        "DISPATCH_ENABLED_FEATURES"
                    ) + 1,
                ),
            ).fetchone()[0]

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-FEATURE-DISPATCH-001",
        )
        self.assertIsNotNone(failed["boot_receipt_id"])
        self.assertEqual(
            head["status"],
            "FEATURE_DISPATCH_BLOCKED",
        )
        self.assertEqual(feature_count, 0)
        self.assertEqual(later_analytic, 0)
        self.assertEqual(dispatch_stage["status"], "BLOCKED")
        detail = __import__("json").loads(
            dispatch_stage["detail_json"]
        )
        self.assertEqual(
            detail["error_code"],
            "MSC-RC-FEATURE-DISPATCH-001",
        )
        self.assertFalse(
            detail["all_enabled_features_invoked"]
            if "all_enabled_features_invoked" in detail
            else False
        )
        self.assertEqual(detail["completed_feature_keys"], [])
        self.assertEqual(detail["feature_statuses"], {})
        self.assertIn("DC_OBS10", detail["reason"])

    def test_invalid_feature_registry_blocks_after_boot_before_analytics(self):
        valid = self.runtime._load_feature_registry(
            self.runtime._load_boot_manifest()
        )["registry"]
        invalid = dict(valid)
        invalid["status"] = "BROKEN"
        registry_path = (
            Path(self.temp.name) / "broken-feature-registry.json"
        )
        registry_path.write_text(
            __import__("json").dumps(invalid, indent=2) + "\n",
            encoding="utf-8",
        )
        runtime = RelationalRuntimeController(
            self.store,
            feature_registry_path=registry_path,
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-FEATURE-REGISTRY-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            stages = con.execute(
                """
                SELECT phase,stage,status,detail_json
                FROM relational_stage_results
                WHERE run_id=?
                ORDER BY
                    CASE phase
                      WHEN 'pre_analytic' THEN 1
                      WHEN 'boot_extension' THEN 2
                      WHEN 'analytic' THEN 3
                      WHEN 'post_commit' THEN 4
                      ELSE 5
                    END,
                    ordinal
                """,
                (failed["run_id"],),
            ).fetchall()
            feature_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_feature_results
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            analytic_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_stage_results
                WHERE run_id=? AND phase='analytic'
                """,
                (failed["run_id"],),
            ).fetchone()[0]

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-FEATURE-REGISTRY-001",
        )
        self.assertIsNotNone(failed["boot_receipt_id"])
        self.assertIsNone(failed["writeback_receipt_id"])
        self.assertEqual(
            head["latest_boot_receipt_id"],
            failed["boot_receipt_id"],
        )
        self.assertEqual(head["status"], "FEATURE_REGISTRY_BLOCKED")
        self.assertEqual(feature_count, 0)
        self.assertEqual(analytic_count, 0)

        blocked = [
            row
            for row in stages
            if row["phase"] == "boot_extension"
            and row["stage"] == "LOAD_FEATURE_REGISTRY"
        ]
        self.assertEqual(len(blocked), 1)
        self.assertEqual(blocked[0]["status"], "BLOCKED")
        detail = __import__("json").loads(blocked[0]["detail_json"])
        self.assertEqual(
            detail["error_code"],
            "MSC-RC-FEATURE-REGISTRY-001",
        )
        self.assertEqual(
            detail["boot_receipt_id"],
            failed["boot_receipt_id"],
        )
        self.assertFalse(detail["analytics_started"])
        self.assertFalse(detail["features_dispatched"])

    def test_invalid_boot_manifest_fails_closed_before_runtime_mutation(self):
        valid = self.runtime._load_boot_manifest()["manifest"]
        invalid = dict(valid)
        invalid["schema"] = "LT-GE-BOOT-MANIFEST-BROKEN"
        manifest_path = Path(self.temp.name) / "broken-boot-manifest.json"
        manifest_path.write_text(
            __import__("json").dumps(invalid),
            encoding="utf-8",
        )
        runtime = RelationalRuntimeController(
            self.store,
            boot_manifest_path=manifest_path,
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-BOOT-MANIFEST-001",
        ):
            runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            run_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_runs
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
            head_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
            daily_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_daily_states
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]

        self.assertEqual(run_count, 0)
        self.assertEqual(head_count, 0)
        self.assertEqual(daily_count, 0)

    def test_runtime_stamps_outputs_with_bitemporal_source_horizon(self):
        current = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="source-current",
            source_revision_id="a" * 64,
            evidence_unit_id="current-message",
            event_time="2026-09-15T18:00:00-05:00",
            available_to_engine_at="2026-09-15T18:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Current-day message",
        )
        late = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="source-late-recovered",
            source_revision_id="b" * 64,
            evidence_unit_id="late-message",
            event_time="2026-09-14T12:00:00-05:00",
            available_to_engine_at="2026-09-15T18:05:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Late recovered prior-day message",
        )

        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        stamp = run["source_horizon"]
        self.assertEqual(stamp["schema"], "MSC-SOURCE-HORIZON-1.0")
        self.assertEqual(
            stamp["through_ingest_sequence"],
            late["ingest_sequence"],
        )
        self.assertEqual(stamp["included_event_count"], 2)
        self.assertEqual(
            stamp["latest_ingested_event_id"],
            late["event_id"],
        )
        self.assertEqual(
            stamp["event_time_horizon"],
            current["event_time"],
        )
        self.assertEqual(
            stamp["event_time_horizon_event_id"],
            current["event_id"],
        )
        self.assertEqual(
            stamp["available_to_engine_horizon"],
            late["available_to_engine_at"],
        )
        self.assertEqual(
            stamp["available_to_engine_horizon_event_id"],
            late["event_id"],
        )
        self.assertTrue(stamp["late_recovered_event_safe"])
        self.assertTrue(stamp["event_time_is_not_knowledge_time"])
        self.assertFalse(stamp["horizon_stamp_moves_relational_state"])

        self.assertEqual(
            run["run"]["metadata"]["source_horizon"],
            stamp,
        )
        self.assertTrue(
            run["contracts"]["analysis_outputs_source_horizon_stamped"]
        )
        self.assertTrue(
            all(
                item["output"]["source_horizon"] == stamp
                for item in run["features"]
            )
        )
        self.assertTrue(
            all(
                item["payload"]["source_horizon"] == stamp
                for item in run["dashboard_audit"]
            )
        )
        self.assertTrue(
            all(
                item["payload"]["source_horizon"] == stamp
                for item in run["receipts"]
            )
        )

    def test_boot_without_prior_formal_eod_is_explicit_no_op(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        stage = next(
            item for item in run["stages"]
            if item["stage"] == "RESOLVE_PREVIOUS_FORMAL_EOD"
        )
        self.assertEqual(stage["status"], "NO_OP")
        resolution = stage["detail"]["resolution"]
        self.assertEqual(
            resolution["schema"],
            "MSC-RELATIONAL-PRIOR-FORMAL-EOD-1.0",
        )
        self.assertEqual(
            resolution["status"],
            "NO_PRIOR_FORMAL_EOD",
        )
        self.assertIsNone(resolution["selected_close_id"])
        self.assertIsNone(resolution["selected_close_date"])
        self.assertTrue(resolution["current_day_close_excluded"])
        self.assertTrue(resolution["frozen_reference_required"])
        self.assertFalse(
            resolution["late_evidence_rewrites_formal_close"]
        )
        self.assertEqual(
            run["verification"]["checks"]["prior_formal_eod_status"],
            "NO_PRIOR_FORMAL_EOD",
        )

    def test_first_boot_initializes_fresh_local_day_without_backfill(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        rollover = run["run"]["metadata"]["day_rollover"]
        self.assertEqual(
            rollover["schema"],
            "MSC-RELATIONAL-DAY-ROLLOVER-1.0",
        )
        self.assertEqual(rollover["status"], "INITIALIZE")
        self.assertIsNone(rollover["active_runtime_date_before"])
        self.assertEqual(
            rollover["target_local_date"],
            "2026-09-15",
        )
        self.assertFalse(rollover["rolled_over"])
        self.assertTrue(rollover["fresh_observation_window"])
        self.assertEqual(rollover["current_day_status"], "OPEN")
        self.assertEqual(rollover["prior_state_role"], "none")
        self.assertFalse(rollover["prior_day_evidence_backfilled"])
        self.assertTrue(rollover["unresolved_branches_preserved"])
        self.assertFalse(rollover["branch_state_mutated"])

        stage = next(
            item for item in run["stages"]
            if item["stage"] == "RESOLVE_LOCAL_DATE"
        )
        self.assertEqual(stage["status"], "PASS")
        self.assertEqual(stage["detail"], rollover)

        dashboard = next(
            item for item in run["dashboard_audit"]
            if item["section_key"] == "DAY_ROLLOVER_STATUS"
        )
        self.assertEqual(dashboard["status"], "PASS")
        self.assertEqual(
            dashboard["payload"]["status"],
            "INITIALIZE",
        )
        self.assertEqual(
            dashboard["payload"]["target_local_date"],
            "2026-09-15",
        )

    def test_same_day_boot_reuses_current_observation_window(self):
        self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        rollover = run["run"]["metadata"]["day_rollover"]
        self.assertEqual(rollover["status"], "SAME_DAY")
        self.assertEqual(
            rollover["active_runtime_date_before"],
            "2026-09-15",
        )
        self.assertFalse(rollover["rolled_over"])
        self.assertFalse(rollover["fresh_observation_window"])
        self.assertEqual(
            run["verification"]["checks"]["day_rollover_status"],
            "SAME_DAY",
        )

    def test_same_day_boot_loads_existing_daily_state_without_reset(self):
        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        first_state = first["run"]["metadata"]["daily_state"]
        self.assertTrue(first_state["created"])
        self.assertFalse(first_state["loaded"])
        self.assertEqual(first_state["status"], "OPEN")

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_daily_states
                SET observations_json=?,unknowns_json=?,updated_at=?
                WHERE daily_state_id=?
                """,
                (
                    '["same-day observation"]',
                    '["same-day unknown"]',
                    "2026-09-15T12:00:00-05:00",
                    first_state["daily_state_id"],
                ),
            )

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        second_state = second["run"]["metadata"]["daily_state"]
        self.assertEqual(
            second_state["daily_state_id"],
            first_state["daily_state_id"],
        )
        self.assertFalse(second_state["created"])
        self.assertTrue(second_state["loaded"])
        self.assertEqual(
            second_state["observations"],
            ["same-day observation"],
        )
        self.assertEqual(
            second_state["unknowns"],
            ["same-day unknown"],
        )
        self.assertFalse(
            second_state["prior_baseline_rebound_on_load"]
        )

        with self.store.connect() as con:
            count = con.execute(
                """
                SELECT COUNT(*) FROM relational_daily_states
                WHERE relation_id=? AND local_date='2026-09-15'
                """,
                (self.relation_id,),
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_current_day_event_register_indexes_only_current_day_packets(self):
        prior = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="register-prior",
            source_revision_id="c" * 64,
            evidence_unit_id="register-prior-message",
            event_time="2026-09-14T23:50:00-05:00",
            available_to_engine_at="2026-09-15T00:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Prior-day packet",
        )
        current = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="register-current",
            source_revision_id="d" * 64,
            evidence_unit_id="register-current-message",
            event_time="2026-09-15T08:00:00-05:00",
            available_to_engine_at="2026-09-15T08:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Current-day packet",
        )

        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        register = run["run"]["metadata"]["event_register"]
        self.assertEqual(
            register["schema"],
            "MSC-RELATIONAL-CURRENT-DAY-EVENT-REGISTER-1.0",
        )
        self.assertEqual(register["status"], "OPEN")
        self.assertTrue(register["created"])
        self.assertFalse(register["loaded"])
        self.assertEqual(
            [item["event_id"] for item in register["packet_index"]],
            [current["event_id"]],
        )
        self.assertNotIn(
            prior["event_id"],
            [item["event_id"] for item in register["packet_index"]],
        )
        self.assertEqual(
            register["packet_cursor_sequence"],
            current["ingest_sequence"],
        )
        self.assertEqual(register["processed_horizon_sequence"], 0)
        self.assertFalse(register["prior_day_packets_copied"])
        self.assertFalse(register["processed_horizon_advanced_on_load"])
        self.assertEqual(
            run["verification"]["checks"]["event_register_id"],
            register["event_register_id"],
        )
        self.assertEqual(
            run["verification"]["checks"]["event_register_packet_count"],
            1,
        )
        self.assertTrue(
            run["contracts"]["event_register_one_per_relation_local_day"]
        )
        self.assertTrue(
            run["contracts"]["event_register_prior_day_packets_not_copied"]
        )

    def test_same_day_event_register_reuses_id_and_refreshes_packet_index(self):
        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        first_register = first["run"]["metadata"]["event_register"]
        self.assertEqual(first_register["packet_index"], [])

        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="register-refresh",
            source_revision_id="e" * 64,
            evidence_unit_id="register-refresh-message",
            event_time="2026-09-15T12:00:00-05:00",
            available_to_engine_at="2026-09-15T12:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="New same-day packet",
        )
        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        register = second["run"]["metadata"]["event_register"]
        self.assertEqual(
            register["event_register_id"],
            first_register["event_register_id"],
        )
        self.assertFalse(register["created"])
        self.assertTrue(register["loaded"])
        self.assertTrue(register["refreshed_from_event_store"])
        self.assertEqual(
            [item["event_id"] for item in register["packet_index"]],
            [event["event_id"]],
        )
        self.assertEqual(
            register["packet_cursor_sequence"],
            event["ingest_sequence"],
        )
        self.assertEqual(register["processed_horizon_sequence"], 0)
        self.assertFalse(register["processed_horizon_advanced_on_load"])

        with self.store.connect() as con:
            count = con.execute(
                """
                SELECT COUNT(*)
                FROM relational_current_day_event_registers
                WHERE relation_id=? AND local_date='2026-09-15'
                """,
                (self.relation_id,),
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_closed_event_register_is_loaded_without_reopening_or_refreshing(self):
        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        daily_state_id = first["run"]["metadata"]["daily_state"][
            "daily_state_id"
        ]
        register_id = first["run"]["metadata"]["event_register"][
            "event_register_id"
        ]
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_daily_states
                SET status='CLOSED',updated_at=?
                WHERE daily_state_id=?
                """,
                ("2026-09-15T20:00:00-05:00", daily_state_id),
            )
            con.execute(
                """
                UPDATE relational_current_day_event_registers
                SET status='CLOSED',updated_at=?
                WHERE event_register_id=?
                """,
                ("2026-09-15T20:00:00-05:00", register_id),
            )

        self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="register-after-close",
            source_revision_id="f" * 64,
            evidence_unit_id="register-after-close-message",
            event_time="2026-09-15T21:00:00-05:00",
            available_to_engine_at="2026-09-15T21:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Late same-day packet after close",
        )
        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        register = second["run"]["metadata"]["event_register"]
        self.assertEqual(register["event_register_id"], register_id)
        self.assertEqual(register["status"], "CLOSED")
        self.assertTrue(register["loaded"])
        self.assertFalse(register["created"])
        self.assertFalse(register["refreshed_from_event_store"])
        self.assertEqual(register["packet_index"], [])
        self.assertEqual(register["packet_cursor_sequence"], 0)
        self.assertTrue(
            second["contracts"]["event_register_closed_day_not_reopened"]
        )

    def test_event_register_invalid_processed_horizon_fails_verification(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        register_id = run["run"]["metadata"]["event_register"][
            "event_register_id"
        ]
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_current_day_event_registers
                SET processed_horizon_sequence=1
                WHERE event_register_id=?
                """,
                (register_id,),
            )
        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run["run"]["run_id"],
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "MSC-RC-EVENT-REGISTER-001",
            verification["errors"],
        )

    def test_canonical_head_resolution_emits_explicit_registry_when_sources_missing(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        registry = run["run"]["metadata"]["canonical_heads"]
        self.assertEqual(
            registry["schema"],
            "MSC-RELATIONAL-CURRENT-HEADS-1.0",
        )
        self.assertEqual(registry["owner"], "CurrentHeadResolver")
        self.assertEqual(
            set(registry["required_head_keys"]),
            {
                "formal_eod",
                "current_timeline",
                "current_live_wall",
                "master_wall_overlay",
                "weekly_goal",
                "calibration",
                "simulator",
                "action",
            },
        )
        self.assertTrue(registry["resolution_complete"])
        self.assertTrue(registry["missing_heads_are_explicit"])
        self.assertEqual(
            set(registry["missing_head_keys"]),
            set(registry["required_head_keys"]),
        )
        self.assertTrue(
            all(
                item["status"] == "NO_HEAD"
                and item["head_id"] is None
                for item in registry["heads"].values()
            )
        )

        write_heads = next(
            item for item in run["stages"]
            if item["stage"] == "WRITE_CURRENT_HEADS"
        )
        self.assertEqual(write_heads["status"], "PASS")
        self.assertEqual(write_heads["detail"], registry)

        dashboard = next(
            item for item in run["dashboard_audit"]
            if item["section_key"] == "CURRENT_HEADS"
        )
        self.assertEqual(
            dashboard["payload"]["canonical_heads"],
            registry,
        )
        self.assertEqual(
            run["verification"]["checks"]["canonical_heads_schema"],
            "MSC-RELATIONAL-CURRENT-HEADS-1.0",
        )
        self.assertTrue(
            run["contracts"][
                "canonical_head_resolution_complete_before_analytics"
            ]
        )
        self.assertTrue(
            run["contracts"]["missing_canonical_heads_are_explicit"]
        )
        self.assertFalse(
            run["contracts"][
                "head_supersession_tracking_owned_by_later_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"]["head_supersession_history_append_only"]
        )
        self.assertTrue(
            run["contracts"]["head_initial_assignment_is_not_supersession"]
        )
        self.assertTrue(
            run["contracts"][
                "head_same_id_reboot_does_not_duplicate_history"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "head_no_head_result_does_not_erase_prior_lineage"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "artifact_anti_staleness_owned_by_later_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "artifact_resolver_uses_explicit_version_markers"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "artifact_resolver_filesystem_mtime_is_not_authority"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "artifact_resolver_rejects_incompatible_newer_versions"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "artifact_resolver_never_falls_back_to_stale_required_artifact"
            ]
        )
        self.assertTrue(
            run["contracts"][
                "artifact_resolver_does_not_rewrite_runtime_pointers"
            ]
        )
        self.assertFalse(
            run["contracts"][
                "stale_runtime_head_self_heal_owned_by_later_transaction"
            ]
        )
        self.assertTrue(
            run["contracts"]["stale_runtime_head_self_heal_formal_eod_only"]
        )
        self.assertTrue(
            run["contracts"][
                "stale_runtime_head_self_heal_requires_validated_frozen_formal"
            ]
        )
        self.assertTrue(
            run["contracts"]["stale_runtime_head_self_heal_refuses_downgrade"]
        )
        self.assertTrue(
            run["contracts"]["stale_runtime_head_self_heal_is_readback_verified"]
        )

    def test_canonical_head_resolution_selects_available_native_heads(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="canonical-head-source",
            source_revision_id="7" * 64,
            evidence_unit_id="canonical-head-message",
            event_time="2026-09-15T08:00:00-05:00",
            available_to_engine_at="2026-09-15T08:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Canonical head fixture",
        )
        baseline = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="baseline",
            as_of_time="2026-09-15T07:00:00-05:00",
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 1,
                    "live_value": 1,
                    "floor_value": 1,
                    "confidence": 1,
                    "observability": "observed",
                    "source_type": "test",
                }
            ],
        )
        live = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="live",
            as_of_time="2026-09-15T08:30:00-05:00",
            parent_snapshot_id=baseline["snapshot_id"],
            event_id=event["event_id"],
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 2,
                    "live_value": 2,
                    "floor_value": 1,
                    "confidence": 1,
                    "observability": "observed",
                    "source_type": "test",
                }
            ],
        )
        calibration = self.store.record_calibration(
            relation_id=self.relation_id,
            pre_snapshot_id=baseline["snapshot_id"],
            post_snapshot_id=live["snapshot_id"],
            node_key="Aff",
            coordinate_key="value",
            before=1,
            delta=1,
            after=2,
            confidence=1,
            rationale="Canonical head test fixture.",
            model_epoch="epoch-test",
            event_id=event["event_id"],
        )
        action = self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            domain="aff",
            observed_or_received="observed",
            confidence=1,
        )

        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        registry = first["run"]["metadata"]["canonical_heads"]
        heads = registry["heads"]

        self.assertEqual(
            heads["current_timeline"]["head_id"],
            event["event_id"],
        )
        self.assertEqual(
            heads["current_timeline"]["detail"]["ingest_sequence"],
            event["ingest_sequence"],
        )
        self.assertEqual(
            heads["current_live_wall"]["head_id"],
            live["snapshot_id"],
        )
        self.assertEqual(
            heads["master_wall_overlay"]["head_id"],
            live["snapshot_id"],
        )
        self.assertEqual(
            heads["calibration"]["head_id"],
            calibration["calibration_id"],
        )
        self.assertEqual(
            heads["action"]["head_id"],
            action["action_id"],
        )
        self.assertEqual(heads["formal_eod"]["status"], "NO_HEAD")
        self.assertEqual(heads["weekly_goal"]["status"], "NO_HEAD")
        self.assertEqual(heads["simulator"]["status"], "NO_HEAD")
        self.assertEqual(registry["resolved_head_count"], 5)
        self.assertEqual(
            set(registry["missing_head_keys"]),
            {"formal_eod", "weekly_goal", "simulator"},
        )
        self.assertTrue(registry["supersession_history_included"])
        self.assertEqual(
            registry["supersession_tracking"]["schema"],
            "MSC-RELATIONAL-HEAD-SUPERSESSION-1.0",
        )
        self.assertEqual(
            len(registry["supersession_tracking"]["initial_assignments"]),
            5,
        )
        self.assertEqual(
            registry["supersession_tracking"]["supersessions"],
            [],
        )
        self.assertTrue(
            registry["artifact_anti_staleness_resolution_included"]
        )
        self.assertEqual(
            registry["artifact_anti_staleness_resolution"]["status"],
            "NO_OP",
        )
        self.assertFalse(registry["anti_staleness_repair_performed"])
        self.assertFalse(
            registry["stale_runtime_head_self_heal_performed"]
        )

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        second_heads = second["run"]["metadata"]["canonical_heads"]["heads"]
        for key in (
            "current_timeline",
            "current_live_wall",
            "master_wall_overlay",
            "calibration",
            "action",
        ):
            self.assertEqual(
                second_heads[key]["head_id"],
                heads[key]["head_id"],
            )

    def test_head_supersession_tracking_records_replacements_and_dedupes_same_head_boot(self):
        first_event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="head-supersession-first",
            source_revision_id="1" * 64,
            evidence_unit_id="head-supersession-first-message",
            event_time="2026-09-15T08:00:00-05:00",
            available_to_engine_at="2026-09-15T08:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="First canonical head fixture",
        )
        baseline = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="baseline",
            as_of_time="2026-09-15T07:30:00-05:00",
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 1,
                    "live_value": 1,
                    "floor_value": 1,
                    "confidence": 1,
                    "observability": "observed",
                    "source_type": "test",
                }
            ],
        )
        first_live = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="live",
            as_of_time="2026-09-15T08:05:00-05:00",
            parent_snapshot_id=baseline["snapshot_id"],
            event_id=first_event["event_id"],
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 2,
                    "live_value": 2,
                    "floor_value": 1,
                    "confidence": 1,
                    "observability": "observed",
                    "source_type": "test",
                }
            ],
        )
        first_calibration = self.store.record_calibration(
            relation_id=self.relation_id,
            pre_snapshot_id=baseline["snapshot_id"],
            post_snapshot_id=first_live["snapshot_id"],
            node_key="Aff",
            coordinate_key="value",
            before=1,
            delta=1,
            after=2,
            confidence=1,
            rationale="First supersession calibration fixture.",
            model_epoch="epoch-supersession-1",
            event_id=first_event["event_id"],
        )
        first_action = self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=first_event["event_id"],
            domain="aff",
            observed_or_received="observed",
            confidence=1,
        )

        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        first_tracking = first["run"]["metadata"]["canonical_heads"][
            "supersession_tracking"
        ]
        self.assertEqual(first_tracking["supersessions"], [])
        self.assertEqual(
            {
                item["head_key"]
                for item in first_tracking["initial_assignments"]
            },
            {
                "current_timeline",
                "current_live_wall",
                "master_wall_overlay",
                "calibration",
                "action",
            },
        )

        second_event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="head-supersession-second",
            source_revision_id="2" * 64,
            evidence_unit_id="head-supersession-second-message",
            event_time="2026-09-15T09:00:00-05:00",
            available_to_engine_at="2026-09-15T09:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Second canonical head fixture",
        )
        second_live = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="live",
            as_of_time="2026-09-15T09:05:00-05:00",
            parent_snapshot_id=first_live["snapshot_id"],
            event_id=second_event["event_id"],
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 3,
                    "live_value": 3,
                    "floor_value": 1,
                    "confidence": 1,
                    "observability": "observed",
                    "source_type": "test",
                }
            ],
        )
        second_calibration = self.store.record_calibration(
            relation_id=self.relation_id,
            pre_snapshot_id=first_live["snapshot_id"],
            post_snapshot_id=second_live["snapshot_id"],
            node_key="Aff",
            coordinate_key="value",
            before=2,
            delta=1,
            after=3,
            confidence=1,
            rationale="Second supersession calibration fixture.",
            model_epoch="epoch-supersession-2",
            event_id=second_event["event_id"],
        )
        second_action = self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=second_event["event_id"],
            domain="aff",
            observed_or_received="observed",
            confidence=1,
        )

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        tracking = second["run"]["metadata"]["canonical_heads"][
            "supersession_tracking"
        ]
        by_key = {
            item["head_key"]: item
            for item in tracking["supersessions"]
        }
        self.assertEqual(
            set(by_key),
            {
                "current_timeline",
                "current_live_wall",
                "master_wall_overlay",
                "calibration",
                "action",
            },
        )
        self.assertEqual(
            by_key["current_timeline"]["superseded_head_id"],
            first_event["event_id"],
        )
        self.assertEqual(
            by_key["current_timeline"]["superseding_head_id"],
            second_event["event_id"],
        )
        self.assertEqual(
            by_key["current_live_wall"]["superseded_head_id"],
            first_live["snapshot_id"],
        )
        self.assertEqual(
            by_key["current_live_wall"]["superseding_head_id"],
            second_live["snapshot_id"],
        )
        self.assertEqual(
            by_key["master_wall_overlay"]["superseded_head_id"],
            first_live["snapshot_id"],
        )
        self.assertEqual(
            by_key["master_wall_overlay"]["superseding_head_id"],
            second_live["snapshot_id"],
        )
        self.assertEqual(
            by_key["calibration"]["superseded_head_id"],
            first_calibration["calibration_id"],
        )
        self.assertEqual(
            by_key["calibration"]["superseding_head_id"],
            second_calibration["calibration_id"],
        )
        self.assertEqual(
            by_key["action"]["superseded_head_id"],
            first_action["action_id"],
        )
        self.assertEqual(
            by_key["action"]["superseding_head_id"],
            second_action["action_id"],
        )
        self.assertTrue(tracking["append_only_history"])
        self.assertFalse(tracking["anti_staleness_repair_performed"])
        self.assertFalse(
            tracking["stale_runtime_head_self_heal_performed"]
        )
        self.assertEqual(
            second["verification"]["checks"]["head_supersession_count"],
            5,
        )

        with self.store.connect() as con:
            history_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_head_supersessions
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
        self.assertEqual(history_count, 5)

        third = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        third_tracking = third["run"]["metadata"]["canonical_heads"][
            "supersession_tracking"
        ]
        self.assertEqual(third_tracking["supersessions"], [])
        self.assertEqual(
            set(third_tracking["unchanged_head_keys"]),
            {
                "current_timeline",
                "current_live_wall",
                "master_wall_overlay",
                "calibration",
                "action",
            },
        )
        with self.store.connect() as con:
            history_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_head_supersessions
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
        self.assertEqual(history_count_after, 5)

        historical_verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=first["run"]["run_id"],
        )
        self.assertNotIn(
            "MSC-RC-HEAD-SUPERSESSION-001",
            historical_verification["errors"],
        )

    def test_no_head_result_preserves_prior_resolved_head_lineage(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="head-no-head-preserve",
            source_revision_id="3" * 64,
            evidence_unit_id="head-no-head-preserve-message",
            event_time="2026-09-15T10:00:00-05:00",
            available_to_engine_at="2026-09-15T10:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Head disappearance fixture",
        )
        action = self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            domain="aff",
            observed_or_received="observed",
            confidence=1,
        )
        self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        with self.store.connect() as con:
            con.execute(
                "DELETE FROM action_observations WHERE action_id=?",
                (action["action_id"],),
            )

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        registry = second["run"]["metadata"]["canonical_heads"]
        self.assertEqual(
            registry["heads"]["action"]["status"],
            "NO_HEAD",
        )
        tracking = registry["supersession_tracking"]
        action_no_head = next(
            item
            for item in tracking["no_head_results"]
            if item["head_key"] == "action"
        )
        self.assertEqual(
            action_no_head["prior_resolved_head_preserved"],
            action["action_id"],
        )
        self.assertFalse(action_no_head["state_mutated"])
        self.assertNotIn(
            "action",
            {
                item["head_key"]
                for item in tracking["supersessions"]
            },
        )
        with self.store.connect() as con:
            persisted = con.execute(
                """
                SELECT head_id
                FROM relational_canonical_head_state
                WHERE relation_id=? AND head_key='action'
                """,
                (self.relation_id,),
            ).fetchone()
        self.assertEqual(persisted["head_id"], action["action_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_head_supersession_state_corruption_fails_readback(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="head-supersession-corruption",
            source_revision_id="4" * 64,
            evidence_unit_id="head-supersession-corruption-message",
            event_time="2026-09-15T11:00:00-05:00",
            available_to_engine_at="2026-09-15T11:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Head supersession state corruption fixture",
        )
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        self.assertEqual(
            run["run"]["metadata"]["canonical_heads"]["heads"][
                "current_timeline"
            ]["head_id"],
            event["event_id"],
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_canonical_head_state
                SET head_id='corrupt-head'
                WHERE relation_id=? AND head_key='current_timeline'
                """,
                (self.relation_id,),
            )
        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run["run"]["run_id"],
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "MSC-RC-HEAD-SUPERSESSION-001",
            verification["errors"],
        )

    def test_stale_runtime_formal_head_self_heals_to_newer_frozen_close(self):
        def make_close(close_date: str, value: int):
            snapshot = self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="eod",
                as_of_time=f"{close_date}T19:59:00-05:00",
                coordinates=[
                    {
                        "node_key": "Aff",
                        "coordinate_key": "value",
                        "value": value,
                        "live_value": value,
                        "floor_value": value,
                        "confidence": 1,
                        "observability": "observed",
                        "source_type": "test",
                    }
                ],
            )
            return self.store.close_eod(
                relation_id=self.relation_id,
                close_date=close_date,
                snapshot_id=snapshot["snapshot_id"],
                source_horizon=f"{close_date}T19:59:00-05:00",
                summary=f"Frozen close {close_date}.",
            )

        close_24 = make_close("2026-09-24", 24)
        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-24",
        )
        self.assertEqual(
            first["run"]["metadata"]["canonical_heads"]["heads"][
                "formal_eod"
            ]["head_id"],
            close_24["close_id"],
        )
        self.assertEqual(
            first["run"]["metadata"]["stale_runtime_head_self_heal"][
                "status"
            ],
            "NO_OP_INITIALIZE",
        )

        make_close("2026-09-25", 25)
        close_26 = make_close("2026-09-26", 26)

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-27",
        )
        heal = second["run"]["metadata"][
            "stale_runtime_head_self_heal"
        ]
        self.assertEqual(
            heal["schema"],
            "MSC-RELATIONAL-STALE-HEAD-SELF-HEAL-1.0",
        )
        self.assertEqual(heal["owner"], "CurrentHeadResolver")
        self.assertEqual(heal["status"], "HEALED")
        self.assertTrue(heal["performed"])
        self.assertEqual(
            heal["pointer_before"],
            close_24["close_id"],
        )
        self.assertEqual(
            heal["pointer_before_date"],
            "2026-09-24",
        )
        self.assertEqual(
            heal["pointer_after"],
            close_26["close_id"],
        )
        self.assertEqual(
            heal["pointer_after_date"],
            "2026-09-26",
        )
        self.assertEqual(
            heal["authoritative_source_origin"],
            "native_verified_formal_close",
        )
        self.assertEqual(
            heal["source_error_code"],
            "AUDIT-STALE-RUNTIME-HEAD-002",
        )
        self.assertFalse(heal["absence_inferred_from_stale_pointer"])
        self.assertFalse(heal["local_date_rewritten"])
        self.assertFalse(heal["timeline_pointer_rewritten"])
        self.assertFalse(heal["live_wall_pointer_rewritten"])
        self.assertFalse(heal["master_wall_pointer_rewritten"])

        registry = second["run"]["metadata"]["canonical_heads"]
        self.assertTrue(
            registry["stale_runtime_head_self_heal_performed"]
        )
        self.assertEqual(
            registry["stale_runtime_head_self_heal"],
            heal,
        )
        self.assertEqual(
            registry["heads"]["formal_eod"]["head_id"],
            close_26["close_id"],
        )

        stage = next(
            item for item in second["stages"]
            if item["stage"] == "SELF_HEAL_STALE_RUNTIME_HEAD"
        )
        self.assertEqual(stage["status"], "PASS")
        self.assertEqual(stage["detail"], heal)

        supersession = next(
            item
            for item in registry["supersession_tracking"]["supersessions"]
            if item["head_key"] == "formal_eod"
        )
        self.assertEqual(
            supersession["superseded_head_id"],
            close_24["close_id"],
        )
        self.assertEqual(
            supersession["superseding_head_id"],
            close_26["close_id"],
        )

        with self.store.connect() as con:
            runtime_head = con.execute(
                """
                SELECT formal_eod_close_id,local_date
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            repair = con.execute(
                """
                SELECT * FROM relational_runtime_head_repairs
                WHERE repair_id=?
                """,
                (heal["repair_id"],),
            ).fetchone()
            repair_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_head_repairs
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]

        self.assertEqual(
            runtime_head["formal_eod_close_id"],
            close_26["close_id"],
        )
        self.assertEqual(runtime_head["local_date"], "2026-09-27")
        self.assertIsNotNone(repair)
        self.assertEqual(
            repair["stale_head_id"],
            close_24["close_id"],
        )
        self.assertEqual(
            repair["authoritative_head_id"],
            close_26["close_id"],
        )
        self.assertEqual(repair_count, 1)
        self.assertEqual(
            second["verification"]["checks"][
                "stale_runtime_head_self_heal_status"
            ],
            "HEALED",
        )
        self.assertTrue(
            second["verification"]["checks"][
                "stale_runtime_head_self_heal_performed"
            ]
        )
        self.assertEqual(
            second["verification"]["checks"][
                "stale_runtime_head_self_heal_repair_id"
            ],
            heal["repair_id"],
        )
        self.assertTrue(second["verification"]["ok"])

        historical = self.runtime.verify_consistency(
            self.relation_id,
            run_id=first["run"]["run_id"],
        )
        self.assertNotIn(
            "MSC-RC-CURRENT-HEADS-001",
            historical["errors"],
        )
        self.assertNotIn(
            "MSC-RC-HEAD-SUPERSESSION-001",
            historical["errors"],
        )

        third = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-27",
        )
        third_heal = third["run"]["metadata"][
            "stale_runtime_head_self_heal"
        ]
        self.assertEqual(third_heal["status"], "CURRENT")
        self.assertFalse(third_heal["performed"])
        with self.store.connect() as con:
            repair_count_after = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_head_repairs
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
        self.assertEqual(repair_count_after, 1)

    def test_stale_runtime_head_self_heal_refuses_formal_downgrade(self):
        def make_close(close_date: str, value: int):
            snapshot = self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="eod",
                as_of_time=f"{close_date}T19:59:00-05:00",
                coordinates=[
                    {
                        "node_key": "Aff",
                        "coordinate_key": "value",
                        "value": value,
                        "live_value": value,
                        "floor_value": value,
                        "confidence": 1,
                        "observability": "observed",
                        "source_type": "test",
                    }
                ],
            )
            return self.store.close_eod(
                relation_id=self.relation_id,
                close_date=close_date,
                snapshot_id=snapshot["snapshot_id"],
                source_horizon=f"{close_date}T19:59:00-05:00",
                summary=f"Frozen close {close_date}.",
            )

        close_24 = make_close("2026-09-24", 24)
        self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-24",
        )
        close_25 = make_close("2026-09-25", 25)
        close_26 = make_close("2026-09-26", 26)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_runtime_heads
                SET formal_eod_close_id=?
                WHERE relation_id=?
                """,
                (close_26["close_id"], self.relation_id),
            )

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-STALE-RUNTIME-HEAD-001",
        ):
            self.runtime.cold_start(
                self.relation_id,
                local_date="2026-09-25",
            )

        with self.store.connect() as con:
            runtime_head = con.execute(
                """
                SELECT formal_eod_close_id
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            run = con.execute(
                """
                SELECT status,error_code
                FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            repairs = con.execute(
                """
                SELECT COUNT(*) FROM relational_runtime_head_repairs
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()[0]
        self.assertEqual(
            runtime_head["formal_eod_close_id"],
            close_26["close_id"],
        )
        self.assertEqual(run["status"], "FAIL")
        self.assertEqual(
            run["error_code"],
            "MSC-RC-STALE-RUNTIME-HEAD-001",
        )
        self.assertEqual(repairs, 0)
        self.assertNotEqual(
            close_25["close_id"],
            close_26["close_id"],
        )
        self.assertNotEqual(
            close_24["close_id"],
            close_26["close_id"],
        )

    def test_artifact_resolver_rejects_stale_and_incompatible_versions(self):
        simulator_rc7 = self.runtime.register_runtime_artifact(
            relation_id=self.relation_id,
            artifact_key="simulator",
            version="RC7",
            semantic_schema="LT-SIM-RC7",
            status="COMPLETE",
            compatibility_marker="COMPATIBLE",
            precedence=7,
            source_ref="simulator-rc7",
            as_of="2026-09-11T12:00:00-05:00",
            required_for_boot=True,
        )
        simulator_rc8 = self.runtime.register_runtime_artifact(
            relation_id=self.relation_id,
            artifact_key="simulator",
            version="RC8",
            semantic_schema="LT-SIM-RC8",
            status="COMPLETE",
            compatibility_marker="INCOMPATIBLE",
            precedence=30,
            source_ref="simulator-rc8",
            as_of="2026-09-13T12:00:00-05:00",
            required_for_boot=True,
        )
        simulator_v22 = self.runtime.register_runtime_artifact(
            relation_id=self.relation_id,
            artifact_key="simulator",
            version="V2.2-COMPLETE",
            semantic_schema="MSC-RELATIONAL-SIMULATOR-2.2",
            status="COMPLETE",
            compatibility_marker="COMPATIBLE",
            precedence=22,
            source_ref="simulator-v2.2-complete",
            as_of="2026-09-13T11:00:00-05:00",
            required_for_boot=True,
        )
        calibration_old = self.runtime.register_runtime_artifact(
            relation_id=self.relation_id,
            artifact_key="calibration",
            version="LT-RS-CAL-0.7",
            semantic_schema="LT-RS-CAL",
            status="SUPERSEDED",
            compatibility_marker="COMPATIBLE",
            precedence=7,
            source_ref="calibration-0.7",
            as_of="2026-09-12T10:00:00-05:00",
            required_for_boot=True,
        )
        calibration_current = self.runtime.register_runtime_artifact(
            relation_id=self.relation_id,
            artifact_key="calibration",
            version="LT-RS-CAL-0.8",
            semantic_schema="LT-RS-CAL",
            status="PROMOTED",
            compatibility_marker="COMPATIBLE",
            precedence=8,
            source_ref="calibration-0.8",
            as_of="2026-09-13T10:00:00-05:00",
            required_for_boot=True,
        )

        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        resolution = run["run"]["metadata"]["artifact_resolution"]
        self.assertEqual(
            resolution["schema"],
            "MSC-RELATIONAL-ARTIFACT-RESOLVER-1.0",
        )
        self.assertEqual(resolution["owner"], "ArtifactResolver")
        self.assertEqual(resolution["status"], "PASS")
        self.assertEqual(resolution["blocking_keys"], [])
        self.assertFalse(resolution["filesystem_mtime_used"])
        self.assertTrue(
            resolution["registration_time_is_not_version_authority"]
        )
        self.assertFalse(
            resolution["missing_required_artifact_falls_back_to_stale"]
        )
        self.assertFalse(resolution["stale_runtime_pointer_rewritten"])
        self.assertFalse(
            resolution["stale_runtime_head_self_heal_performed"]
        )
        self.assertEqual(
            resolution["selected"]["simulator"]["artifact_id"],
            simulator_v22["artifact_id"],
        )
        self.assertEqual(
            resolution["selected"]["calibration"]["artifact_id"],
            calibration_current["artifact_id"],
        )

        rejected = {
            item["artifact_id"]: item
            for item in resolution["rejected"]
        }
        self.assertEqual(
            rejected[simulator_rc7["artifact_id"]]["reason"],
            "STALE_VERSION",
        )
        self.assertEqual(
            rejected[simulator_rc8["artifact_id"]]["reason"],
            "INCOMPATIBLE",
        )
        self.assertEqual(
            rejected[calibration_old["artifact_id"]]["reason"],
            "UNPROMOTED_OR_STALE_STATUS",
        )

        registry = run["run"]["metadata"]["canonical_heads"]
        self.assertEqual(
            registry["heads"]["simulator"]["head_id"],
            simulator_v22["artifact_id"],
        )
        self.assertEqual(
            registry["heads"]["simulator"]["detail"]["version"],
            "V2.2-COMPLETE",
        )
        self.assertEqual(
            registry["heads"]["calibration"]["head_id"],
            calibration_current["artifact_id"],
        )
        self.assertEqual(
            registry["heads"]["calibration"]["detail"]["version"],
            "LT-RS-CAL-0.8",
        )
        self.assertTrue(
            registry["artifact_anti_staleness_resolution_included"]
        )
        self.assertEqual(
            registry["artifact_anti_staleness_resolution"],
            resolution,
        )
        self.assertFalse(registry["anti_staleness_repair_performed"])
        self.assertFalse(
            registry["stale_runtime_head_self_heal_performed"]
        )

        anti_stale_stage = next(
            item for item in run["stages"]
            if item["stage"]
            == "RUN_ARTIFACT_RESOLVER_ANTI_STALENESS_CHECK"
        )
        self.assertEqual(anti_stale_stage["status"], "PASS")
        self.assertEqual(anti_stale_stage["detail"], resolution)
        self.assertEqual(
            run["verification"]["checks"]["artifact_resolver_schema"],
            "MSC-RELATIONAL-ARTIFACT-RESOLVER-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"]["artifact_selected_count"],
            2,
        )
        self.assertEqual(
            run["verification"]["checks"]["artifact_rejected_count"],
            3,
        )
        self.assertTrue(run["verification"]["ok"])

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        self.assertEqual(
            second["run"]["metadata"]["canonical_heads"]["heads"][
                "simulator"
            ]["head_id"],
            simulator_v22["artifact_id"],
        )
        self.assertEqual(
            second["run"]["metadata"]["canonical_heads"]["heads"][
                "calibration"
            ]["head_id"],
            calibration_current["artifact_id"],
        )
        self.assertEqual(
            second["run"]["metadata"]["canonical_heads"][
                "supersession_tracking"
            ]["supersessions"],
            [],
        )

    def test_required_stale_only_artifact_blocks_boot_without_fallback(self):
        stale = self.runtime.register_runtime_artifact(
            relation_id=self.relation_id,
            artifact_key="simulator",
            version="RC8-STALE",
            semantic_schema="LT-SIM-RC8",
            status="SUPERSEDED",
            compatibility_marker="COMPATIBLE",
            precedence=8,
            source_ref="simulator-stale-only",
            as_of="2026-09-14T12:00:00-05:00",
            required_for_boot=True,
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-ARTIFACT-STALE-001",
        ):
            self.runtime.cold_start(
                self.relation_id,
                local_date="2026-09-15",
            )

        with self.store.connect() as con:
            run = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            stages = con.execute(
                """
                SELECT phase,stage,status,detail_json
                FROM relational_stage_results
                WHERE run_id=?
                ORDER BY ordinal
                """,
                (run["run_id"],),
            ).fetchall()
            runtime_head = con.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()

        self.assertEqual(run["status"], "FAIL")
        self.assertEqual(
            run["error_code"],
            "MSC-RC-ARTIFACT-STALE-001",
        )
        self.assertIsNone(runtime_head)
        self.assertEqual(
            [(row["stage"], row["status"]) for row in stages],
            [
                ("LOAD_BOOT_MANIFEST", "PASS"),
                ("LOAD_EXECUTION_PLAN", "PASS"),
                ("RESOLVE_LOCAL_DATE", "PASS"),
                (
                    "RUN_ARTIFACT_RESOLVER_ANTI_STALENESS_CHECK",
                    "BLOCKED",
                ),
            ],
        )
        detail = __import__("json").loads(stages[-1]["detail_json"])
        self.assertEqual(detail["blocking_keys"], ["simulator"])
        self.assertEqual(
            detail["rejected"][0]["artifact_id"],
            stale["artifact_id"],
        )
        self.assertEqual(
            detail["rejected"][0]["reason"],
            "UNPROMOTED_OR_STALE_STATUS",
        )
        self.assertFalse(
            detail["missing_required_artifact_falls_back_to_stale"]
        )
        self.assertFalse(detail["stale_runtime_pointer_rewritten"])
        self.assertFalse(
            detail["stale_runtime_head_self_heal_performed"]
        )

    def test_canonical_head_pointer_disagreement_fails_readback(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="canonical-head-mismatch",
            source_revision_id="8" * 64,
            evidence_unit_id="canonical-head-mismatch-message",
            event_time="2026-09-15T09:00:00-05:00",
            available_to_engine_at="2026-09-15T09:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Canonical head mismatch fixture",
        )
        live = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="live",
            as_of_time="2026-09-15T09:05:00-05:00",
            event_id=event["event_id"],
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 1,
                    "live_value": 1,
                    "floor_value": 1,
                    "confidence": 1,
                    "observability": "observed",
                    "source_type": "test",
                }
            ],
        )
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        self.assertEqual(
            run["run"]["metadata"]["canonical_heads"]["heads"][
                "master_wall_overlay"
            ]["head_id"],
            live["snapshot_id"],
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_runtime_heads
                SET latest_snapshot_id='stale-head'
                WHERE relation_id=?
                """,
                (self.relation_id,),
            )
        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run["run"]["run_id"],
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "MSC-RC-CURRENT-HEADS-001",
            verification["errors"],
        )

    def test_daily_state_baseline_does_not_rebind_on_same_day_load(self):
        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-16",
        )
        first_state = first["run"]["metadata"]["daily_state"]
        self.assertIsNone(first_state["prior_formal_eod_close_id"])

        snapshot = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="eod",
            as_of_time="2026-09-15T20:00:00-05:00",
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 1,
                    "live_value": 1,
                    "floor_value": 1,
                    "confidence": 1,
                    "observability": "observed",
                    "source_type": "test",
                }
            ],
        )
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO eod_closes(
                    close_id,relation_id,close_date,snapshot_id,
                    prior_close_id,source_horizon,architecture_version,
                    measurement_architecture,summary,frozen,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    "late-prior-close",
                    self.relation_id,
                    "2026-09-15",
                    snapshot["snapshot_id"],
                    None,
                    "2026-09-15T20:00:00-05:00",
                    "test",
                    "test",
                    "Late-arriving frozen prior close.",
                    1,
                    "2026-09-16T10:00:00-05:00",
                ),
            )

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-16",
        )
        resolution = next(
            item for item in second["stages"]
            if item["stage"] == "RESOLVE_PREVIOUS_FORMAL_EOD"
        )["detail"]["resolution"]
        self.assertEqual(
            resolution["selected_close_id"],
            "late-prior-close",
        )

        second_state = second["run"]["metadata"]["daily_state"]
        self.assertEqual(
            second_state["daily_state_id"],
            first_state["daily_state_id"],
        )
        self.assertIsNone(second_state["prior_formal_eod_close_id"])
        self.assertIsNone(second_state["prior_formal_eod_close_date"])
        self.assertIsNone(second_state["prior_formal_eod_source_origin"])
        self.assertFalse(
            second_state["prior_baseline_rebound_on_load"]
        )
        self.assertTrue(
            second["contracts"][
                "daily_state_baseline_lineage_frozen_at_creation"
            ]
        )

    def test_closed_daily_state_is_loaded_without_reopening(self):
        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        state_id = first["run"]["metadata"]["daily_state"][
            "daily_state_id"
        ]
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_daily_states
                SET status='CLOSED',updated_at=?
                WHERE daily_state_id=?
                """,
                ("2026-09-15T20:00:00-05:00", state_id),
            )

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        state = second["run"]["metadata"]["daily_state"]
        self.assertEqual(state["daily_state_id"], state_id)
        self.assertEqual(state["status"], "CLOSED")
        self.assertEqual(
            second["run"]["metadata"]["day_rollover"][
                "current_day_status"
            ],
            "CLOSED",
        )
        self.assertEqual(
            second["verification"]["checks"]["daily_state_status"],
            "CLOSED",
        )
        self.assertTrue(state["loaded"])
        self.assertFalse(state["created"])
        self.assertTrue(
            second["contracts"]["daily_state_load_does_not_reopen_closed_day"]
        )

    def test_next_local_day_rolls_forward_without_yesterday_backfill(self):
        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-16",
        )
        rollover = second["run"]["metadata"]["day_rollover"]
        self.assertEqual(rollover["status"], "ROLLOVER")
        self.assertEqual(
            rollover["active_runtime_date_before"],
            "2026-09-15",
        )
        self.assertEqual(
            rollover["target_local_date"],
            "2026-09-16",
        )
        self.assertTrue(rollover["rolled_over"])
        self.assertTrue(rollover["fresh_observation_window"])
        self.assertEqual(
            rollover["prior_state_role"],
            "baseline_only",
        )
        self.assertFalse(rollover["prior_day_evidence_backfilled"])
        self.assertTrue(rollover["unresolved_branches_preserved"])
        self.assertFalse(rollover["branch_state_mutated"])
        self.assertFalse(
            rollover["daily_state_materialization_deferred"]
        )
        self.assertFalse(
            rollover["event_register_materialization_deferred"]
        )

        with self.store.connect() as con:
            head = con.execute(
                """
                SELECT local_date,latest_run_id
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
        self.assertEqual(head["local_date"], "2026-09-16")
        self.assertEqual(
            head["latest_run_id"],
            second["run"]["run_id"],
        )
        self.assertNotEqual(
            first["run"]["run_id"],
            second["run"]["run_id"],
        )

        daily_stage = next(
            item for item in second["stages"]
            if item["stage"]
            == "CREATE_OR_LOAD_CURRENT_DAY_DAILY_STATE"
        )
        register_stage = next(
            item for item in second["stages"]
            if item["stage"]
            == "CREATE_OR_LOAD_CURRENT_DAY_EVENT_REGISTER"
        )
        self.assertEqual(daily_stage["status"], "PASS")
        self.assertEqual(register_stage["status"], "PASS")
        self.assertEqual(
            daily_stage["detail"]["schema"],
            "MSC-RELATIONAL-DAILY-STATE-1.0",
        )
        self.assertEqual(
            daily_stage["detail"]["local_date"],
            "2026-09-16",
        )
        self.assertEqual(daily_stage["detail"]["status"], "OPEN")
        self.assertTrue(daily_stage["detail"]["created"])
        self.assertFalse(daily_stage["detail"]["loaded"])
        self.assertEqual(daily_stage["detail"]["morning_telemetry"], {})
        self.assertEqual(daily_stage["detail"]["objectives"], [])
        self.assertEqual(daily_stage["detail"]["observations"], [])
        self.assertEqual(daily_stage["detail"]["unknowns"], [])
        self.assertFalse(
            daily_stage["detail"]["prior_day_observations_copied"]
        )
        self.assertEqual(
            register_stage["detail"]["schema"],
            "MSC-RELATIONAL-CURRENT-DAY-EVENT-REGISTER-1.0",
        )
        self.assertEqual(
            register_stage["detail"]["local_date"],
            "2026-09-16",
        )
        self.assertEqual(register_stage["detail"]["status"], "OPEN")
        self.assertTrue(register_stage["detail"]["created"])
        self.assertFalse(register_stage["detail"]["loaded"])
        self.assertEqual(register_stage["detail"]["packet_index"], [])
        self.assertEqual(
            register_stage["detail"]["packet_cursor_sequence"],
            0,
        )
        self.assertEqual(
            register_stage["detail"]["processed_horizon_sequence"],
            0,
        )
        self.assertFalse(
            register_stage["detail"]["prior_day_packets_copied"]
        )
        self.assertTrue(
            second["contracts"]["prior_day_evidence_backfill_forbidden"]
        )
        self.assertTrue(
            second["contracts"][
                "unresolved_branches_preserved_across_rollover"
            ]
        )

    def test_stale_backward_runtime_date_is_rejected(self):
        self.runtime.cold_start(self.relation_id, local_date="2026-09-15")
        with self.assertRaisesRegex(ValueError, "MSC-RC-DAY-ROLLOVER-001"):
            self.runtime.cold_start(
                self.relation_id,
                local_date="2026-09-14",
            )

    def test_receipt_mismatch_fails_post_commit_verification(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_runtime_heads
                SET latest_writeback_receipt_id='stale-receipt'
                WHERE relation_id=?
                """,
                (self.relation_id,),
            )
        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run["run"]["run_id"],
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "GE2-RECEIPT-COHERENCE-001",
            verification["errors"],
        )

    def test_missing_feature_or_dashboard_section_invalidates_runtime(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        run_id = run["run"]["run_id"]
        with self.store.connect() as con:
            con.execute(
                """
                DELETE FROM relational_feature_results
                WHERE run_id=? AND feature_key=?
                """,
                (run_id, next(iter(FEATURE_REGISTRY))),
            )
            con.execute(
                """
                DELETE FROM relational_dashboard_audit
                WHERE run_id=? AND section_key=?
                """,
                (run_id, DASHBOARD_SECTIONS[0]),
            )
        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run_id,
        )
        self.assertFalse(verification["ok"])
        self.assertIn("MSC-RC-FEATURE-OMISSION-001", verification["errors"])
        self.assertIn("MSC-RC-DASH-CONTRACT-015", verification["errors"])

    def test_temporal_learning_keeps_channel_and_context_regimes_separate(self):
        samples = [
            ("telegram", "normal", 20),
            ("telegram", "normal", 30),
            ("telegram", "normal", 40),
            ("telegram", "normal", 50),
            ("telegram", "normal", 60),
            ("telegram", "travel", 600),
            ("sms", "normal", 120),
        ]
        for index, (channel, regime, seconds) in enumerate(samples, start=1):
            self.runtime.record_temporal_sample(
                relation_id=self.relation_id,
                event_id=None,
                channel=channel,
                context_regime=regime,
                sample_kind="post_view_latency",
                sample_seconds=seconds,
                eligible=True,
                observed_at=f"2026-09-15T12:{index:02d}:00-05:00",
            )

        normal = self.runtime.temporal_model(
            self.relation_id,
            channel="telegram",
            context_regime="normal",
        )
        self.assertEqual(normal["n"], 5)
        self.assertEqual(normal["status"], "PASS")
        self.assertEqual(normal["median_seconds"], 40.0)
        self.assertFalse(normal["provisional"])
        self.assertFalse(normal["unseen_elapsed_is_latency"])
        self.assertFalse(normal["timing_overrides_gates"])

        travel = self.runtime.temporal_model(
            self.relation_id,
            channel="telegram",
            context_regime="travel",
        )
        self.assertEqual(travel["n"], 1)
        self.assertEqual(travel["status"], "PARTIAL")
        self.assertTrue(travel["provisional"])


    def test_sent_reply_latency_matches_learning_thor_context_samples(self):
        def event(tag, when, *, tier="tier1"):
            return self.store.record_event(
                relation_id=self.relation_id,
                source_kind="learning_thor_interaction",
                source_ref="ge-temporal-learning-sept15",
                source_revision_id="temporal-v1",
                evidence_unit_id=tag,
                event_time=when,
                available_to_engine_at=when,
                source_tier=tier,
                modality="message",
                channel="DM",
                actor_person_id=(
                    "person-a" if tag.startswith("sent") else "person-b"
                ),
                target_person_id=(
                    "person-b" if tag.startswith("sent") else "person-a"
                ),
                summary=tag,
            )

        fixtures = [
            ("09:09:00", "09:14:00", 300.0),
            ("09:16:00", "09:17:00", 60.0),
            ("09:39:00", "09:41:00", 120.0),
            ("10:33:00", "10:36:00", 180.0),
            ("14:28:00", "14:30:00", 120.0),
        ]
        samples = []
        for index, (sent_clock, reply_clock, expected) in enumerate(
            fixtures, start=1
        ):
            sent = event(
                f"sent-{index}",
                f"2026-09-15T{sent_clock}-05:00",
            )
            reply = event(
                f"reply-{index}",
                f"2026-09-15T{reply_clock}-05:00",
            )
            sample = self.runtime.record_sent_reply_latency(
                relation_id=self.relation_id,
                sent_event_id=sent["event_id"],
                reply_event_id=reply["event_id"],
                context_regime="normal",
                source_use="CONTEXTUAL_REPLY_NO_EXACT_SEEN",
            )
            self.assertEqual(sample["latency_seconds"], expected)
            self.assertEqual(sample["gross_elapsed_seconds"], expected)
            self.assertEqual(sample["status"], "ELIGIBLE")
            self.assertTrue(sample["eligible"])
            self.assertFalse(sample["metadata"]["seen_timestamp_consumed"])

        model = self.runtime.temporal_model(
            self.relation_id,
            channel="DM",
            context_regime="normal",
            sample_kind="sent_to_reply_latency",
        )
        self.assertEqual(model["n"], 5)
        self.assertEqual(model["status"], "PARTIAL")
        self.assertEqual(model["median_seconds"], 120.0)
        self.assertEqual(
            model["observed_range_seconds"],
            [60.0, 300.0],
        )
        self.assertEqual(model["stable_window"], "UNRESOLVED")
        self.assertTrue(model["provisional"])
        self.assertEqual(
            model["source_status"],
            "GROWING_CONTEXTUAL_SAMPLE_SET_DO_NOT_MERGE_WITH_POST_VIEW",
        )
        self.assertFalse(model["post_view_samples_merged"])
        self.assertFalse(model["seen_timestamp_consumed"])
        self.assertFalse(model["intent_inferred_from_latency"])

    def test_sent_reply_latency_preserves_source_tier_and_raw_evidence(self):
        sent = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="tiered-temporal-source",
            source_revision_id="v1",
            evidence_unit_id="sent-tier1",
            event_time="2026-09-15T11:10:00-05:00",
            available_to_engine_at="2026-09-15T11:10:30-05:00",
            source_tier="tier1",
            modality="message",
            channel="DM",
            actor_person_id="person-a",
            target_person_id="person-b",
            summary="sent",
        )
        reply = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="tiered-temporal-source",
            source_revision_id="v1",
            evidence_unit_id="reply-tier2",
            event_time="2026-09-15T11:12:00-05:00",
            available_to_engine_at="2026-09-15T11:12:30-05:00",
            source_tier="tier2",
            modality="message",
            channel="DM",
            actor_person_id="person-b",
            target_person_id="person-a",
            summary="reply",
        )
        with self.store.connect() as con:
            before = [
                dict(row)
                for row in con.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id IN (?,?)
                    ORDER BY ingest_sequence
                    """,
                    (sent["event_id"], reply["event_id"]),
                ).fetchall()
            ]

        sample = self.runtime.record_sent_reply_latency(
            relation_id=self.relation_id,
            sent_event_id=sent["event_id"],
            reply_event_id=reply["event_id"],
            context_regime="normal",
            source_use="R_TRANSMISSION_CONTEXT_SAMPLE_NO_EXACT_SEEN",
        )
        repeated = self.runtime.record_sent_reply_latency(
            relation_id=self.relation_id,
            sent_event_id=sent["event_id"],
            reply_event_id=reply["event_id"],
            context_regime="normal",
            source_use="R_TRANSMISSION_CONTEXT_SAMPLE_NO_EXACT_SEEN",
        )
        with self.store.connect() as con:
            after = [
                dict(row)
                for row in con.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id IN (?,?)
                    ORDER BY ingest_sequence
                    """,
                    (sent["event_id"], reply["event_id"]),
                ).fetchall()
            ]

        self.assertEqual(sample["sent_source_tier"], "tier1")
        self.assertEqual(sample["reply_source_tier"], "tier2")
        self.assertEqual(sample["derived_source_tier"], "tier2")
        self.assertFalse(sample["metadata"]["source_tier_upgraded"])
        self.assertFalse(sample["metadata"]["raw_evidence_mutated"])
        self.assertEqual(before, after)
        self.assertEqual(repeated["sample_id"], sample["sample_id"])
        self.assertTrue(repeated["deduplicated"])
        with self.store.connect() as con:
            projection = con.execute(
                """
                SELECT sample_kind,sample_seconds,eligible
                FROM relational_temporal_samples
                WHERE sample_id=?
                """,
                (
                    sample["metadata"][
                        "generic_temporal_sample_id"
                    ],
                ),
            ).fetchone()
        self.assertIsNotNone(projection)
        self.assertEqual(
            projection["sample_kind"],
            "sent_to_reply_latency",
        )
        self.assertEqual(projection["sample_seconds"], 120.0)
        self.assertEqual(projection["eligible"], 1)

    def test_sent_reply_latency_ambiguous_pair_stays_unknown(self):
        sent = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="ambiguous-temporal",
            source_revision_id="v1",
            evidence_unit_id="sent",
            event_time="2026-09-15T12:00:00-05:00",
            available_to_engine_at="2026-09-15T12:00:00-05:00",
            source_tier="tier1",
            modality="message",
            channel="DM",
            summary="sent",
        )
        reply = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="ambiguous-temporal",
            source_revision_id="v1",
            evidence_unit_id="possible-reply",
            event_time="2026-09-15T12:03:00-05:00",
            available_to_engine_at="2026-09-15T12:03:00-05:00",
            source_tier="tier1",
            modality="message",
            channel="DM",
            summary="possible reply",
        )
        sample = self.runtime.record_sent_reply_latency(
            relation_id=self.relation_id,
            sent_event_id=sent["event_id"],
            reply_event_id=reply["event_id"],
            context_regime="normal",
            pairing_status="AMBIGUOUS",
            pairing_basis="adjacency_without_reply_target",
        )
        self.assertEqual(sample["status"], "UNKNOWN")
        self.assertFalse(sample["eligible"])
        self.assertIsNone(sample["latency_seconds"])
        self.assertEqual(
            sample["exclusion_reason"],
            "ambiguous_reply_pair",
        )
        model = self.runtime.sent_reply_latency_model(
            self.relation_id,
            channel="DM",
            context_regime="normal",
        )
        self.assertEqual(model["n"], 0)
        self.assertEqual(model["status"], "UNKNOWN")

    def test_sent_reply_latency_explicit_censored_cross_day_is_not_latency(self):
        sent = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="cross-day-temporal",
            source_revision_id="v1",
            evidence_unit_id="sent-cross-day",
            event_time="2026-09-14T19:07:00-05:00",
            available_to_engine_at="2026-09-14T19:07:00-05:00",
            source_tier="tier1",
            modality="message",
            channel="DM",
            summary="sent before offline interval",
        )
        reply = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="cross-day-temporal",
            source_revision_id="v1",
            evidence_unit_id="reply-cross-day",
            event_time="2026-09-15T02:32:00-05:00",
            available_to_engine_at="2026-09-15T02:32:00-05:00",
            source_tier="tier1",
            modality="message",
            channel="DM",
            summary="return after offline interval",
        )
        sample = self.runtime.record_sent_reply_latency(
            relation_id=self.relation_id,
            sent_event_id=sent["event_id"],
            reply_event_id=reply["event_id"],
            context_regime="unknown",
            eligible=False,
            exclusion_reason="context_censored_offline_interval",
            source_use="CROSS_DAY_OFFLINE_SLEEP_CENSORED_RETURN",
        )
        self.assertEqual(sample["gross_elapsed_seconds"], 26700.0)
        self.assertIsNone(sample["latency_seconds"])
        self.assertEqual(sample["status"], "EXCLUDED")
        self.assertFalse(sample["eligible"])
        model = self.runtime.sent_reply_latency_model(
            self.relation_id,
            channel="DM",
        )
        self.assertEqual(model["n"], 0)
        self.assertFalse(
            model["gross_elapsed_without_eligibility_is_latency"]
        )



    def _seen_reply_event(
        self,
        tag,
        sent_at,
        seen_at,
        reply_at,
        *,
        seen_precision="exact",
        presence_derived=False,
        checkmark_derived=False,
        source_tier="tier1",
    ):
        sent = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref=f"seen-reply-{tag}",
            source_revision_id="temporal-v1",
            evidence_unit_id=f"sent-{tag}",
            event_time=sent_at,
            available_to_engine_at=sent_at,
            source_tier=source_tier,
            modality="message",
            channel="DM",
            actor_person_id="person-a",
            target_person_id="person-b",
            summary="sent",
            metadata={
                "telegram_seen_at": seen_at,
                "telegram_read_receipts": {
                    "schema": "MSC-TELEGRAM-SEEN-1.0",
                    "receipt_count": 1,
                    "seen_by": ["person-b"],
                    "earliest_seen_at": seen_at,
                    "earliest_seen_precision": seen_precision,
                    "exact_message_seen": True,
                    "message_specific": True,
                    "presence_derived": presence_derived,
                    "checkmark_derived": checkmark_derived,
                    "seen_implies_reply": False,
                    "read_receipt_moves_relational_state": False,
                },
            },
        )
        reply = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref=f"seen-reply-{tag}",
            source_revision_id="temporal-v1",
            evidence_unit_id=f"reply-{tag}",
            event_time=reply_at,
            available_to_engine_at=reply_at,
            source_tier=source_tier,
            modality="message",
            channel="DM",
            actor_person_id="person-b",
            target_person_id="person-a",
            summary="reply",
        )
        return sent, reply

    def test_seen_reply_latency_matches_exact_learning_thor_samples(self):
        first_sent, first_reply = self._seen_reply_event(
            "one-minute",
            "2026-09-11T09:00:00-05:00",
            "2026-09-11T09:02:00-05:00",
            "2026-09-11T09:03:00-05:00",
        )
        second_sent, second_reply = self._seen_reply_event(
            "zero-minute",
            "2026-09-12T09:07:00-05:00",
            "2026-09-12T11:01:00-05:00",
            "2026-09-12T11:01:00-05:00",
        )

        first = self.runtime.record_seen_reply_latency(
            relation_id=self.relation_id,
            sent_event_id=first_sent["event_id"],
            reply_event_id=first_reply["event_id"],
            context_regime="normal",
            source_use="VALID_POST_VIEW_SAMPLE",
        )
        second = self.runtime.record_seen_reply_latency(
            relation_id=self.relation_id,
            sent_event_id=second_sent["event_id"],
            reply_event_id=second_reply["event_id"],
            context_regime="normal",
            source_use="VALID_POST_VIEW_SAMPLE",
        )

        self.assertEqual(first["latency_seconds"], 60.0)
        self.assertEqual(second["latency_seconds"], 0.0)
        self.assertEqual(first["seen_precision"], "exact")
        self.assertEqual(first["seen_by"], ["person-b"])
        self.assertTrue(first["metadata"]["message_specific_seen"])
        self.assertFalse(first["metadata"]["presence_derived_seen"])
        self.assertFalse(first["metadata"]["checkmark_derived_seen"])
        self.assertFalse(first["metadata"]["seen_timestamp_inferred"])

        model = self.runtime.temporal_model(
            self.relation_id,
            channel="DM",
            context_regime="normal",
            sample_kind="post_view_latency",
        )
        self.assertEqual(model["n"], 2)
        self.assertEqual(model["status"], "PARTIAL")
        self.assertEqual(model["source_status"], "PROVISIONAL_LOW_N")
        self.assertEqual(
            model["exact_completed_samples_seconds"],
            [0.0, 60.0],
        )
        self.assertEqual(model["median_seconds"], 30.0)
        self.assertEqual(
            model["observed_range_seconds"],
            [0.0, 60.0],
        )
        self.assertEqual(model["stable_window"], "UNRESOLVED")
        self.assertTrue(model["provisional"])
        self.assertFalse(model["sent_reply_samples_merged"])
        self.assertFalse(model["presence_derived_seen_allowed"])
        self.assertFalse(model["checkmark_derived_seen_allowed"])
        self.assertFalse(model["inferred_seen_timestamp_allowed"])
        self.assertFalse(model["no_reply_becomes_latency"])

    def test_seen_reply_latency_requires_exact_message_specific_seen(self):
        cases = [
            (
                "presence",
                "exact",
                True,
                False,
                "SeenAt must be exact message-specific telemetry",
            ),
            (
                "checkmark",
                "exact",
                False,
                True,
                "SeenAt must be exact message-specific telemetry",
            ),
            (
                "timezone-unresolved",
                "exact_clock_timezone_unresolved",
                False,
                False,
                "SeenAt must be exact message-specific telemetry",
            ),
        ]
        for tag, precision, presence, checkmark, error in cases:
            sent, reply = self._seen_reply_event(
                tag,
                "2026-09-15T09:00:00-05:00",
                "2026-09-15T09:02:00-05:00",
                "2026-09-15T09:03:00-05:00",
                seen_precision=precision,
                presence_derived=presence,
                checkmark_derived=checkmark,
            )
            with self.assertRaisesRegex(ValueError, error):
                self.runtime.record_seen_reply_latency(
                    relation_id=self.relation_id,
                    sent_event_id=sent["event_id"],
                    reply_event_id=reply["event_id"],
                    context_regime="normal",
                )

    def test_seen_reply_latency_preserves_evidence_and_persists_projection(self):
        sent, reply = self._seen_reply_event(
            "provenance",
            "2026-09-15T10:00:00-05:00",
            "2026-09-15T10:04:00-05:00",
            "2026-09-15T10:06:00-05:00",
            source_tier="tier2",
        )
        with self.store.connect() as con:
            before = [
                dict(row)
                for row in con.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id IN (?,?)
                    ORDER BY ingest_sequence
                    """,
                    (sent["event_id"], reply["event_id"]),
                ).fetchall()
            ]

        sample = self.runtime.record_seen_reply_latency(
            relation_id=self.relation_id,
            sent_event_id=sent["event_id"],
            reply_event_id=reply["event_id"],
            context_regime="normal",
            source_use="VALID_POST_VIEW_SAMPLE",
        )
        repeated = self.runtime.record_seen_reply_latency(
            relation_id=self.relation_id,
            sent_event_id=sent["event_id"],
            reply_event_id=reply["event_id"],
            context_regime="normal",
            source_use="VALID_POST_VIEW_SAMPLE",
        )
        with self.store.connect() as con:
            after = [
                dict(row)
                for row in con.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id IN (?,?)
                    ORDER BY ingest_sequence
                    """,
                    (sent["event_id"], reply["event_id"]),
                ).fetchall()
            ]
            projection = con.execute(
                """
                SELECT sample_kind,sample_seconds,eligible
                FROM relational_temporal_samples
                WHERE sample_id=?
                """,
                (
                    sample["metadata"][
                        "generic_temporal_sample_id"
                    ],
                ),
            ).fetchone()

        self.assertEqual(before, after)
        self.assertEqual(sample["derived_source_tier"], "tier2")
        self.assertFalse(sample["metadata"]["source_tier_upgraded"])
        self.assertFalse(sample["metadata"]["raw_evidence_mutated"])
        self.assertEqual(repeated["sample_id"], sample["sample_id"])
        self.assertTrue(repeated["deduplicated"])
        self.assertIsNotNone(projection)
        self.assertEqual(projection["sample_kind"], "post_view_latency")
        self.assertEqual(projection["sample_seconds"], 120.0)
        self.assertEqual(projection["eligible"], 1)

    def test_seen_reply_latency_rejects_seen_after_reply(self):
        sent, reply = self._seen_reply_event(
            "chronology-conflict",
            "2026-09-15T12:00:00-05:00",
            "2026-09-15T12:05:00-05:00",
            "2026-09-15T12:03:00-05:00",
        )
        with self.assertRaisesRegex(
            ValueError,
            "reply EventTime precedes SeenAt",
        ):
            self.runtime.record_seen_reply_latency(
                relation_id=self.relation_id,
                sent_event_id=sent["event_id"],
                reply_event_id=reply["event_id"],
                context_regime="normal",
            )



    def _availability_event(
        self,
        tag,
        event_time,
        available_to_engine_at,
        *,
        actor_person_id="person-b",
        source_tier="tier1",
        summary="explicit availability boundary",
    ):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref=f"availability-{tag}",
            source_revision_id="temporal-v1",
            evidence_unit_id=tag,
            event_time=event_time,
            available_to_engine_at=available_to_engine_at,
            source_tier=source_tier,
            modality="message",
            channel="DM",
            actor_person_id=actor_person_id,
            target_person_id="person-a",
            summary=summary,
        )

    def test_availability_censoring_matches_explicit_sept15_closure(self):
        closure_event = self._availability_event(
            "sept15-bedtime-closure",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
            summary="I'm home, sleepy time / Bai",
        )
        with self.store.connect() as con:
            evidence_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (closure_event["event_id"],),
                ).fetchone()
            )
        boundary = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=closure_event["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_BEDTIME_AVAILABILITY_CLOSURE",
            source_use="CENSOR_LATER_LATENCY_INTERPRETATION",
        )
        result = self.runtime.assess_availability_censoring(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-15T16:45:00-05:00",
            interval_end="2026-09-15T19:59:00-05:00",
            knowledge_cutoff="2026-09-15T16:46:00-05:00",
            channel="DM",
            context_regime="unknown",
        )

        self.assertEqual(boundary["availability_state"], "CLOSED")
        self.assertEqual(
            boundary["boundary_kind"],
            "EXPLICIT_BEDTIME_AVAILABILITY_CLOSURE",
        )
        self.assertEqual(result["status"], "CENSORED")
        self.assertTrue(result["censored"])
        self.assertFalse(result["latency_eligible"])
        self.assertEqual(
            result["effective_state_at_start"],
            "CLOSED",
        )
        self.assertEqual(
            result["censored_from"],
            "2026-09-15T16:45:00-05:00",
        )
        self.assertIn(
            boundary["boundary_id"],
            result["censoring_boundary_ids"],
        )
        self.assertFalse(
            result["metadata"]["silence_alone_inferred_unavailable"]
        )
        self.assertFalse(result["metadata"]["sleep_window_inferred"])
        self.assertFalse(
            result["metadata"]["work_training_regime_inferred"]
        )
        self.assertFalse(result["metadata"]["travel_regime_inferred"])
        with self.store.connect() as con:
            evidence_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (closure_event["event_id"],),
                ).fetchone()
            )
        self.assertEqual(evidence_before, evidence_after)

    def test_availability_censoring_respects_available_to_engine_at(self):
        closure_event = self._availability_event(
            "late-known-closure",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
        )
        boundary = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=closure_event["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            source_use="CENSOR_LATER_LATENCY_INTERPRETATION",
        )
        before_known = self.runtime.assess_availability_censoring(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-15T16:45:00-05:00",
            interval_end="2026-09-15T17:00:00-05:00",
            knowledge_cutoff="2026-09-15T16:45:30-05:00",
            channel="DM",
        )
        after_known = self.runtime.assess_availability_censoring(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-15T16:45:00-05:00",
            interval_end="2026-09-15T17:00:00-05:00",
            knowledge_cutoff="2026-09-15T16:46:00-05:00",
            channel="DM",
        )

        self.assertEqual(before_known["status"], "UNKNOWN")
        self.assertFalse(before_known["censored"])
        self.assertFalse(before_known["latency_eligible"])
        self.assertNotIn(
            boundary["boundary_id"],
            before_known["boundary_ids"],
        )
        self.assertEqual(after_known["status"], "CENSORED")
        self.assertIn(
            boundary["boundary_id"],
            after_known["boundary_ids"],
        )
        self.assertTrue(
            after_known["metadata"]["knowledge_cutoff_enforced"]
        )

    def test_availability_censoring_silence_without_boundary_is_unknown(self):
        result = self.runtime.assess_availability_censoring(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-15T18:00:00-05:00",
            interval_end="2026-09-15T19:00:00-05:00",
            knowledge_cutoff="2026-09-15T19:00:00-05:00",
            channel="DM",
        )
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertFalse(result["censored"])
        self.assertFalse(result["latency_eligible"])
        self.assertEqual(result["boundary_ids"], [])
        self.assertEqual(
            result["reason"],
            "insufficient_explicit_availability_context",
        )
        self.assertFalse(
            result["metadata"]["silence_alone_inferred_unavailable"]
        )
        self.assertFalse(result["metadata"]["sleep_window_inferred"])

    def test_availability_censoring_generic_open_close_timeline(self):
        open_event = self._availability_event(
            "explicit-open",
            "2026-09-15T14:00:00-05:00",
            "2026-09-15T14:00:00-05:00",
            source_tier="tier2",
        )
        close_event = self._availability_event(
            "explicit-close",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
            source_tier="tier2",
        )
        opened = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=open_event["event_id"],
            availability_state="OPEN",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_AVAILABILITY_OPEN",
        )
        closed = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=close_event["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_AVAILABILITY_CLOSURE",
        )
        open_interval = self.runtime.assess_availability_censoring(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-15T14:30:00-05:00",
            interval_end="2026-09-15T15:00:00-05:00",
            knowledge_cutoff="2026-09-15T16:46:00-05:00",
            channel="DM",
        )
        crossing = self.runtime.assess_availability_censoring(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-15T16:40:00-05:00",
            interval_end="2026-09-15T16:50:00-05:00",
            knowledge_cutoff="2026-09-15T16:46:00-05:00",
            channel="DM",
        )
        crossing_repeat = self.runtime.assess_availability_censoring(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-15T16:40:00-05:00",
            interval_end="2026-09-15T16:50:00-05:00",
            knowledge_cutoff="2026-09-15T16:46:00-05:00",
            channel="DM",
        )
        repeated = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=close_event["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_AVAILABILITY_CLOSURE",
        )

        self.assertEqual(
            open_interval["status"],
            "UNCENSORED_EXPLICITLY_AVAILABLE",
        )
        self.assertTrue(open_interval["latency_eligible"])
        self.assertFalse(open_interval["censored"])
        self.assertEqual(open_interval["derived_source_tier"], "tier2")
        self.assertEqual(crossing["status"], "CENSORED")
        self.assertEqual(
            crossing["censored_from"],
            "2026-09-15T16:45:00-05:00",
        )
        self.assertIn(closed["boundary_id"], crossing["boundary_ids"])
        self.assertIn(opened["boundary_id"], crossing["boundary_ids"])
        self.assertEqual(
            crossing_repeat["assessment_id"],
            crossing["assessment_id"],
        )
        self.assertTrue(crossing_repeat["deduplicated"])
        self.assertEqual(repeated["boundary_id"], closed["boundary_id"])
        self.assertTrue(repeated["deduplicated"])



    def test_availability_censoring_preserves_contradictory_boundaries(self):
        open_event = self._availability_event(
            "conflict-open",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
        )
        close_event = self._availability_event(
            "conflict-close",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
        )
        opened = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=open_event["event_id"],
            availability_state="OPEN",
            subject_person_id="person-b",
        )
        closed = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=close_event["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
        )
        result = self.runtime.assess_availability_censoring(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-15T16:45:00-05:00",
            interval_end="2026-09-15T17:00:00-05:00",
            knowledge_cutoff="2026-09-15T16:46:00-05:00",
            channel="DM",
        )
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertFalse(result["censored"])
        self.assertFalse(result["latency_eligible"])
        self.assertEqual(
            result["reason"],
            "contradictory_explicit_availability_boundaries",
        )
        self.assertIn(opened["boundary_id"], result["boundary_ids"])
        self.assertIn(closed["boundary_id"], result["boundary_ids"])


    def _sleep_pending_event(
        self,
        tag,
        event_time,
        *,
        source_tier="tier1",
    ):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref=f"sleep-pending-{tag}",
            source_revision_id="sleep-window-v1",
            evidence_unit_id=tag,
            event_time=event_time,
            available_to_engine_at=event_time,
            source_tier=source_tier,
            modality="message",
            channel="DM",
            actor_person_id="person-a",
            target_person_id="person-b",
            summary="pending outbound branch fixture",
        )

    def test_sleep_window_explicit_bedtime_censors_pending_branch(self):
        pending = self._sleep_pending_event(
            "before-bedtime",
            "2026-09-15T16:40:00-05:00",
        )
        bedtime = self._availability_event(
            "explicit-sleep-start",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
            summary="I'm home, sleepy time / Bai",
        )
        with self.store.connect() as con:
            pending_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (pending["event_id"],),
                ).fetchone()
            )
            bedtime_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (bedtime["event_id"],),
                ).fetchone()
            )
        boundary = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=bedtime["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_BEDTIME_AVAILABILITY_CLOSURE",
            source_use="CENSOR_LATER_LATENCY_INTERPRETATION",
        )
        window = self.runtime.record_sleep_window(
            relation_id=self.relation_id,
            start_boundary_id=boundary["boundary_id"],
            subject_person_id="person-b",
        )
        result = self.runtime.assess_sleep_window_for_pending_branch(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            pending_event_id=pending["event_id"],
            observation_end="2026-09-15T19:00:00-05:00",
            knowledge_cutoff="2026-09-15T19:00:00-05:00",
        )
        repeat = self.runtime.assess_sleep_window_for_pending_branch(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            pending_event_id=pending["event_id"],
            observation_end="2026-09-15T19:00:00-05:00",
            knowledge_cutoff="2026-09-15T19:00:00-05:00",
        )

        self.assertEqual(window["status"], "OPEN")
        self.assertEqual(
            result["status"],
            "CENSORED_BY_EXPLICIT_SLEEP_WINDOW",
        )
        self.assertTrue(result["sleep_context_known"])
        self.assertFalse(result["gross_elapsed_latency_eligible"])
        self.assertFalse(result["negative_nonresponse_eligible"])
        self.assertFalse(result["branch_resolution_performed"])
        self.assertIn(
            window["sleep_window_id"],
            result["sleep_window_ids"],
        )
        self.assertTrue(
            result["metadata"]["sleep_overlap_explains_silence"]
        )
        self.assertFalse(
            result["metadata"]["cross_day_branch_persistence_performed"]
        )
        self.assertEqual(
            repeat["assessment_id"],
            result["assessment_id"],
        )
        self.assertTrue(repeat["deduplicated"])
        with self.store.connect() as con:
            pending_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (pending["event_id"],),
                ).fetchone()
            )
            bedtime_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (bedtime["event_id"],),
                ).fetchone()
            )
        self.assertEqual(pending_before, pending_after)
        self.assertEqual(bedtime_before, bedtime_after)

    def test_sleep_window_respects_start_knowledge_horizon(self):
        pending = self._sleep_pending_event(
            "late-known-bedtime-pending",
            "2026-09-15T16:40:00-05:00",
        )
        bedtime = self._availability_event(
            "late-known-sleep-start",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
        )
        boundary = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=bedtime["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_SLEEP_START",
        )
        self.runtime.record_sleep_window(
            relation_id=self.relation_id,
            start_boundary_id=boundary["boundary_id"],
        )
        before_known = self.runtime.assess_sleep_window_for_pending_branch(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            pending_event_id=pending["event_id"],
            observation_end="2026-09-15T17:00:00-05:00",
            knowledge_cutoff="2026-09-15T16:45:30-05:00",
        )
        after_known = self.runtime.assess_sleep_window_for_pending_branch(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            pending_event_id=pending["event_id"],
            observation_end="2026-09-15T17:00:00-05:00",
            knowledge_cutoff="2026-09-15T16:46:00-05:00",
        )

        self.assertEqual(before_known["status"], "UNKNOWN_SLEEP_CONTEXT")
        self.assertFalse(before_known["sleep_context_known"])
        self.assertEqual(before_known["sleep_window_ids"], [])
        self.assertEqual(
            after_known["status"],
            "CENSORED_BY_EXPLICIT_SLEEP_WINDOW",
        )
        self.assertTrue(after_known["sleep_context_known"])

    def test_sleep_window_does_not_promote_generic_availability_or_silence(self):
        pending = self._sleep_pending_event(
            "generic-closed-pending",
            "2026-09-14T19:07:00-05:00",
        )
        generic_closed = self._availability_event(
            "generic-offline",
            "2026-09-14T19:30:00-05:00",
            "2026-09-14T19:30:00-05:00",
            summary="offline availability context only",
        )
        boundary = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=generic_closed["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_AVAILABILITY_CLOSURE",
        )
        with self.assertRaisesRegex(
            ValueError,
            "generic availability closure cannot be reclassified as sleep",
        ):
            self.runtime.record_sleep_window(
                relation_id=self.relation_id,
                start_boundary_id=boundary["boundary_id"],
            )

        result = self.runtime.assess_sleep_window_for_pending_branch(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            pending_event_id=pending["event_id"],
            observation_end="2026-09-15T02:32:00-05:00",
            knowledge_cutoff="2026-09-15T02:32:00-05:00",
        )
        self.assertEqual(result["status"], "UNKNOWN_SLEEP_CONTEXT")
        self.assertFalse(result["sleep_context_known"])
        self.assertFalse(result["negative_nonresponse_eligible"])
        self.assertFalse(
            result["metadata"]["silence_alone_inferred_sleep"]
        )
        self.assertFalse(
            result["metadata"]["offline_status_alone_inferred_sleep"]
        )

    def test_sleep_window_awake_by_event_is_upper_bound_not_branch_resolution(self):
        pending = self._sleep_pending_event(
            "cross-window-pending",
            "2026-09-15T16:40:00-05:00",
            source_tier="tier1",
        )
        bedtime = self._availability_event(
            "bedtime-start-versioned",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
            source_tier="tier1",
        )
        boundary = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=bedtime["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_BEDTIME_AVAILABILITY_CLOSURE",
        )
        open_window = self.runtime.record_sleep_window(
            relation_id=self.relation_id,
            start_boundary_id=boundary["boundary_id"],
        )
        awake_by = self._availability_event(
            "awake-by-return",
            "2026-09-16T02:32:00-05:00",
            "2026-09-16T02:32:00-05:00",
            actor_person_id="person-b",
            source_tier="tier2",
            summary="subject-originated return confirms awake by this event",
        )
        closed_window = self.runtime.record_sleep_window(
            relation_id=self.relation_id,
            start_boundary_id=boundary["boundary_id"],
            end_event_id=awake_by["event_id"],
            sleep_end_kind="EXPLICIT_AWAKE_BY_EVENT",
        )
        closed_repeat = self.runtime.record_sleep_window(
            relation_id=self.relation_id,
            start_boundary_id=boundary["boundary_id"],
            end_event_id=awake_by["event_id"],
            sleep_end_kind="EXPLICIT_AWAKE_BY_EVENT",
        )
        result = self.runtime.assess_sleep_window_for_pending_branch(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            pending_event_id=pending["event_id"],
            observation_end="2026-09-16T03:00:00-05:00",
            knowledge_cutoff="2026-09-16T03:00:00-05:00",
        )

        self.assertEqual(open_window["status"], "OPEN")
        self.assertEqual(closed_window["status"], "CLOSED")
        self.assertTrue(
            closed_window["metadata"]["awake_by_event_is_upper_bound_only"]
        )
        self.assertFalse(
            closed_window["metadata"]["end_time_is_exact_wake_time"]
        )
        self.assertEqual(
            closed_window["derived_source_tier"],
            "tier2",
        )
        self.assertEqual(
            closed_repeat["sleep_window_id"],
            closed_window["sleep_window_id"],
        )
        self.assertTrue(closed_repeat["deduplicated"])
        self.assertEqual(
            result["status"],
            "CENSORED_BY_EXPLICIT_SLEEP_WINDOW",
        )
        self.assertIn(
            closed_window["sleep_window_id"],
            result["sleep_window_ids"],
        )
        self.assertNotIn(
            open_window["sleep_window_id"],
            result["sleep_window_ids"],
        )
        self.assertFalse(result["branch_resolution_performed"])
        self.assertFalse(
            result["metadata"]["branch_state_mutated"]
        )
        self.assertFalse(
            result["metadata"]["negative_nonresponse_inferred"]
        )


    def test_sleep_window_contradictory_end_evidence_stays_unknown(self):
        pending = self._sleep_pending_event(
            "contradictory-sleep-end-pending",
            "2026-09-15T16:40:00-05:00",
        )
        bedtime = self._availability_event(
            "contradictory-sleep-start",
            "2026-09-15T16:45:00-05:00",
            "2026-09-15T16:46:00-05:00",
        )
        boundary = self.runtime.record_availability_boundary(
            relation_id=self.relation_id,
            evidence_event_id=bedtime["event_id"],
            availability_state="CLOSED",
            subject_person_id="person-b",
            boundary_kind="EXPLICIT_SLEEP_START",
        )
        for tag, at in (
            ("awake-candidate-a", "2026-09-16T02:30:00-05:00"),
            ("awake-candidate-b", "2026-09-16T02:45:00-05:00"),
        ):
            awake = self._availability_event(
                tag,
                at,
                at,
                actor_person_id="person-b",
                summary="conflicting awake-by candidate",
            )
            self.runtime.record_sleep_window(
                relation_id=self.relation_id,
                start_boundary_id=boundary["boundary_id"],
                end_event_id=awake["event_id"],
                sleep_end_kind="EXPLICIT_AWAKE_BY_EVENT",
            )

        result = self.runtime.assess_sleep_window_for_pending_branch(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            pending_event_id=pending["event_id"],
            observation_end="2026-09-16T03:00:00-05:00",
            knowledge_cutoff="2026-09-16T03:00:00-05:00",
        )
        self.assertEqual(result["status"], "UNKNOWN_SLEEP_CONTEXT")
        self.assertFalse(result["sleep_context_known"])
        self.assertEqual(
            result["reason"],
            "contradictory_explicit_sleep_window_evidence",
        )
        self.assertEqual(len(result["sleep_window_ids"]), 2)
        self.assertFalse(result["negative_nonresponse_eligible"])
        self.assertFalse(result["branch_resolution_performed"])


    def _work_training_event(
        self,
        tag,
        event_time,
        available_to_engine_at=None,
        *,
        actor_person_id="person-a",
        source_tier="tier1",
        channel="The Squad",
        summary="explicit work/training schedule context",
    ):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref=f"work-training-{tag}",
            source_revision_id="regime-v1",
            evidence_unit_id=tag,
            event_time=event_time,
            available_to_engine_at=(
                available_to_engine_at or event_time
            ),
            source_tier=source_tier,
            modality="message",
            channel=channel,
            actor_person_id=actor_person_id,
            target_person_id="person-b",
            summary=summary,
        )

    def test_work_training_regime_matches_first_day_training_fixture(self):
        start = self._work_training_event(
            "sept14-training-start",
            "2026-09-14T07:04:00-05:00",
            summary="Welp, here goes my first day of training. Wish me luck",
        )
        end = self._work_training_event(
            "sept14-training-end",
            "2026-09-14T16:59:00-05:00",
            source_tier="tier2",
            summary="I just got home from my first day of training",
        )
        with self.store.connect() as con:
            start_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (start["event_id"],),
                ).fetchone()
            )
            end_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (end["event_id"],),
                ).fetchone()
            )
            availability_before = int(
                con.execute(
                    "SELECT COUNT(*) AS n FROM relational_availability_boundaries"
                ).fetchone()["n"]
            )

        regime = self.runtime.record_work_training_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            regime_kind="TRAINING",
            start_kind="EXPLICIT_TRAINING_START",
            end_event_id=end["event_id"],
            end_kind="EXPLICIT_TRAINING_END",
        )
        result = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-14T08:13:00-05:00",
            interval_end="2026-09-14T15:00:00-05:00",
            knowledge_cutoff="2026-09-14T17:00:00-05:00",
            channel="The Squad",
        )
        repeat = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-14T08:13:00-05:00",
            interval_end="2026-09-14T15:00:00-05:00",
            knowledge_cutoff="2026-09-14T17:00:00-05:00",
            channel="The Squad",
        )

        self.assertEqual(regime["status"], "CLOSED")
        self.assertEqual(regime["regime_kind"], "TRAINING")
        self.assertEqual(regime["derived_source_tier"], "tier2")
        self.assertEqual(
            result["status"],
            "WORK_TRAINING_REGIME_CONTEXT",
        )
        self.assertTrue(result["regime_context_known"])
        self.assertEqual(result["context_regime"], "training")
        self.assertFalse(
            result["cross_regime_latency_comparison_eligible"]
        )
        self.assertFalse(
            result["negative_nonresponse_from_timing_eligible"]
        )
        self.assertFalse(result["availability_censoring_performed"])
        self.assertTrue(
            result["metadata"]["raw_timing_observation_preserved"]
        )
        self.assertFalse(
            result["metadata"]["work_training_implies_unavailable"]
        )
        self.assertIn(regime["regime_id"], result["regime_ids"])
        self.assertEqual(
            repeat["assessment_id"],
            result["assessment_id"],
        )
        self.assertTrue(repeat["deduplicated"])

        with self.store.connect() as con:
            start_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (start["event_id"],),
                ).fetchone()
            )
            end_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (end["event_id"],),
                ).fetchone()
            )
            availability_after = int(
                con.execute(
                    "SELECT COUNT(*) AS n FROM relational_availability_boundaries"
                ).fetchone()["n"]
            )
        self.assertEqual(start_before, start_after)
        self.assertEqual(end_before, end_after)
        self.assertEqual(availability_before, availability_after)

    def test_work_training_regime_respects_knowledge_horizon(self):
        start = self._work_training_event(
            "late-known-training-start",
            "2026-09-15T11:57:00-05:00",
            "2026-09-15T12:05:00-05:00",
            summary="I gotta go to the classroom now",
        )
        self.runtime.record_work_training_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            regime_kind="TRAINING",
            start_kind="EXPLICIT_TRAINING_START",
        )
        before_known = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-15T12:00:00-05:00",
            interval_end="2026-09-15T12:30:00-05:00",
            knowledge_cutoff="2026-09-15T12:00:00-05:00",
            channel="DM",
        )
        after_known = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-15T12:00:00-05:00",
            interval_end="2026-09-15T12:30:00-05:00",
            knowledge_cutoff="2026-09-15T12:05:00-05:00",
            channel="DM",
        )

        self.assertEqual(before_known["status"], "UNKNOWN_REGIME_CONTEXT")
        self.assertFalse(before_known["regime_context_known"])
        self.assertEqual(before_known["regime_ids"], [])
        self.assertEqual(
            after_known["status"],
            "WORK_TRAINING_REGIME_CONTEXT",
        )
        self.assertTrue(after_known["regime_context_known"])

    def test_work_training_closed_reconstruction_does_not_leak_future_end(self):
        start = self._work_training_event(
            "reconstructed-training-start",
            "2026-09-14T07:04:00-05:00",
            "2026-09-14T07:04:00-05:00",
        )
        end = self._work_training_event(
            "reconstructed-training-end",
            "2026-09-14T16:59:00-05:00",
            "2026-09-14T16:59:00-05:00",
        )
        self.runtime.record_work_training_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            regime_kind="TRAINING",
            start_kind="EXPLICIT_TRAINING_START",
            end_event_id=end["event_id"],
            end_kind="EXPLICIT_TRAINING_END",
        )
        during_training = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-14T12:00:00-05:00",
            interval_end="2026-09-14T12:30:00-05:00",
            knowledge_cutoff="2026-09-14T12:30:00-05:00",
        )
        after_end_known = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-14T17:05:00-05:00",
            interval_end="2026-09-14T17:15:00-05:00",
            knowledge_cutoff="2026-09-14T17:15:00-05:00",
        )

        self.assertEqual(
            during_training["status"],
            "WORK_TRAINING_REGIME_CONTEXT",
        )
        self.assertTrue(during_training["regime_context_known"])
        self.assertTrue(
            during_training["metadata"][
                "start_and_end_knowledge_gated_independently"
            ]
        )
        self.assertTrue(
            during_training["metadata"][
                "future_end_does_not_leak_into_earlier_view"
            ]
        )
        self.assertEqual(
            after_end_known["status"],
            "UNKNOWN_REGIME_CONTEXT",
        )
        self.assertFalse(after_end_known["regime_context_known"])

    def test_work_training_regime_requires_explicit_matching_classification(self):
        start = self._work_training_event(
            "uncategorized-work-text",
            "2026-09-15T08:00:00-05:00",
            summary="ordinary status text that mentions work",
        )
        with self.assertRaisesRegex(
            ValueError,
            "explicit start_kind does not match regime_kind",
        ):
            self.runtime.record_work_training_regime(
                relation_id=self.relation_id,
                start_event_id=start["event_id"],
                regime_kind="TRAINING",
                start_kind="EXPLICIT_WORK_START",
            )
        result = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-15T08:00:00-05:00",
            interval_end="2026-09-15T09:00:00-05:00",
            knowledge_cutoff="2026-09-15T09:00:00-05:00",
            channel="DM",
        )
        self.assertEqual(result["status"], "UNKNOWN_REGIME_CONTEXT")
        self.assertFalse(result["regime_context_known"])
        self.assertFalse(
            result["metadata"]["message_text_auto_classified"]
        )
        self.assertFalse(
            result["metadata"]["silence_inferred_work_training"]
        )
        self.assertFalse(
            result["metadata"]["availability_state_inferred"]
        )

    def test_work_training_open_to_closed_version_is_idempotent(self):
        start = self._work_training_event(
            "versioned-training-start",
            "2026-09-14T07:04:00-05:00",
            source_tier="tier1",
        )
        end = self._work_training_event(
            "versioned-training-end",
            "2026-09-14T16:59:00-05:00",
            source_tier="tier2",
        )
        opened = self.runtime.record_work_training_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            regime_kind="TRAINING",
            start_kind="EXPLICIT_TRAINING_START",
        )
        closed = self.runtime.record_work_training_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            regime_kind="TRAINING",
            start_kind="EXPLICIT_TRAINING_START",
            end_event_id=end["event_id"],
            end_kind="EXPLICIT_TRAINING_END",
        )
        closed_repeat = self.runtime.record_work_training_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            regime_kind="TRAINING",
            start_kind="EXPLICIT_TRAINING_START",
            end_event_id=end["event_id"],
            end_kind="EXPLICIT_TRAINING_END",
        )
        result = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-14T12:00:00-05:00",
            interval_end="2026-09-14T12:30:00-05:00",
            knowledge_cutoff="2026-09-14T17:00:00-05:00",
        )

        self.assertEqual(opened["status"], "OPEN")
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["derived_source_tier"], "tier2")
        self.assertEqual(
            closed_repeat["regime_id"],
            closed["regime_id"],
        )
        self.assertTrue(closed_repeat["deduplicated"])
        self.assertIn(closed["regime_id"], result["regime_ids"])
        self.assertNotIn(opened["regime_id"], result["regime_ids"])

    def test_work_training_contradictory_end_evidence_stays_unknown(self):
        start = self._work_training_event(
            "contradictory-training-start",
            "2026-09-14T07:04:00-05:00",
        )
        for tag, at in (
            ("training-end-a", "2026-09-14T16:45:00-05:00"),
            ("training-end-b", "2026-09-14T16:59:00-05:00"),
        ):
            end = self._work_training_event(tag, at)
            self.runtime.record_work_training_regime(
                relation_id=self.relation_id,
                start_event_id=start["event_id"],
                regime_kind="TRAINING",
                start_kind="EXPLICIT_TRAINING_START",
                end_event_id=end["event_id"],
                end_kind="EXPLICIT_TRAINING_END",
            )

        result = self.runtime.assess_work_training_regime(
            relation_id=self.relation_id,
            subject_person_id="person-a",
            interval_start="2026-09-14T12:00:00-05:00",
            interval_end="2026-09-14T12:30:00-05:00",
            knowledge_cutoff="2026-09-14T17:30:00-05:00",
        )
        self.assertEqual(result["status"], "UNKNOWN_REGIME_CONTEXT")
        self.assertFalse(result["regime_context_known"])
        self.assertEqual(
            result["reason"],
            "contradictory_explicit_work_training_regime_evidence",
        )
        self.assertEqual(len(result["regime_ids"]), 2)
        self.assertFalse(
            result["negative_nonresponse_from_timing_eligible"]
        )
        self.assertFalse(result["availability_censoring_performed"])


    def _travel_event(
        self,
        tag,
        event_time,
        available_to_engine_at=None,
        *,
        actor_person_id="person-b",
        source_tier="tier1",
        channel="DM",
        summary="explicit travel context",
    ):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref=f"travel-{tag}",
            source_revision_id="travel-regime-v1",
            evidence_unit_id=tag,
            event_time=event_time,
            available_to_engine_at=(
                available_to_engine_at or event_time
            ),
            source_tier=source_tier,
            modality="message",
            channel=channel,
            actor_person_id=actor_person_id,
            target_person_id="person-a",
            summary=summary,
        )

    def test_travel_regime_matches_sept13_ferry_fixture(self):
        start = self._travel_event(
            "sept13-ferry-start",
            "2026-09-13T03:25:00-05:00",
            summary=(
                "Agh, finally on the ferry, just about 12 hours "
                "and i will get my hesburger finally!!!!!"
            ),
        )
        with self.store.connect() as con:
            source_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (start["event_id"],),
                ).fetchone()
            )
            availability_before = int(
                con.execute(
                    "SELECT COUNT(*) AS n FROM relational_availability_boundaries"
                ).fetchone()["n"]
            )

        regime = self.runtime.record_travel_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            travel_kind="FERRY",
            start_kind="EXPLICIT_FERRY_START",
            subject_person_id="person-b",
        )
        result = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-13T10:32:00-05:00",
            interval_end="2026-09-13T10:47:00-05:00",
            knowledge_cutoff="2026-09-13T10:51:00-05:00",
            channel="DM",
        )
        repeat = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-13T10:32:00-05:00",
            interval_end="2026-09-13T10:47:00-05:00",
            knowledge_cutoff="2026-09-13T10:51:00-05:00",
            channel="DM",
        )

        self.assertEqual(regime["status"], "OPEN")
        self.assertEqual(regime["travel_kind"], "FERRY")
        self.assertEqual(result["status"], "TRAVEL_REGIME_CONTEXT")
        self.assertTrue(result["regime_context_known"])
        self.assertEqual(result["context_regime"], "travel_ferry")
        self.assertFalse(
            result["cross_regime_latency_comparison_eligible"]
        )
        self.assertFalse(
            result["negative_nonresponse_from_timing_eligible"]
        )
        self.assertFalse(result["availability_censoring_performed"])
        self.assertTrue(
            result["metadata"]["messaging_during_travel_allowed"]
        )
        self.assertFalse(
            result["metadata"]["travel_implies_unavailable"]
        )
        self.assertFalse(
            result["metadata"]["timezone_shift_inferred"]
        )
        self.assertFalse(
            result["metadata"]["destination_timezone_inferred"]
        )
        self.assertIn(regime["regime_id"], result["regime_ids"])
        self.assertEqual(
            repeat["assessment_id"],
            result["assessment_id"],
        )
        self.assertTrue(repeat["deduplicated"])

        with self.store.connect() as con:
            source_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (start["event_id"],),
                ).fetchone()
            )
            availability_after = int(
                con.execute(
                    "SELECT COUNT(*) AS n FROM relational_availability_boundaries"
                ).fetchone()["n"]
            )
        self.assertEqual(source_before, source_after)
        self.assertEqual(availability_before, availability_after)

    def test_travel_regime_respects_start_knowledge_horizon(self):
        start = self._travel_event(
            "late-known-ferry-start",
            "2026-09-19T13:14:00-05:00",
            "2026-09-19T13:20:00-05:00",
            summary="Big boat :D uhh stena baltica",
        )
        self.runtime.record_travel_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            travel_kind="FERRY",
            start_kind="EXPLICIT_FERRY_START",
        )
        before_known = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-19T13:15:00-05:00",
            interval_end="2026-09-19T13:30:00-05:00",
            knowledge_cutoff="2026-09-19T13:19:00-05:00",
            channel="The Squad",
        )
        after_known = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-19T13:15:00-05:00",
            interval_end="2026-09-19T13:30:00-05:00",
            knowledge_cutoff="2026-09-19T13:20:00-05:00",
            channel="The Squad",
        )

        self.assertEqual(before_known["status"], "UNKNOWN_TRAVEL_CONTEXT")
        self.assertFalse(before_known["regime_context_known"])
        self.assertEqual(before_known["regime_ids"], [])
        self.assertEqual(after_known["status"], "TRAVEL_REGIME_CONTEXT")
        self.assertTrue(after_known["regime_context_known"])

    def test_travel_regime_requires_explicit_matching_classification(self):
        start = self._travel_event(
            "generic-travel-text",
            "2026-09-12T11:05:00-05:00",
            summary="Andd yettt i have to drive today 7,5h",
        )
        with self.assertRaisesRegex(
            ValueError,
            "explicit start_kind does not match travel_kind",
        ):
            self.runtime.record_travel_regime(
                relation_id=self.relation_id,
                start_event_id=start["event_id"],
                travel_kind="DRIVE",
                start_kind="EXPLICIT_FERRY_START",
            )
        result = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-12T11:05:00-05:00",
            interval_end="2026-09-12T12:00:00-05:00",
            knowledge_cutoff="2026-09-12T12:00:00-05:00",
            channel="DM",
        )
        self.assertEqual(result["status"], "UNKNOWN_TRAVEL_CONTEXT")
        self.assertFalse(result["regime_context_known"])
        self.assertFalse(
            result["metadata"]["message_text_auto_classified"]
        )
        self.assertFalse(result["metadata"]["silence_inferred_travel"])
        self.assertFalse(
            result["metadata"]["availability_state_inferred"]
        )

    def test_travel_closed_reconstruction_does_not_leak_future_end(self):
        start = self._travel_event(
            "reconstructed-ferry-start",
            "2026-09-13T03:25:00-05:00",
            "2026-09-13T03:25:00-05:00",
        )
        end = self._travel_event(
            "reconstructed-ferry-end",
            "2026-09-13T14:40:00-05:00",
            "2026-09-13T14:40:00-05:00",
            source_tier="tier2",
            summary="explicit source-backed ferry exit",
        )
        regime = self.runtime.record_travel_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            travel_kind="FERRY",
            start_kind="EXPLICIT_FERRY_START",
            end_event_id=end["event_id"],
            end_kind="EXPLICIT_FERRY_END",
        )
        during_travel = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-13T10:00:00-05:00",
            interval_end="2026-09-13T10:30:00-05:00",
            knowledge_cutoff="2026-09-13T10:30:00-05:00",
        )
        after_end_known = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-13T15:00:00-05:00",
            interval_end="2026-09-13T15:30:00-05:00",
            knowledge_cutoff="2026-09-13T15:30:00-05:00",
        )

        self.assertEqual(regime["derived_source_tier"], "tier2")
        self.assertEqual(
            during_travel["status"],
            "TRAVEL_REGIME_CONTEXT",
        )
        self.assertTrue(during_travel["regime_context_known"])
        self.assertTrue(
            during_travel["metadata"][
                "start_and_end_knowledge_gated_independently"
            ]
        )
        self.assertTrue(
            during_travel["metadata"][
                "future_end_does_not_leak_into_earlier_view"
            ]
        )
        self.assertEqual(
            after_end_known["status"],
            "UNKNOWN_TRAVEL_CONTEXT",
        )
        self.assertFalse(after_end_known["regime_context_known"])

    def test_travel_open_to_closed_version_is_idempotent(self):
        start = self._travel_event(
            "versioned-drive-start",
            "2026-09-12T11:05:00-05:00",
            source_tier="tier1",
        )
        end = self._travel_event(
            "versioned-drive-end",
            "2026-09-12T18:35:00-05:00",
            source_tier="tier2",
        )
        opened = self.runtime.record_travel_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            travel_kind="DRIVE",
            start_kind="EXPLICIT_DRIVE_START",
        )
        closed = self.runtime.record_travel_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            travel_kind="DRIVE",
            start_kind="EXPLICIT_DRIVE_START",
            end_event_id=end["event_id"],
            end_kind="EXPLICIT_DRIVE_END",
        )
        repeat = self.runtime.record_travel_regime(
            relation_id=self.relation_id,
            start_event_id=start["event_id"],
            travel_kind="DRIVE",
            start_kind="EXPLICIT_DRIVE_START",
            end_event_id=end["event_id"],
            end_kind="EXPLICIT_DRIVE_END",
        )
        before_end_known = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-12T12:00:00-05:00",
            interval_end="2026-09-12T12:30:00-05:00",
            knowledge_cutoff="2026-09-12T12:30:00-05:00",
        )
        after_end_known = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-12T12:00:00-05:00",
            interval_end="2026-09-12T12:30:00-05:00",
            knowledge_cutoff="2026-09-12T19:00:00-05:00",
        )

        self.assertEqual(opened["status"], "OPEN")
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["derived_source_tier"], "tier2")
        self.assertEqual(repeat["regime_id"], closed["regime_id"])
        self.assertTrue(repeat["deduplicated"])
        self.assertIn(
            opened["regime_id"],
            before_end_known["regime_ids"],
        )
        self.assertNotIn(
            closed["regime_id"],
            before_end_known["regime_ids"],
        )
        self.assertTrue(
            before_end_known["metadata"][
                "open_version_preferred_before_end_known"
            ]
        )
        self.assertIn(
            closed["regime_id"],
            after_end_known["regime_ids"],
        )
        self.assertNotIn(
            opened["regime_id"],
            after_end_known["regime_ids"],
        )

    def test_travel_contradictory_end_evidence_stays_unknown(self):
        start = self._travel_event(
            "contradictory-ferry-start",
            "2026-09-13T03:25:00-05:00",
        )
        for tag, at in (
            ("ferry-end-a", "2026-09-13T14:30:00-05:00"),
            ("ferry-end-b", "2026-09-13T14:45:00-05:00"),
        ):
            end = self._travel_event(tag, at)
            self.runtime.record_travel_regime(
                relation_id=self.relation_id,
                start_event_id=start["event_id"],
                travel_kind="FERRY",
                start_kind="EXPLICIT_FERRY_START",
                end_event_id=end["event_id"],
                end_kind="EXPLICIT_FERRY_END",
            )

        result = self.runtime.assess_travel_regime(
            relation_id=self.relation_id,
            subject_person_id="person-b",
            interval_start="2026-09-13T10:00:00-05:00",
            interval_end="2026-09-13T10:30:00-05:00",
            knowledge_cutoff="2026-09-13T15:00:00-05:00",
        )
        self.assertEqual(result["status"], "UNKNOWN_TRAVEL_CONTEXT")
        self.assertFalse(result["regime_context_known"])
        self.assertEqual(
            result["reason"],
            "contradictory_explicit_travel_regime_evidence",
        )
        self.assertEqual(len(result["regime_ids"]), 2)
        self.assertFalse(
            result["negative_nonresponse_from_timing_eligible"]
        )
        self.assertFalse(result["availability_censoring_performed"])


    def _pending_branch_source_event(
        self,
        tag,
        event_time,
        available_to_engine_at=None,
        *,
        actor_person_id="person-a",
        target_person_id="person-b",
        source_tier="tier1",
        channel="DM",
        runtime_eligible=True,
        summary="pending branch source event",
    ):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref=f"pending-branch-{tag}",
            source_revision_id="pending-branch-v1",
            evidence_unit_id=tag,
            event_time=event_time,
            available_to_engine_at=(
                available_to_engine_at or event_time
            ),
            source_tier=source_tier,
            modality="message",
            channel=channel,
            actor_person_id=actor_person_id,
            target_person_id=target_person_id,
            summary=summary,
            runtime_eligible=runtime_eligible,
        )

    def test_pending_branch_matches_sept14_unseen_dm_fixture(self):
        source = self._pending_branch_source_event(
            "sept14-1907-aff-checkin",
            "2026-09-14T19:07:00-05:00",
            "2026-09-14T19:07:00-05:00",
            summary=(
                "Hey, I was thinking about you today and wanted "
                "to check on ya. How's latvia treating you?"
            ),
        )
        with self.store.connect() as con:
            source_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (source["event_id"],),
                ).fetchone()
            )

        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={
                "any_of": [
                    "verified_seen_event",
                    "direct_reply_event",
                ],
                "preserve_original_sent_at": True,
            },
        )
        repeat = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={
                "any_of": [
                    "verified_seen_event",
                    "direct_reply_event",
                ],
                "preserve_original_sent_at": True,
            },
        )
        snapshot = self.runtime.cross_day_branch_snapshot_for_close(
            relation_id=self.relation_id,
            close_date="2026-09-14",
            knowledge_cutoff="2026-09-14T20:10:00-05:00",
            source_horizon_sequence=source["ingest_sequence"],
        )

        self.assertEqual(branch["status"], "OPEN")
        self.assertEqual(branch["opened_at"], "2026-09-14T19:07:00-05:00")
        self.assertEqual(branch["pending_basis"], "UNSEEN_PENDING")
        self.assertFalse(
            branch["metadata"]["unread_is_rejection"]
        )
        self.assertFalse(
            branch["metadata"]["pending_is_negative_evidence"]
        )
        self.assertFalse(
            branch["metadata"]["branch_resolution_performed"]
        )
        self.assertEqual(
            branch["metadata"]["resolution_owner"],
            "transaction 76",
        )
        self.assertEqual(repeat["branch_id"], branch["branch_id"])
        self.assertTrue(repeat["deduplicated"])
        self.assertEqual(snapshot["branch_count"], 1)
        self.assertEqual(
            snapshot["branches"][0]["branch_id"],
            branch["branch_id"],
        )
        self.assertEqual(
            snapshot["branches"][0]["opened_at"],
            "2026-09-14T19:07:00-05:00",
        )
        self.assertTrue(
            snapshot["branches"][0]["governed_branch_store"]
        )
        self.assertFalse(snapshot["negative_nonresponse_inferred"])
        self.assertFalse(snapshot["branch_resolution_performed"])

        with self.store.connect() as con:
            source_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (source["event_id"],),
                ).fetchone()
            )
        self.assertEqual(source_before, source_after)

    def test_pending_branch_snapshot_respects_knowledge_horizon(self):
        source = self._pending_branch_source_event(
            "late-known-pending",
            "2026-09-14T19:07:00-05:00",
            "2026-09-15T02:00:00-05:00",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={"direct_reply_event": True},
        )
        close_snapshot = self.runtime.cross_day_branch_snapshot_for_close(
            relation_id=self.relation_id,
            close_date="2026-09-14",
            knowledge_cutoff="2026-09-14T20:10:00-05:00",
            source_horizon_sequence=source["ingest_sequence"],
        )
        later_snapshot = self.runtime.cross_day_branch_snapshot_for_close(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            knowledge_cutoff="2026-09-15T02:01:00-05:00",
            source_horizon_sequence=source["ingest_sequence"],
        )

        self.assertEqual(close_snapshot["branches"], [])
        self.assertEqual(close_snapshot["branch_count"], 0)
        self.assertEqual(
            close_snapshot["excluded"][0]["branch_id"],
            branch["branch_id"],
        )
        self.assertIn(
            "branch_not_known_at_close",
            close_snapshot["excluded"][0]["reasons"],
        )
        self.assertEqual(later_snapshot["branch_count"], 1)
        self.assertEqual(
            later_snapshot["branches"][0]["branch_id"],
            branch["branch_id"],
        )

    def test_pending_branch_requires_explicit_resolution_condition(self):
        source = self._pending_branch_source_event(
            "missing-resolution-condition",
            "2026-09-14T19:07:00-05:00",
        )
        with self.assertRaisesRegex(
            ValueError,
            "explicit resolution_condition is required",
        ):
            self.runtime.register_pending_branch(
                relation_id=self.relation_id,
                source_event_id=source["event_id"],
                branch_kind="MESSAGE_RETURN",
                pending_basis="UNSEEN_PENDING",
                resolution_condition={},
            )
        self.assertEqual(
            self.runtime.list_pending_branches(
                self.relation_id,
                status="OPEN",
            ),
            [],
        )

    def test_cross_day_branch_carry_is_idempotent_and_can_repeat_next_close(self):
        source = self._pending_branch_source_event(
            "multi-day-open-branch",
            "2026-09-14T19:07:00-05:00",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={"direct_reply_event": True},
        )
        first_snapshot = self.runtime.cross_day_branch_snapshot_for_close(
            relation_id=self.relation_id,
            close_date="2026-09-14",
            knowledge_cutoff="2026-09-14T20:10:00-05:00",
            source_horizon_sequence=source["ingest_sequence"],
        )
        first = self.runtime.persist_cross_day_branch_carries(
            relation_id=self.relation_id,
            branch_snapshot=first_snapshot,
            close_date="2026-09-14",
            close_id="close-sept14",
            carried_to_date="2026-09-15",
            checkpoint_id="checkpoint-sept15",
        )
        first_repeat = self.runtime.persist_cross_day_branch_carries(
            relation_id=self.relation_id,
            branch_snapshot=first_snapshot,
            close_date="2026-09-14",
            close_id="close-sept14",
            carried_to_date="2026-09-15",
            checkpoint_id="checkpoint-sept15",
        )
        second_snapshot = self.runtime.cross_day_branch_snapshot_for_close(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            knowledge_cutoff="2026-09-15T20:00:00-05:00",
            source_horizon_sequence=source["ingest_sequence"],
        )
        second = self.runtime.persist_cross_day_branch_carries(
            relation_id=self.relation_id,
            branch_snapshot=second_snapshot,
            close_date="2026-09-15",
            close_id="close-sept15",
            carried_to_date="2026-09-16",
            checkpoint_id="checkpoint-sept16",
        )

        self.assertTrue(first["verified"])
        self.assertTrue(first_repeat["verified"])
        self.assertTrue(second["verified"])
        self.assertEqual(first["branch_ids"], [branch["branch_id"]])
        self.assertEqual(second["branch_ids"], [branch["branch_id"]])
        carries = self.runtime.list_cross_day_branch_carries(
            self.relation_id,
            branch_id=branch["branch_id"],
        )
        self.assertEqual(len(carries), 2)
        self.assertEqual(
            [item["close_date"] for item in carries],
            ["2026-09-14", "2026-09-15"],
        )
        open_branches = self.runtime.list_pending_branches(
            self.relation_id,
            status="OPEN",
        )
        self.assertEqual(
            [item["branch_id"] for item in open_branches],
            [branch["branch_id"]],
        )
        self.assertTrue(
            all(
                not item["metadata"]["branch_resolution_performed"]
                for item in carries
            )
        )

    def test_pending_branch_runtime_feature_reads_governed_store(self):
        source = self._pending_branch_source_event(
            "feature-open-branch",
            "2026-09-15T09:00:00-05:00",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="READ_STATE",
            pending_basis="EXPOSURE_PENDING",
            resolution_condition={"verified_seen_event": True},
        )
        state = {
            "relations": [{"relation_id": self.relation_id}],
            "events": [],
            "summary": {},
        }
        status, detail = self.runtime._feature_status(
            "CROSS_DAY_PENDING_BRANCH",
            state,
            {},
        )
        self.assertEqual(status, "PASS")
        self.assertEqual(detail["open_branch_count"], 1)
        self.assertEqual(
            detail["open_branches"][0]["branch_id"],
            branch["branch_id"],
        )
        self.assertFalse(detail["pending_is_negative_evidence"])
        self.assertFalse(detail["branch_resolution_performed"])


    def _branch_resolution_event(
        self,
        tag,
        event_time,
        *,
        source_event_id=None,
        branch_id=None,
        actor_person_id="person-b",
        target_person_id="person-a",
        source_tier="tier1",
        channel="DM",
        runtime_eligible=True,
        summary="later matching branch evidence",
        metadata=None,
    ):
        event_metadata = dict(metadata or {})
        if branch_id:
            event_metadata["branch_id"] = branch_id
        causal = [source_event_id] if source_event_id else []
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref=f"branch-resolution-{tag}",
            source_revision_id="branch-resolution-v1",
            evidence_unit_id=tag,
            event_time=event_time,
            available_to_engine_at=event_time,
            source_tier=source_tier,
            modality="message",
            channel=channel,
            actor_person_id=actor_person_id,
            target_person_id=target_person_id,
            causal_parent_ids=causal,
            metadata=event_metadata,
            summary=summary,
            runtime_eligible=runtime_eligible,
        )

    def test_branch_resolution_matches_sept15_cross_day_reply(self):
        source = self._pending_branch_source_event(
            "sept14-resolution-source",
            "2026-09-14T19:07:00-05:00",
            summary=(
                "Hey, I was thinking about you today and wanted "
                "to check on ya. How's latvia treating you?"
            ),
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={
                "any_of": [
                    "verified_seen_event",
                    "direct_reply_event",
                ],
                "preserve_original_sent_at": True,
            },
        )
        snapshot = self.runtime.cross_day_branch_snapshot_for_close(
            relation_id=self.relation_id,
            close_date="2026-09-14",
            knowledge_cutoff="2026-09-14T20:10:00-05:00",
            source_horizon_sequence=source["ingest_sequence"],
        )
        carry = self.runtime.persist_cross_day_branch_carries(
            relation_id=self.relation_id,
            branch_snapshot=snapshot,
            close_date="2026-09-14",
            close_id="close-sept14-resolution",
            carried_to_date="2026-09-15",
            checkpoint_id="checkpoint-sept15-resolution",
        )
        reply = self._branch_resolution_event(
            "sept15-0232-reply",
            "2026-09-15T02:32:00-05:00",
            source_event_id=source["event_id"],
            source_tier="tier2",
            summary=(
                "Hey hey! Uhh, i'm feeling better for sure :) "
                "latvia is treating me pretty well, its been busy"
            ),
        )
        with self.store.connect() as con:
            source_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (source["event_id"],),
                ).fetchone()
            )
            reply_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (reply["event_id"],),
                ).fetchone()
            )
            carry_before = dict(
                con.execute(
                    """
                    SELECT * FROM relational_cross_day_branch_carries
                    WHERE branch_id=?
                    """,
                    (branch["branch_id"],),
                ).fetchone()
            )

        resolution = self.runtime.resolve_pending_branch(
            relation_id=self.relation_id,
            branch_id=branch["branch_id"],
            resolution_event_id=reply["event_id"],
            resolution_kind="DIRECT_REPLY",
        )
        repeat = self.runtime.resolve_pending_branch(
            relation_id=self.relation_id,
            branch_id=branch["branch_id"],
            resolution_event_id=reply["event_id"],
            resolution_kind="DIRECT_REPLY",
        )

        self.assertEqual(resolution["prior_status"], "OPEN")
        self.assertEqual(resolution["final_status"], "RESOLVED")
        self.assertEqual(
            resolution["resolved_at"],
            "2026-09-15T02:32:00-05:00",
        )
        self.assertEqual(resolution["derived_source_tier"], "tier2")
        self.assertTrue(
            resolution["metadata"]["exposure_confirmed"]
        )
        self.assertEqual(
            resolution["metadata"]["seen_by"],
            "2026-09-15T02:32:00-05:00",
        )
        self.assertIsNone(
            resolution["metadata"]["exact_seen_at"]
        )
        self.assertFalse(
            resolution["metadata"]["exact_seen_at_inferred"]
        )
        self.assertFalse(
            resolution["metadata"]["reply_implies_exact_prior_seen_at"]
        )
        self.assertFalse(
            resolution["metadata"]["prior_formal_eod_rewritten"]
        )
        self.assertTrue(
            resolution["metadata"]["prior_carry_history_preserved"]
        )
        self.assertEqual(
            repeat["resolution_id"],
            resolution["resolution_id"],
        )
        self.assertTrue(repeat["deduplicated"])

        self.assertEqual(
            self.runtime.list_pending_branches(
                self.relation_id,
                status="OPEN",
            ),
            [],
        )
        resolved = self.runtime.list_pending_branches(
            self.relation_id,
            status="RESOLVED",
        )
        self.assertEqual(
            [item["branch_id"] for item in resolved],
            [branch["branch_id"]],
        )
        self.assertTrue(
            resolved[0]["metadata"]["branch_resolution_performed"]
        )
        self.assertEqual(
            resolved[0]["metadata"]["resolution_event_id"],
            reply["event_id"],
        )

        with self.store.connect() as con:
            source_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (source["event_id"],),
                ).fetchone()
            )
            reply_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (reply["event_id"],),
                ).fetchone()
            )
            carry_after = dict(
                con.execute(
                    """
                    SELECT * FROM relational_cross_day_branch_carries
                    WHERE branch_id=?
                    """,
                    (branch["branch_id"],),
                ).fetchone()
            )
        self.assertEqual(source_before, source_after)
        self.assertEqual(reply_before, reply_after)
        self.assertEqual(carry_before, carry_after)
        self.assertEqual(carry["carry_count"], 1)

    def test_branch_resolution_rejects_unlinked_later_message(self):
        source = self._pending_branch_source_event(
            "unlinked-resolution-source",
            "2026-09-14T19:07:00-05:00",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="REPLY_PENDING",
            resolution_condition={"direct_reply_event": True},
        )
        unrelated = self._branch_resolution_event(
            "unrelated-later-message",
            "2026-09-15T02:32:00-05:00",
            summary="ordinary later message with no branch linkage",
        )
        result = self.runtime.resolve_pending_branch(
            relation_id=self.relation_id,
            branch_id=branch["branch_id"],
            resolution_event_id=unrelated["event_id"],
            resolution_kind="DIRECT_REPLY",
        )

        self.assertEqual(result["status"], "NO_MATCH")
        self.assertEqual(
            result["reason"],
            "resolution_event_not_explicitly_linked_to_branch",
        )
        self.assertFalse(result["branch_mutated"])
        open_branches = self.runtime.list_pending_branches(
            self.relation_id,
            status="OPEN",
        )
        self.assertEqual(
            [item["branch_id"] for item in open_branches],
            [branch["branch_id"]],
        )
        self.assertEqual(
            self.runtime.list_branch_resolutions(
                self.relation_id,
                branch_id=branch["branch_id"],
            ),
            [],
        )

    def test_branch_resolution_condition_blocks_wrong_event_kind(self):
        source = self._pending_branch_source_event(
            "seen-only-source",
            "2026-09-14T19:07:00-05:00",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="READ_STATE",
            pending_basis="EXPOSURE_PENDING",
            resolution_condition={"verified_seen_event": True},
        )
        reply = self._branch_resolution_event(
            "reply-not-allowed",
            "2026-09-15T02:32:00-05:00",
            source_event_id=source["event_id"],
        )
        result = self.runtime.resolve_pending_branch(
            relation_id=self.relation_id,
            branch_id=branch["branch_id"],
            resolution_event_id=reply["event_id"],
            resolution_kind="DIRECT_REPLY",
        )
        self.assertEqual(result["status"], "NO_MATCH")
        self.assertEqual(
            result["reason"],
            "resolution_kind_not_allowed_by_branch_condition",
        )
        self.assertFalse(result["branch_mutated"])
        self.assertEqual(
            self.runtime.list_pending_branches(
                self.relation_id,
                status="OPEN",
            )[0]["branch_id"],
            branch["branch_id"],
        )

    def test_branch_resolution_verified_seen_can_be_exact(self):
        source = self._pending_branch_source_event(
            "exact-seen-source",
            "2026-09-14T19:07:00-05:00",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="READ_STATE",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={"verified_seen_event": True},
        )
        seen = self._branch_resolution_event(
            "exact-seen-event",
            "2026-09-15T02:20:00-05:00",
            source_event_id=source["event_id"],
            summary="explicit exact seen telemetry",
        )
        resolution = self.runtime.resolve_pending_branch(
            relation_id=self.relation_id,
            branch_id=branch["branch_id"],
            resolution_event_id=seen["event_id"],
            resolution_kind="VERIFIED_SEEN",
        )
        self.assertEqual(resolution["final_status"], "RESOLVED")
        self.assertEqual(
            resolution["metadata"]["exact_seen_at"],
            "2026-09-15T02:20:00-05:00",
        )
        self.assertEqual(
            resolution["metadata"]["seen_by"],
            "2026-09-15T02:20:00-05:00",
        )
        self.assertFalse(
            resolution["metadata"]["exact_seen_at_inferred"]
        )

    def test_branch_resolution_different_later_evidence_cannot_rewrite_resolution(self):
        source = self._pending_branch_source_event(
            "single-authority-source",
            "2026-09-14T19:07:00-05:00",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="REPLY_PENDING",
            resolution_condition={"direct_reply_event": True},
        )
        first = self._branch_resolution_event(
            "first-authoritative-reply",
            "2026-09-15T02:32:00-05:00",
            source_event_id=source["event_id"],
        )
        second = self._branch_resolution_event(
            "second-later-reply",
            "2026-09-15T02:36:00-05:00",
            source_event_id=source["event_id"],
        )
        resolution = self.runtime.resolve_pending_branch(
            relation_id=self.relation_id,
            branch_id=branch["branch_id"],
            resolution_event_id=first["event_id"],
            resolution_kind="DIRECT_REPLY",
        )
        with self.assertRaisesRegex(
            ValueError,
            "already resolved by different evidence",
        ):
            self.runtime.resolve_pending_branch(
                relation_id=self.relation_id,
                branch_id=branch["branch_id"],
                resolution_event_id=second["event_id"],
                resolution_kind="DIRECT_REPLY",
            )
        durable = self.runtime.list_branch_resolutions(
            self.relation_id,
            branch_id=branch["branch_id"],
        )
        self.assertEqual(len(durable), 1)
        self.assertEqual(
            durable[0]["resolution_id"],
            resolution["resolution_id"],
        )
        self.assertEqual(
            durable[0]["resolution_event_id"],
            first["event_id"],
        )



if __name__ == "__main__":
    unittest.main()
