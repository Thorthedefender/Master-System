"""PR37-046: source-only evidence, never import or run an adapter."""
import ast
from pathlib import Path
import tempfile
import unittest

from services.system import msc_master_pr36_integration as catalog


def function(text):
    return ast.parse(text).body[0]


class StaticSourceEvidenceTests(unittest.TestCase):
    def test_nested_declaration_cannot_supply_outer_call_anchor(self):
        node = function("def inspect():\n def helper():\n  observe()\n return None")
        self.assertFalse(catalog._calls(node, "observe"))

    def test_lambda_is_not_a_direct_call_anchor(self):
        node = function("def inspect():\n callback=lambda: observe()\n return callback")
        self.assertFalse(catalog._calls(node, "observe"))

    def test_nested_dictionary_not_outer_mapping(self):
        node = function("def inspect():\n def helper():\n  return {'sample': registry.read}\n return {}")
        self.assertFalse(catalog._route_mapping(node, "sample", "registry", "read"))

    def test_duplicate_dictionary_key_is_ambiguous(self):
        node = function("def inspect():\n return {'sample': registry.read, 'sample': registry.other}")
        self.assertFalse(catalog._route_mapping(node, "sample", "registry", "read"))

    def test_multiple_dictionary_declarations_are_ambiguous(self):
        node = function("def inspect():\n first={'sample': registry.read}\n second={'sample': registry.other}\n return first")
        self.assertFalse(catalog._route_mapping(node, "sample", "registry", "read"))

    def test_nested_function_not_a_native_definition(self):
        tree = ast.parse("def unrelated():\n def inspect():\n  observe()")
        self.assertIsNone(catalog._unique_function(tree, "inspect"))

    def test_actual_static_map_explicitly_identifies_lexical_scope(self):
        root = Path(__file__).resolve().parents[1]
        report = catalog.integration_report(root, "server_runtime")
        self.assertEqual(report["source_gaps"], 0)
        self.assertEqual(report["source_anchor_class"], "lexical_only")
        self.assertFalse(report["grants_authority"])
        self.assertFalse(report["automatic_coordinator_worker_verified"])
        self.assertTrue(all(not item["live_invocation_verified"] for item in report["items"]))
        self.assertTrue(all(item["source_anchor_class"] == "lexical_only" for item in report["items"]))
        other = catalog.integration_report(root, "server")
        self.assertFalse(any(item["wired_profile"] for item in other["items"]))

    def test_missing_source_stays_missing_without_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            source = catalog.integration_report(temp, "server_runtime")
        self.assertEqual(source["source_gaps"], 5)
        self.assertFalse(any(item["wired_profile"] for item in source["items"]))
        self.assertEqual(source["source_anchor_class"], "lexical_only")
