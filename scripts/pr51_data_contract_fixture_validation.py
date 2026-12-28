#!/usr/bin/env python3
"""Run PR51 batch 02's fixed local data-integrity and contract fixture subset.

No native runtime, actual transport, autonomous task execution or live state.
The limited import/network guards support fixture isolation, not OS sandboxing.
"""
from __future__ import annotations

import ast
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
                "services.identity.msc_identity_enrollment_api", "services.identity.msc_identity_store",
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
            from services.system.msc_master_pr36_integration import integration_report

            def source_only_integration():
                # This module also imports the actual adapter. Execute the two
                # selected exact source-analysis test bodies without that import.
                source = ROOT / "tests" / "test_pr37_pr36_native_integration.py"
                names = {"test_native_source_anchors_distinct_from_execution",
                         "test_missing_source_never_claims_native_wiring"}
                selected = [n for n in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
                            if isinstance(n, ast.FunctionDef) and n.name in names]
                if {n.name for n in selected} != names:
                    raise RuntimeError("source-only methods missing")
                suite = unittest.TestSuite()
                for fn in selected:
                    ns = {"__file__": str(source), "Path": Path, "tempfile": tempfile,
                          "integration_report": integration_report}
                    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])),
                                 str(source), "exec"), ns)
                    cls = type("IsolatedSourceMethod", (unittest.TestCase,), {fn.name: ns[fn.name]})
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
                ("003", load("test_pr37_master_entrypoint", [
                    "test_contract_preserves_distinct_profiles_without_false_health"])),
                ("011", load("test_pr37_world_snapshot")),
                ("016", load("test_pr37_state_revision")),
                ("018", load("test_pr37_degraded_policy")),
                ("019", load("test_pr37_world_subscription")),
                ("020", load("test_pr37_world_reconciliation")),
                ("026", load("test_pr37_synthetic_dependencies")),
                ("028", load("test_pr37_project_namespace")),
                ("029", load("test_pr37_principal_propagation")),
                ("030", load("test_pr37_project_lineage")),
                ("036", load("test_pr37_master_state_export")),
                ("038", load("test_pr37_master_reconstruction")),
                ("039", load("test_pr37_master_topology_control")),
                ("040", load("test_pr37_cross_version_compatibility")),
                ("043", load("test_pr37_master_lab_request")),
                ("044", load("test_pr37_master_lab_result")),
                ("046", source_only_integration()),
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
