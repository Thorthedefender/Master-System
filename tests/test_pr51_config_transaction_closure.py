"""Bounded PR37-021/022 acceptance for the declared startup configuration slice.

Only parser/projection modules are imported, with explicit synthetic inputs.
Native entrypoint and route coverage is source AST readback, never a server boot.
"""
import ast
import json
from pathlib import Path
import unittest

from services.system.msc_master_config import ConfigError, PROFILES, parse_master_config
from services.system.msc_master_config_provenance import configuration_provenance

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = Path("fixture-root")


def parsed(profile, env=None):
    return parse_master_config(profile, FIXTURE_ROOT, {} if env is None else env)


def source_ast(path):
    return ast.parse((ROOT / path).read_text(encoding="utf-8"))


def named_calls(tree, name):
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name]


class Transaction021Tests(unittest.TestCase):
    def test_021_all_four_profiles_schema_and_immutable_defaults(self):
        prior = set()
        for profile in PROFILES:
            with self.subTest(profile=profile):
                config = parsed(profile)
                self.assertEqual(config.entrypoint, profile)
                self.assertTrue(prior <= set(config.values))
                self.assertEqual(config.values["MASTER_CONFIG_SCHEMA_VERSION"], 1)
                self.assertEqual(set(config.values), set(config.sources))
                self.assertTrue(all(v == "default" for v in config.sources.values()))
                with self.assertRaises(TypeError):
                    config.sources["MASTER_PORT"] = "fixture"
                prior = set(config.values)

    def test_021_unknown_critical_key_denied_in_every_profile(self):
        for profile in PROFILES:
            for prefix in ("MASTER_CONFIG_", "MASTER_INGEST_", "MASTER_UPDATE_"):
                with self.subTest(profile=profile, prefix=prefix):
                    with self.assertRaises(ConfigError) as error:
                        parsed(profile, {prefix + "FIXTURE_UNKNOWN": "synthetic-marker"})
                    self.assertEqual(error.exception.code, "unknown_critical_config_key")
                    self.assertNotIn("synthetic-marker", str(error.exception))
                    self.assertNotIn("FIXTURE_UNKNOWN", str(error.exception))

    def test_021_version_and_type_bounds(self):
        for profile in PROFILES:
            for key, invalid in (("MASTER_CONFIG_SCHEMA_VERSION", "2"), ("MASTER_PORT", "-1"),
                                 ("MASTER_PORT", "65536"), ("MASTER_PORT", "1.0"),
                                 ("MASTER_PORT", None), ("MASTER_PORT", True)):
                with self.subTest(profile=profile, key=key, invalid=invalid):
                    with self.assertRaises(ConfigError) as error:
                        parsed(profile, {key: invalid})
                    self.assertEqual(error.exception.code, "invalid_config_value")
                    self.assertEqual(error.exception.key, key)
            for port in ("0", "65535"):
                self.assertEqual(parsed(profile, {"MASTER_PORT": port}).values["MASTER_PORT"], int(port))

    def test_021_proxy_limits_and_timeout_bounds(self):
        for profile in PROFILES[1:]:
            for env in (
                {"MASTER_INGEST_PROXY_MAX_BODY": "0"},
                {"MASTER_INGEST_PROXY_MAX_BODY": "536870913"},
                {"MASTER_INGEST_UPLOAD_MAX_BODY": "1099511627777"},
                {"MASTER_INGEST_PROXY_TIMEOUT_SECONDS": "inf"},
                {"MASTER_INGEST_PROXY_TIMEOUT_SECONDS": "0.09"},
                {"MASTER_INGEST_PROXY_TIMEOUT_SECONDS": "86401"},
                {"MASTER_INGEST_PROXY_MAX_BODY": "1024", "MASTER_INGEST_UPLOAD_MAX_BODY": "1023"},
            ):
                with self.subTest(profile=profile, env=env):
                    with self.assertRaises(ConfigError):
                        parsed(profile, env)
            config = parsed(profile, {"MASTER_INGEST_PROXY_MAX_BODY": "1024",
                                      "MASTER_INGEST_UPLOAD_MAX_BODY": "1024",
                                      "MASTER_INGEST_PROXY_TIMEOUT_SECONDS": "0.1"})
            self.assertEqual(config.values["MASTER_INGEST_PROXY_MAX_BODY"], 1024)
            self.assertEqual(config.values["MASTER_INGEST_UPLOAD_MAX_BODY"], 1024)
            self.assertEqual(config.values["MASTER_INGEST_PROXY_TIMEOUT_SECONDS"], 0.1)

    def test_021_rejection_does_not_change_existing_immutable_config(self):
        first = parsed("server", {"MASTER_PORT": "8123"})
        with self.assertRaises(ConfigError):
            parsed("server", {"MASTER_CONFIG_UNKNOWN": "fixture"})
        self.assertEqual(first.values["MASTER_PORT"], 8123)
        self.assertEqual(first.sources["MASTER_PORT"], "environment")
        with self.assertRaises(TypeError):
            first.values["MASTER_PORT"] = 1

    def test_021_declared_entrypoints_call_preflight_before_lower_layer_or_state(self):
        lower = {"server_integrated": "server", "server_attention_integrated": "server_integrated",
                 "server_runtime": "server_attention_integrated"}
        for profile in PROFILES:
            with self.subTest(profile=profile):
                tree = source_ast(profile + ".py")
                calls = named_calls(tree, "claim_entrypoint")
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0].args[0].value, profile)
                # Check this is the real script's top-level __main__ guard.
                guard = [n for n in tree.body if isinstance(n, ast.If) and
                         any(call is calls[0] for call in named_calls(n, "claim_entrypoint"))]
                self.assertEqual(len(guard), 1)
                self.assertEqual(ast.unparse(guard[0].test), "__name__ == '__main__'")
                if profile in lower:
                    layer_imports = [n for n in tree.body if isinstance(n, ast.Import) and
                                     any(alias.name == lower[profile] for alias in n.names)]
                    self.assertEqual(len(layer_imports), 1)
                    self.assertLess(calls[0].lineno, layer_imports[0].lineno)
                else:
                    before_state = named_calls(tree, "state_root")
                    self.assertTrue(before_state)
                    self.assertLess(calls[0].lineno, min(n.lineno for n in before_state))
        claim = next(node for node in source_ast("services/system/msc_master_ownership.py").body
                     if isinstance(node, ast.FunctionDef) and node.name == "claim_entrypoint")
        parse_call = named_calls(claim, "parse_master_config")[0]
        preflight = named_calls(claim, "preflight")[0]
        lease = named_calls(claim, "RuntimeLease")[0]
        bind = named_calls(claim, "bind_startup_config")[0]
        self.assertLess(parse_call.lineno, preflight.lineno)
        self.assertLess(preflight.lineno, lease.lineno)
        self.assertLess(lease.lineno, bind.lineno)


class Transaction022Tests(unittest.TestCase):
    def test_022_all_profiles_provenance_sources_and_public_revision(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                active = parsed(profile, {"MASTER_PORT": "8123"})
                result = configuration_provenance(profile, FIXTURE_ROOT, environ={"MASTER_PORT": "8123"},
                                                  startup=(active, "fixture-revision"))
                rows = {row["key"]: row for row in result["active"]}
                self.assertEqual(set(rows), set(active.values))
                self.assertEqual(rows["MASTER_PORT"]["value"], 8123)
                self.assertEqual(rows["MASTER_PORT"]["source"], "environment")
                self.assertEqual(rows["MASTER_CONFIG_SCHEMA_VERSION"]["source"], "default")
                self.assertEqual(result["activation_revision"], "fixture-revision")
                self.assertEqual(result["changes"], [])
                self.assertEqual(result["public_fingerprint"], result["candidate_public_fingerprint"])
                self.assertFalse(result["durable_revision"])
                self.assertFalse(result["grants_authority"])
                self.assertFalse(result["activation_performed"])

    def test_022_private_projection_does_not_disclose_values_or_derived_digests(self):
        env = {"MASTER_HOST": "fixture-private-host", "MASTER_DATA_DIR": "fixture-private-path",
               "MSC_MASTER_PRODUCTION_ROOT": "fixture-private-root",
               "MSC_MASTER_LAB_ROOT": "fixture-private-lab",
               "MASTER_INGEST_URL": "http://fixture-private-ingest",
               "MASTER_SANDBOX_URL": "http://fixture-private-sandbox",
               "MASTER_UPDATE_MANIFEST": "fixture-private-manifest",
               "MASTER_UPDATE_STATE_DIR": "fixture-private-state",
               "MASTER_UPDATE_CACHE_DIR": "fixture-private-cache",
               "MSC_CONNECTOR_INTERNAL_URL": "http://fixture-private-connector",
               "MSC_CONNECTOR_INTERNAL_TOKEN": "fixture-private-token",
               "MSC_INGEST_MASTER_CALLBACK_TOKEN": "fixture-private-callback"}
        active = parsed("server_runtime", env)
        report = configuration_provenance("server_runtime", FIXTURE_ROOT, environ=env, startup=(active, "fixture"))
        for row in report["active"]:
            if row["redacted"]:
                self.assertEqual(set(row), {"key", "source", "redacted", "configured"})
        self.assertNotIn("fixture-private", json.dumps(report))
        self.assertFalse(report["fingerprint_covers_private_values"])

    def test_022_private_change_retains_public_fingerprint_and_explicit_drift(self):
        active_env = {"MSC_INGEST_MASTER_CALLBACK_TOKEN": "fixture-secret-a"}
        active = parsed("server_runtime", active_env)
        report = configuration_provenance("server_runtime", FIXTURE_ROOT,
                                          environ={"MSC_INGEST_MASTER_CALLBACK_TOKEN": "fixture-secret-b"},
                                          startup=(active, "fixture"))
        change = report["changes"][0]
        self.assertEqual(change["key"], "MSC_INGEST_MASTER_CALLBACK_TOKEN")
        self.assertTrue(change["value_changed"])
        self.assertFalse(change["source_changed"])
        self.assertEqual(report["public_fingerprint"], report["candidate_public_fingerprint"])
        self.assertNotIn("fixture-secret", json.dumps(report))
        self.assertTrue(report["restart_required_for_declared_subset"])

    def test_022_invalid_candidate_retains_active_projection(self):
        active = parsed("server", {"MASTER_PORT": "8123"})
        good = configuration_provenance("server", FIXTURE_ROOT, environ={"MASTER_PORT": "8123"},
                                        startup=(active, "fixture"))
        invalid = configuration_provenance("server", FIXTURE_ROOT, environ={"MASTER_PORT": "fixture-secret-bad"},
                                           startup=(active, "fixture"))
        self.assertFalse(invalid["candidate_valid"])
        self.assertFalse(invalid["drift_known"])
        self.assertEqual(invalid["active"], good["active"])
        self.assertEqual(invalid["public_fingerprint"], good["public_fingerprint"])
        self.assertNotIn("fixture-secret", json.dumps(invalid))
        self.assertFalse(invalid["activation_performed"])

    def test_022_unmanaged_and_wrong_profile_never_claim_active_revision(self):
        for startup in ((None, None), (parsed("server"), "other-profile")):
            result = configuration_provenance("server_integrated", FIXTURE_ROOT, environ={}, startup=startup)
            self.assertFalse(result["managed_startup"])
            self.assertFalse(result["drift_known"])
            self.assertIsNone(result["activation_revision"])
            self.assertIsNone(result["public_fingerprint"])

    def test_022_native_route_is_read_only_projection_and_inherited(self):
        base = source_ast("server.py")
        klass = next(node for node in base.body if isinstance(node, ast.ClassDef) and node.name == "H")
        getter = next(node for node in klass.body if isinstance(node, ast.FunctionDef) and node.name == "do_GET")
        calls = named_calls(getter, "configuration_provenance")
        self.assertEqual(len(calls), 1)
        branches = [n for n in ast.walk(getter) if isinstance(n, ast.If) and
                    ast.unparse(n.test) == "u.path == PROVENANCE_PATH"]
        self.assertEqual(len(branches), 1)
        self.assertEqual(ast.unparse(branches[0].body[0]),
                         "return self.json(200, configuration_provenance(self.runtime_entrypoint, ROOT))")
        for profile, base_class in (("server_integrated", "master.H"),
                                    ("server_attention_integrated", "integrated.H"),
                                    ("server_runtime", "cognitive.H")):
            cls = next(n for n in source_ast(profile + ".py").body if isinstance(n, ast.ClassDef) and n.name == "H")
            self.assertIn(base_class, [ast.unparse(n) for n in cls.bases])
            method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "do_GET")
            self.assertEqual(ast.unparse(method.body[-1]), "return super().do_GET()")


if __name__ == "__main__":
    unittest.main()
