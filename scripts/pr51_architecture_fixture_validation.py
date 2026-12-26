#!/usr/bin/env python3
"""Run the fixed PR51 architecture/evidence fixture subset, not a runtime or CI run.

The selected tests operate on synthetic records, disposable stores and source text.
Other methods in their modules are not selected. This is not an OS sandbox.
"""
from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run():
    with tempfile.TemporaryDirectory(prefix="pr51-fixtures-") as workspace:
        previous_temp = tempfile.tempdir
        tempfile.tempdir = workspace
        denied = []
        workspace = Path(workspace).resolve()

        def guard(event, args):
            if event in {"socket.connect", "socket.bind", "socket.getaddrinfo", "subprocess.Popen", "os.system"}:
                denied.append(event)
                raise RuntimeError("external operation not part of isolated fixtures")
            if event == "import" and args and args[0] in {
                "server", "server_integrated", "server_attention_integrated", "server_runtime",
                "services.fabric.msc_cognitive_cycle", "services.fabric.msc_cognitive_runtime",
            }:
                denied.append(event)
                raise RuntimeError("application bootstrap not part of isolated fixtures")
            if event == "sqlite3.connect":
                target = str(args[0])
                if target == ":memory:":
                    return
                parsed = urlsplit(target) if target.startswith("file:") else None
                location = Path(unquote(parsed.path) if parsed else target).resolve()
                if workspace not in location.parents:
                    denied.append(event)
                    raise RuntimeError("database outside disposable fixture directory")

        sys.addaudithook(guard)
        try:
            from services.fabric.msc_observation_freshness import ObservationFreshness
            from services.system.msc_clock_integrity import utc_timestamp, peer_clock_report
            from services.system.msc_master_runtime_context import (
                RuntimeContext, contextual, current_context, reject_body_context,
            )

            def isolated_methods(name, methods):
                # These three source test modules also import full runtime classes.
                # Execute only the exact independently reviewable method bodies.
                source = ROOT / "tests" / (name + ".py")
                functions = [n for n in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
                             if isinstance(n, ast.FunctionDef) and n.name in methods]
                if {n.name for n in functions} != set(methods):
                    raise RuntimeError("selected method missing")
                suite = unittest.TestSuite()
                for fn in functions:
                    ns = {
                        "datetime": datetime, "timedelta": timedelta, "timezone": timezone,
                        "ObservationFreshness": ObservationFreshness, "utc_timestamp": utc_timestamp,
                        "peer_clock_report": peer_clock_report, "RuntimeContext": RuntimeContext,
                        "contextual": contextual, "current_context": current_context,
                        "reject_body_context": reject_body_context, "replace": replace,
                        "FrozenInstanceError": FrozenInstanceError, "ThreadPoolExecutor": ThreadPoolExecutor,
                    }
                    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])),
                                 str(source), "exec"), ns)
                    cls = type("IsolatedExactMethod", (unittest.TestCase,), {fn.name: ns[fn.name]})
                    suite.addTest(cls(fn.name))
                return suite

            def load(name, only=None):
                spec = importlib.util.spec_from_file_location(name, ROOT / "tests" / (name + ".py"))
                module = importlib.util.module_from_spec(spec)
                sys.modules[name] = module
                spec.loader.exec_module(module)
                if only is None:
                    return unittest.defaultTestLoader.loadTestsFromModule(module)
                cls = next(c for c in vars(module).values()
                           if isinstance(c, type) and issubclass(c, unittest.TestCase) and c is not unittest.TestCase)
                return unittest.TestSuite(cls(method) for method in only)

            groups = [
                ("001", load("test_pr37_master_ownership", [
                    "test_inventory_unique_and_layered", "test_duplicate_claims_and_wrong_owner_fail",
                    "test_hardlink_alias_fails"])),
                ("002", isolated_methods("test_pr37_master_runtime_context", [
                    "test_immutable_and_no_invented_authority", "test_nested_context_inherited_and_replacement_denied",
                    "test_concurrent_contexts_and_exception_cleanup", "test_client_metadata_rejected"])),
                ("004", load("test_pr37_master_inventory")),
                ("006", load("test_pr37_master_topology")),
                ("007", load("test_pr37_master_capabilities")),
                ("008", load("test_pr37_master_compatibility")),
                ("009", load("test_pr37_master_readiness")),
                ("010/032", load("test_pr37_master_lifecycle", [
                    "test_interrupted_boot_and_generation_fence", "test_monitor_timeout_records_interruption",
                    "test_journal_retention_restart_and_duplicate_start", "test_fault_receipt_survives_restart_and_legacy_migration",
                    "test_receipt_failure_rolls_back_stage", "test_readiness_and_failed_drain_reasons"])),
                ("012", isolated_methods("test_pr37_observation_freshness", [
                    "test_monotonic_expiry_and_future_timestamp"])),
                ("015", isolated_methods("test_pr37_clock_integrity", [
                    "test_peer_skew_and_naive_time", "test_backward_wall_clock_holds_receipt"])),
                ("017", load("test_pr37_capability_health")),
                ("021", load("test_pr37_master_config")),
                ("022", load("test_pr37_config_provenance")),
                ("023", load("test_pr37_config_rollout_preview")),
                ("025", load("test_pr37_feature_matrix")),
                ("027", load("test_pr37_component_contracts")),
                ("031", load("test_pr37_cross_store_snapshot")),
                ("033", load("test_pr37_master_lifecycle_invariants")),
                ("034", load("test_pr37_master_startup_migrations")),
                ("035", load("test_pr37_master_inspection", [
                    "test_redacted_bounded_pagination_and_no_writes", "test_malformed_queries_never_touch_database"])),
                ("037", load("test_pr37_master_record_integrity", [
                    "test_malformed_json_and_shape_held_without_raw_content", "test_invalid_enum_and_health_summary_held",
                    "test_mixed_rows_preview_is_bounded_and_read_only", "test_invalid_queries_and_missing_store_do_not_create"])),
                ("041", load("test_pr37_environment_separation")),
                ("042", load("test_pr37_master_lab_registry")),
                ("045", load("test_pr37_operational_coverage")),
            ]
            total = failed = errors = skipped = 0
            for transaction, suite in groups:
                result = unittest.TextTestRunner(verbosity=1, stream=io.StringIO()).run(suite)
                failures, faults, skips = len(result.failures), len(result.errors), len(result.skipped)
                total += result.testsRun
                failed += failures
                errors += faults
                skipped += skips
                print(f"PR37-{transaction}: {result.testsRun-failures-faults-skips}/{result.testsRun} passed, {skips} skipped")
                for test, message in result.failures + result.errors:
                    print(test, message)
            print(f"TOTAL: {total-failed-errors-skipped}/{total} passed; failures={failed}; errors={errors}; skipped={skipped}; forbidden operations attempted={len(denied)}")
            return int(bool(failed or errors or skipped or denied))
        finally:
            tempfile.tempdir = previous_temp


if __name__ == "__main__":
    sys.exit(run())
