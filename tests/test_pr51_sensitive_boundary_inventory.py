"""Fixed source-contract review only, with no person or domain data."""
import json
import unittest
from unittest.mock import patch

from services.system import msc_master_feature_matrix as matrix


class SensitiveBoundaryInventoryTests(unittest.TestCase):
    def report(self):
        return matrix.MATRIX.report([], {}, {})["restricted_surface_review"]

    def test_actual_fixed_source_contracts_are_declared_not_granted(self):
        report=self.report()
        self.assertEqual(report["schema"],"MSC-RESTRICTED-SURFACE-REVIEW-1.0")
        self.assertEqual([r["surface"] for r in report["surfaces"]],["financial","medical"])
        self.assertEqual([r["declaration_state"] for r in report["surfaces"]],
                         ["declared_private","declared_private"])
        for row in report["surfaces"]:
            self.assertFalse(row["generic_tool_available"])
            self.assertFalse(row["consent_verified"])
            self.assertFalse(row["permission_verified"])
        self.assertFalse(report["records_accessed"])
        self.assertFalse(report["grants_authority"])

    def test_missing_contract_holds_only_its_declaration(self):
        original=matrix._read_restricted_contract
        def read(surface):
            if surface=="financial":
                raise OSError("hidden-synthetic-path")
            return original(surface)
        with patch.object(matrix,"_read_restricted_contract",side_effect=read):
            report=self.report()
        self.assertEqual([r["declaration_state"] for r in report["surfaces"]],
                         ["unavailable","declared_private"])
        self.assertNotIn("hidden-synthetic-path",json.dumps(report))

    def test_public_or_wrong_scope_declaration_held_without_echo(self):
        original=matrix._read_restricted_contract
        def read(surface):
            data=json.loads(original(surface))
            if surface=="medical":
                data.update(public_facing=True,scope="synthetic-marker")
            return json.dumps(data).encode()
        with patch.object(matrix,"_read_restricted_contract",side_effect=read):
            report=self.report()
        self.assertEqual(report["surfaces"][1]["declaration_state"],"held")
        self.assertNotIn("synthetic-marker",json.dumps(report))
        self.assertFalse(report["surfaces"][1]["generic_tool_available"])

    def test_placeholder_is_unavailable_not_permission(self):
        original=matrix._read_restricted_contract
        def read(surface):
            data=json.loads(original(surface))
            data["status"]="placeholder"
            return json.dumps(data).encode()
        with patch.object(matrix,"_read_restricted_contract",side_effect=read):
            report=self.report()
        self.assertTrue(all(r["declaration_state"]=="unavailable" and
                            not r["generic_tool_available"] for r in report["surfaces"]))

    def test_invalid_unsupported_or_duplicate_contract_is_held(self):
        for value in (b"not json", b'{"schema_version":"9.0"}',
                      b'{"schema_version":"1.0.0","schema_version":"1.0.0"}',
                      b"x"*20000):
            with self.subTest(value_length=len(value)),patch.object(matrix,"_read_restricted_contract",return_value=value):
                report=self.report()
                self.assertTrue(all(r["declaration_state"]=="held" for r in report["surfaces"]))
                self.assertFalse(report["records_accessed"])
